"""Remediation hardening: platform admin flag, org model overrides, budget pools, session org switching, paused keys.

Revision ID: 0003_remediation_hardening
Revises: 0002_multi_tenant_onboarding
Create Date: 2026-12-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_remediation_hardening"
down_revision = "0002_multi_tenant_onboarding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    is_sqlite = bind.dialect.name == "sqlite"

    # 1. users.is_platform_admin
    user_cols = {c["name"] for c in inspector.get_columns("users")}
    if "is_platform_admin" not in user_cols:
        op.add_column(
            "users",
            sa.Column("is_platform_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
        )

    # 2. user_sessions.active_organization_id
    if "user_sessions" in existing_tables:
        sess_cols = {c["name"] for c in inspector.get_columns("user_sessions")}
        if "active_organization_id" not in sess_cols:
            with op.batch_alter_table("user_sessions") as batch_op:
                batch_op.add_column(sa.Column("active_organization_id", sa.Integer(), nullable=True))
                batch_op.create_index("ix_user_sessions_active_organization_id", ["active_organization_id"])
                if not is_sqlite:
                    batch_op.create_foreign_key(
                        "fk_user_sessions_active_org",
                        "organizations",
                        ["active_organization_id"],
                        ["id"],
                        ondelete="SET NULL",
                    )

    # 3. organization_model_overrides table
    if "organization_model_overrides" not in existing_tables and "model_catalog" in existing_tables:
        op.create_table(
            "organization_model_overrides",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=False),
            sa.Column("model_id", sa.String(length=100), nullable=False),
            sa.Column("is_enabled", sa.Boolean(), nullable=True),
            sa.Column("input_cost_per_million_micros", sa.BigInteger(), nullable=True),
            sa.Column("output_cost_per_million_micros", sa.BigInteger(), nullable=True),
            sa.Column("cached_input_cost_per_million_micros", sa.BigInteger(), nullable=True),
            sa.Column("reasoning_cost_per_million_micros", sa.BigInteger(), nullable=True),
            sa.Column("pricing_source", sa.String(length=255), nullable=True),
            sa.Column("is_verified", sa.Boolean(), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["model_id"], ["model_catalog.model_id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("organization_id", "model_id", name="uq_org_model_override"),
            sa.CheckConstraint(
                "input_cost_per_million_micros IS NULL OR input_cost_per_million_micros >= 0",
                name="ck_org_model_input_cost",
            ),
            sa.CheckConstraint(
                "output_cost_per_million_micros IS NULL OR output_cost_per_million_micros >= 0",
                name="ck_org_model_output_cost",
            ),
            sa.CheckConstraint(
                "cached_input_cost_per_million_micros IS NULL OR cached_input_cost_per_million_micros >= 0",
                name="ck_org_model_cached_cost",
            ),
            sa.CheckConstraint(
                "reasoning_cost_per_million_micros IS NULL OR reasoning_cost_per_million_micros >= 0",
                name="ck_org_model_reasoning_cost",
            ),
        )
        op.create_index(
            "ix_organization_model_overrides_organization_id",
            "organization_model_overrides",
            ["organization_id"],
        )
        op.create_index(
            "ix_organization_model_overrides_model_id",
            "organization_model_overrides",
            ["model_id"],
        )

    # 4. participant_profiles: relax unique(user_id) -> unique(organization_id, user_id)
    part_uqs = inspector.get_unique_constraints("participant_profiles")
    part_uq_names = {u.get("name") for u in part_uqs}
    if "uq_participant_org_user" not in part_uq_names:
        with op.batch_alter_table("participant_profiles") as batch_op:
            if not is_sqlite:
                for u in part_uqs:
                    if u.get("column_names") == ["user_id"] and u.get("name"):
                        batch_op.drop_constraint(u["name"], type_="unique")
            batch_op.create_unique_constraint(
                "uq_participant_org_user", ["organization_id", "user_id"]
            )
            existing_part_idx = {i["name"] for i in inspector.get_indexes("participant_profiles")}
            if "ix_participant_profiles_user_id" not in existing_part_idx:
                batch_op.create_index("ix_participant_profiles_user_id", ["user_id"])

        # For SQLite: batch_alter_table copies schema; ensure any legacy autoindex on user_id is gone by rebuilding if needed
        if is_sqlite:
            uqs_after = sa.inspect(bind).get_unique_constraints("participant_profiles")
            has_single_user_uq = any(u.get("column_names") == ["user_id"] for u in uqs_after)
            if has_single_user_uq:
                bind.execute(sa.text("PRAGMA foreign_keys=OFF"))
                bind.execute(
                    sa.text(
                        """
                        CREATE TABLE participant_profiles_new (
                            id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                            user_id INTEGER NOT NULL,
                            organization_id INTEGER NOT NULL,
                            program_id INTEGER NOT NULL,
                            status VARCHAR(20) NOT NULL DEFAULT 'active',
                            allow_self_key_rotation BOOLEAN NOT NULL DEFAULT 1,
                            expires_at DATETIME,
                            last_activity_at DATETIME,
                            created_at DATETIME NOT NULL,
                            updated_at DATETIME NOT NULL,
                            FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
                            FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE,
                            FOREIGN KEY(program_id) REFERENCES programs (id) ON DELETE RESTRICT,
                            CONSTRAINT uq_participant_org_user UNIQUE (organization_id, user_id),
                            CONSTRAINT ck_participants_status CHECK (status IN ('active', 'suspended', 'expired', 'revoked'))
                        )
                        """
                    )
                )
                bind.execute(
                    sa.text(
                        "INSERT INTO participant_profiles_new "
                        "(id, user_id, organization_id, program_id, status, allow_self_key_rotation, "
                        "expires_at, last_activity_at, created_at, updated_at) "
                        "SELECT id, user_id, organization_id, program_id, status, allow_self_key_rotation, "
                        "expires_at, last_activity_at, created_at, updated_at FROM participant_profiles"
                    )
                )
                bind.execute(sa.text("DROP TABLE participant_profiles"))
                bind.execute(sa.text("ALTER TABLE participant_profiles_new RENAME TO participant_profiles"))
                bind.execute(sa.text("CREATE INDEX ix_participant_profiles_user_id ON participant_profiles (user_id)"))
                bind.execute(sa.text("CREATE INDEX ix_participant_profiles_organization_id ON participant_profiles (organization_id)"))
                bind.execute(sa.text("CREATE INDEX ix_participant_profiles_program_id ON participant_profiles (program_id)"))
                bind.execute(sa.text("CREATE INDEX ix_participant_profiles_status ON participant_profiles (status)"))
                bind.execute(sa.text("PRAGMA foreign_keys=ON"))

    # 5. budget_accounts, budget_reservations, accounting_ledger_entries: add pool ('simulated' | 'live')
    if "budget_accounts" in existing_tables:
        ba_cols = {c["name"] for c in inspector.get_columns("budget_accounts")}
        if "pool" not in ba_cols:
            ba_uqs = inspector.get_unique_constraints("budget_accounts")
            with op.batch_alter_table("budget_accounts") as batch_op:
                batch_op.add_column(
                    sa.Column("pool", sa.String(length=20), nullable=False, server_default="simulated")
                )
                for u in ba_uqs:
                    if u.get("name") == "uq_budget_scope":
                        batch_op.drop_constraint("uq_budget_scope", type_="unique")
                batch_op.create_unique_constraint(
                    "uq_budget_scope_pool", ["scope_type", "scope_id", "pool"]
                )
                batch_op.create_check_constraint("ck_budget_pool", "pool IN ('simulated', 'live')")
                batch_op.create_index("ix_budget_accounts_pool", ["pool"])

    if "budget_reservations" in existing_tables:
        br_cols = {c["name"] for c in inspector.get_columns("budget_reservations")}
        if "pool" not in br_cols:
            with op.batch_alter_table("budget_reservations") as batch_op:
                batch_op.add_column(
                    sa.Column("pool", sa.String(length=20), nullable=False, server_default="simulated")
                )
                batch_op.create_index("ix_budget_reservations_pool", ["pool"])

    if "accounting_ledger_entries" in existing_tables:
        al_cols = {c["name"] for c in inspector.get_columns("accounting_ledger_entries")}
        if "pool" not in al_cols:
            with op.batch_alter_table("accounting_ledger_entries") as batch_op:
                batch_op.add_column(
                    sa.Column("pool", sa.String(length=20), nullable=False, server_default="simulated")
                )
                batch_op.create_index("ix_accounting_ledger_entries_pool", ["pool"])

    # 6. api_keys: allow 'paused' status in check constraint
    if "api_keys" in existing_tables:
        with op.batch_alter_table("api_keys") as batch_op:
            existing_cks = {c["name"] for c in inspector.get_check_constraints("api_keys")}
            if "ck_api_keys_status" in existing_cks:
                batch_op.drop_constraint("ck_api_keys_status", type_="check")
            batch_op.create_check_constraint(
                "ck_api_keys_status", "status IN ('active', 'paused', 'revoked', 'expired')"
            )


def downgrade() -> None:
    with op.batch_alter_table("api_keys") as batch_op:
        batch_op.drop_constraint("ck_api_keys_status", type_="check")
        batch_op.create_check_constraint(
            "ck_api_keys_status", "status IN ('active', 'revoked', 'expired')"
        )
    with op.batch_alter_table("accounting_ledger_entries") as batch_op:
        batch_op.drop_index("ix_accounting_ledger_entries_pool")
        batch_op.drop_column("pool")
    with op.batch_alter_table("budget_reservations") as batch_op:
        batch_op.drop_index("ix_budget_reservations_pool")
        batch_op.drop_column("pool")
    with op.batch_alter_table("budget_accounts") as batch_op:
        batch_op.drop_index("ix_budget_accounts_pool")
        batch_op.drop_constraint("ck_budget_pool", type_="check")
        batch_op.drop_constraint("uq_budget_scope_pool", type_="unique")
        batch_op.create_unique_constraint("uq_budget_scope", ["scope_type", "scope_id"])
        batch_op.drop_column("pool")
    op.drop_table("organization_model_overrides")
    with op.batch_alter_table("user_sessions") as batch_op:
        batch_op.drop_index("ix_user_sessions_active_organization_id")
        batch_op.drop_column("active_organization_id")
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("is_platform_admin")
