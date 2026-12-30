"""Add multi-tenant onboarding, invitations, email tokens, and encrypted provider credentials.

Revision ID: 0002_multi_tenant_onboarding
Revises: 0001_initial_schema
Create Date: 2026-12-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_multi_tenant_onboarding"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Extend organizations (idempotent if 0001 used Base.metadata.create_all)
    org_cols = {c["name"] for c in inspector.get_columns("organizations")}
    if "is_demo" not in org_cols:
        op.add_column("organizations", sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()))
    if "operating_mode" not in org_cols:
        op.add_column("organizations", sa.Column("operating_mode", sa.String(length=20), nullable=False, server_default="simulated"))
    if "intended_use" not in org_cols:
        op.add_column("organizations", sa.Column("intended_use", sa.String(length=160), nullable=False, server_default=""))
    if "expected_participants" not in org_cols:
        op.add_column("organizations", sa.Column("expected_participants", sa.Integer(), nullable=False, server_default="50"))
    if "timezone" not in org_cols:
        op.add_column("organizations", sa.Column("timezone", sa.String(length=64), nullable=False, server_default="UTC"))
    if "onboarding_step" not in org_cols:
        op.add_column("organizations", sa.Column("onboarding_step", sa.Integer(), nullable=False, server_default="1"))
    if "onboarding_completed_at" not in org_cols:
        op.add_column("organizations", sa.Column("onboarding_completed_at", sa.DateTime(timezone=True), nullable=True))

    # 2. Extend users
    user_cols = {c["name"] for c in inspector.get_columns("users")}
    if "email_verified" not in user_cols:
        op.add_column("users", sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.false()))
    if "email_verified_at" not in user_cols:
        op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))
    if "notification_prefs_json" not in user_cols:
        op.add_column(
            "users",
            sa.Column("notification_prefs_json", sa.JSON(), nullable=False, server_default='{"budget_warnings": true, "weekly_summary": false}'),
        )

    # 3. Extend audit_events with organization_id
    audit_cols = {c["name"] for c in inspector.get_columns("audit_events")}
    if "organization_id" not in audit_cols:
        op.add_column("audit_events", sa.Column("organization_id", sa.Integer(), nullable=True))
        op.create_index("ix_audit_events_organization_id", "audit_events", ["organization_id"])

    # 4. Create new multi-tenant tables if not already created
    if "organization_memberships" not in existing_tables:
        op.create_table(
            "organization_memberships",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("organization_id", "user_id", name="uq_org_membership"),
            sa.CheckConstraint("role IN ('owner', 'admin', 'participant')", name="ck_org_membership_role"),
        )
        op.create_index("ix_organization_memberships_organization_id", "organization_memberships", ["organization_id"])
        op.create_index("ix_organization_memberships_user_id", "organization_memberships", ["user_id"])

    if "auth_action_tokens" not in existing_tables:
        op.create_table(
            "auth_action_tokens",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("purpose", sa.String(length=24), nullable=False),
            sa.Column("token_hash", sa.String(length=128), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("token_hash"),
            sa.CheckConstraint("purpose IN ('email_verify', 'password_reset')", name="ck_auth_token_purpose"),
        )
        op.create_index("ix_auth_action_tokens_user_id", "auth_action_tokens", ["user_id"])
        op.create_index("ix_auth_action_tokens_token_hash", "auth_action_tokens", ["token_hash"])

    if "provider_credentials" not in existing_tables:
        op.create_table(
            "provider_credentials",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=False),
            sa.Column("provider", sa.String(length=32), nullable=False),
            sa.Column("encrypted_api_key", sa.Text(), nullable=False),
            sa.Column("masked_key", sa.String(length=48), nullable=False),
            sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_by_user_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("organization_id", "provider", name="uq_org_provider_cred"),
        )
        op.create_index("ix_provider_credentials_organization_id", "provider_credentials", ["organization_id"])

    if "invitations" not in existing_tables:
        op.create_table(
            "invitations",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=False),
            sa.Column("program_id", sa.Integer(), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("allocated_micros", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("token_hash", sa.String(length=128), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("invited_by_user_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["program_id"], ["programs.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["invited_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("token_hash"),
            sa.CheckConstraint("status IN ('pending', 'accepted', 'expired', 'revoked')", name="ck_invitations_status"),
            sa.CheckConstraint("allocated_micros >= 0", name="ck_invitations_allocated"),
        )
        op.create_index("ix_invitations_organization_id", "invitations", ["organization_id"])
        op.create_index("ix_invitations_token_hash", "invitations", ["token_hash"])

    if "local_email_messages" not in existing_tables:
        op.create_table(
            "local_email_messages",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=True),
            sa.Column("to_email", sa.String(length=255), nullable=False),
            sa.Column("subject", sa.String(length=255), nullable=False),
            sa.Column("body_text", sa.Text(), nullable=False),
            sa.Column("action_url", sa.String(length=512), nullable=True),
            sa.Column("category", sa.String(length=32), nullable=False, server_default="general"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_local_email_messages_to_email", "local_email_messages", ["to_email"])

    # 5. Backfill existing data safely without losing any records
    bind = op.get_bind()
    orgs = bind.execute(sa.text("SELECT id, slug FROM organizations ORDER BY id ASC")).fetchall()
    if orgs:
        default_org_id = orgs[0][0]
        # Mark existing demo org if slug matches
        bind.execute(
            sa.text(
                "UPDATE organizations SET is_demo = :is_demo, onboarding_completed_at = created_at "
                "WHERE slug = 'quotaforge-demo-org'"
            ),
            {"is_demo": True},
        )
        # Backfill admin users as owner of first org (idempotent)
        admins = bind.execute(sa.text("SELECT id, created_at FROM users WHERE role = 'admin'")).fetchall()
        for uid, created_at in admins:
            exists = bind.execute(
                sa.text(
                    "SELECT 1 FROM organization_memberships "
                    "WHERE organization_id = :oid AND user_id = :uid LIMIT 1"
                ),
                {"oid": default_org_id, "uid": uid},
            ).fetchone()
            if exists is None:
                bind.execute(
                    sa.text(
                        "INSERT INTO organization_memberships (organization_id, user_id, role, is_active, created_at) "
                        "VALUES (:oid, :uid, 'owner', :active, :ts)"
                    ),
                    {"oid": default_org_id, "uid": uid, "active": True, "ts": created_at},
                )
            bind.execute(
                sa.text("UPDATE users SET email_verified = :ev, email_verified_at = created_at WHERE id = :uid"),
                {"ev": True, "uid": uid},
            )
        # Backfill participant memberships from participant_profiles (idempotent)
        parts = bind.execute(
            sa.text("SELECT user_id, organization_id, created_at FROM participant_profiles")
        ).fetchall()
        for uid, oid, created_at in parts:
            exists = bind.execute(
                sa.text(
                    "SELECT 1 FROM organization_memberships "
                    "WHERE organization_id = :oid AND user_id = :uid LIMIT 1"
                ),
                {"oid": oid, "uid": uid},
            ).fetchone()
            if exists is None:
                bind.execute(
                    sa.text(
                        "INSERT INTO organization_memberships (organization_id, user_id, role, is_active, created_at) "
                        "VALUES (:oid, :uid, 'participant', :active, :ts)"
                    ),
                    {"oid": oid, "uid": uid, "active": True, "ts": created_at},
                )
            bind.execute(
                sa.text("UPDATE users SET email_verified = :ev, email_verified_at = created_at WHERE id = :uid"),
                {"ev": True, "uid": uid},
            )
        # Backfill audit_events.organization_id
        bind.execute(
            sa.text("UPDATE audit_events SET organization_id = :oid WHERE organization_id IS NULL"),
            {"oid": default_org_id},
        )


def downgrade() -> None:
    op.drop_table("local_email_messages")
    op.drop_table("invitations")
    op.drop_table("provider_credentials")
    op.drop_table("auth_action_tokens")
    op.drop_table("organization_memberships")
    with op.batch_alter_table("audit_events") as batch_op:
        batch_op.drop_index("ix_audit_events_organization_id")
        batch_op.drop_column("organization_id")
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("notification_prefs_json")
        batch_op.drop_column("email_verified_at")
        batch_op.drop_column("email_verified")
    with op.batch_alter_table("organizations") as batch_op:
        batch_op.drop_column("onboarding_completed_at")
        batch_op.drop_column("onboarding_step")
        batch_op.drop_column("timezone")
        batch_op.drop_column("expected_participants")
        batch_op.drop_column("intended_use")
        batch_op.drop_column("operating_mode")
        batch_op.drop_column("is_demo")
