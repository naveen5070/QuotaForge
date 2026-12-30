"""Normalized SQLAlchemy 2.0 ORM models for QuotaForge (Multi-Tenant)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.database.session import Base


class Organization(Base):
    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint("operating_mode IN ('simulated', 'live')", name="ck_organizations_mode"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    operating_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="simulated")
    intended_use: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    expected_participants: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    onboarding_step: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    programs: Mapped[list[Program]] = relationship(back_populates="organization")
    memberships: Mapped[list[OrganizationMembership]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'participant')", name="ck_users_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="participant")
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notification_prefs_json: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=lambda: {"budget_warnings": True, "weekly_summary": False}
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    sessions: Mapped[list[UserSession]] = relationship(back_populates="user", cascade="all, delete-orphan")
    participant_profile: Mapped[ParticipantProfile | None] = relationship(
        back_populates="user", uselist=False
    )
    memberships: Mapped[list[OrganizationMembership]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class OrganizationMembership(Base):
    __tablename__ = "organization_memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_org_membership"),
        CheckConstraint("role IN ('owner', 'admin', 'participant')", name="ck_org_membership_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="participant")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    organization: Mapped[Organization] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(back_populates="memberships")


class AuthActionToken(Base):
    __tablename__ = "auth_action_tokens"
    __table_args__ = (
        CheckConstraint("purpose IN ('email_verify', 'password_reset')", name="ck_auth_token_purpose"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProviderCredential(Base):
    __tablename__ = "provider_credentials"
    __table_args__ = (
        UniqueConstraint("organization_id", "provider", name="uq_org_provider_cred"),
        CheckConstraint("provider IN ('gemini')", name="ck_provider_cred_provider"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="gemini")
    encrypted_api_key: Mapped[str] = mapped_column(Text, nullable=False)
    masked_key: Mapped[str] = mapped_column(String(48), nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Invitation(Base):
    __tablename__ = "invitations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'accepted', 'expired', 'revoked')",
            name="ck_invitations_status",
        ),
        CheckConstraint("allocated_micros >= 0", name="ck_invitations_allocated"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    program_id: Mapped[int] = mapped_column(
        ForeignKey("programs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    allocated_micros: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    invited_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class LocalEmailMessage(Base):
    __tablename__ = "local_email_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    to_email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    action_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="general")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    active_organization_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    csrf_token: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped[User] = relationship(back_populates="sessions")


class Program(Base):
    __tablename__ = "programs"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'paused', 'expired')", name="ck_programs_status"),
        CheckConstraint("total_budget_micros >= 0", name="ck_programs_total_budget"),
        CheckConstraint("default_participant_budget_micros >= 0", name="ck_programs_default_budget"),
        CheckConstraint("rpm_limit > 0", name="ck_programs_rpm"),
        CheckConstraint("tpm_limit > 0", name="ck_programs_tpm"),
        CheckConstraint("max_output_tokens > 0", name="ck_programs_max_output"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    total_budget_micros: Mapped[int] = mapped_column(BigInteger, nullable=False)
    default_participant_budget_micros: Mapped[int] = mapped_column(BigInteger, nullable=False)
    allowed_models_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    rpm_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    tpm_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=60000)
    max_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=1024)
    max_daily_cost_micros: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    organization: Mapped[Organization] = relationship(back_populates="programs")
    participants: Mapped[list[ParticipantProfile]] = relationship(back_populates="program")


class ParticipantProfile(Base):
    __tablename__ = "participant_profiles"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_participant_org_user"),
        CheckConstraint(
            "status IN ('active', 'suspended', 'expired', 'revoked')",
            name="ck_participants_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    program_id: Mapped[int] = mapped_column(
        ForeignKey("programs.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", index=True)
    allow_self_key_rotation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="participant_profile")
    program: Mapped[Program] = relationship(back_populates="participants")
    api_keys: Mapped[list[ApiKey]] = relationship(back_populates="participant", cascade="all, delete-orphan")


class ApiKey(Base):
    __tablename__ = "api_keys"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'paused', 'revoked', 'expired')", name="ck_api_keys_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    participant_id: Mapped[int] = mapped_column(
        ForeignKey("participant_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    program_id: Mapped[int] = mapped_column(
        ForeignKey("programs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    masked_key: Mapped[str] = mapped_column(String(48), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", index=True)
    allowed_models_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    rpm_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    participant: Mapped[ParticipantProfile] = relationship(back_populates="api_keys")


class ModelCatalog(Base):
    __tablename__ = "model_catalog"
    __table_args__ = (
        CheckConstraint("provider IN ('demo', 'gemini')", name="ck_model_catalog_provider"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(140), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_demo_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_context_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=32768)
    supports_reasoning_tokens: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    pricing_versions: Mapped[list[ModelPricingVersion]] = relationship(
        back_populates="model", cascade="all, delete-orphan"
    )


class ModelPricingVersion(Base):
    __tablename__ = "model_pricing_versions"
    __table_args__ = (
        UniqueConstraint("model_id", "version", name="uq_model_pricing_version"),
        CheckConstraint("input_cost_per_million_micros >= 0", name="ck_pricing_input_cost"),
        CheckConstraint("output_cost_per_million_micros >= 0", name="ck_pricing_output_cost"),
        CheckConstraint("cached_input_cost_per_million_micros >= 0", name="ck_pricing_cached_cost"),
        CheckConstraint("reasoning_cost_per_million_micros >= 0", name="ck_pricing_reasoning_cost"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[str] = mapped_column(
        ForeignKey("model_catalog.model_id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    input_cost_per_million_micros: Mapped[int] = mapped_column(BigInteger, nullable=False)
    output_cost_per_million_micros: Mapped[int] = mapped_column(BigInteger, nullable=False)
    cached_input_cost_per_million_micros: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    reasoning_cost_per_million_micros: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    pricing_source: Mapped[str] = mapped_column(String(255), nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    model: Mapped[ModelCatalog] = relationship(back_populates="pricing_versions")


class OrganizationModelOverride(Base):
    __tablename__ = "organization_model_overrides"
    __table_args__ = (
        UniqueConstraint("organization_id", "model_id", name="uq_org_model_override"),
        CheckConstraint(
            "input_cost_per_million_micros IS NULL OR input_cost_per_million_micros >= 0",
            name="ck_org_model_input_cost",
        ),
        CheckConstraint(
            "output_cost_per_million_micros IS NULL OR output_cost_per_million_micros >= 0",
            name="ck_org_model_output_cost",
        ),
        CheckConstraint(
            "cached_input_cost_per_million_micros IS NULL OR cached_input_cost_per_million_micros >= 0",
            name="ck_org_model_cached_cost",
        ),
        CheckConstraint(
            "reasoning_cost_per_million_micros IS NULL OR reasoning_cost_per_million_micros >= 0",
            name="ck_org_model_reasoning_cost",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_id: Mapped[str] = mapped_column(
        ForeignKey("model_catalog.model_id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_enabled: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    input_cost_per_million_micros: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    output_cost_per_million_micros: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    cached_input_cost_per_million_micros: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reasoning_cost_per_million_micros: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    pricing_source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_verified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class BudgetAccount(Base):
    __tablename__ = "budget_accounts"
    __table_args__ = (
        UniqueConstraint("scope_type", "scope_id", "pool", name="uq_budget_scope_pool"),
        CheckConstraint("scope_type IN ('organization', 'program', 'participant')", name="ck_budget_scope_type"),
        CheckConstraint("pool IN ('simulated', 'live')", name="ck_budget_pool"),
        CheckConstraint("allocated_micros >= 0", name="ck_budget_allocated_non_neg"),
        CheckConstraint("consumed_micros >= 0", name="ck_budget_consumed_non_neg"),
        CheckConstraint("reserved_micros >= 0", name="ck_budget_reserved_non_neg"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scope_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    scope_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    pool: Mapped[str] = mapped_column(String(20), nullable=False, default="simulated", index=True)
    allocated_micros: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    consumed_micros: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    reserved_micros: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class BudgetReservation(Base):
    __tablename__ = "budget_reservations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('reserved', 'settled', 'released', 'unresolved')",
            name="ck_reservation_status",
        ),
        CheckConstraint("reserved_micros >= 0", name="ck_reservation_amount"),
        CheckConstraint("settled_micros >= 0", name="ck_reservation_settled"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    program_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    participant_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    pricing_version_id: Mapped[int] = mapped_column(
        ForeignKey("model_pricing_versions.id", ondelete="RESTRICT"), nullable=False
    )
    pool: Mapped[str] = mapped_column(String(20), nullable=False, default="simulated", index=True)
    reserved_micros: Mapped[int] = mapped_column(BigInteger, nullable=False)
    settled_micros: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="reserved", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AccountingLedgerEntry(Base):
    __tablename__ = "accounting_ledger_entries"
    __table_args__ = (
        CheckConstraint(
            "entry_type IN ('allocation', 'adjustment', 'reservation', 'settlement', 'release', 'refund', 'unresolved_hold')",
            name="ck_ledger_entry_type",
        ),
        CheckConstraint("scope_type IN ('organization', 'program', 'participant')", name="ck_ledger_scope_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    scope_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    scope_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    pool: Mapped[str] = mapped_column(String(20), nullable=False, default="simulated", index=True)
    amount_micros: Mapped[int] = mapped_column(BigInteger, nullable=False)
    balance_after_micros: Mapped[int] = mapped_column(BigInteger, nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    reservation_id: Mapped[int | None] = mapped_column(
        ForeignKey("budget_reservations.id", ondelete="SET NULL"), nullable=True
    )
    pricing_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("model_pricing_versions.id", ondelete="SET NULL"), nullable=True
    )
    model_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class GatewayRequest(Base):
    __tablename__ = "gateway_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('success', 'rejected', 'provider_error', 'timeout', 'unresolved')",
            name="ck_gateway_req_status",
        ),
        CheckConstraint(
            "accounting_state IN ('settled', 'released', 'unresolved', 'none')",
            name="ck_gateway_acct_state",
        ),
        Index("ix_gateway_req_created_program", "created_at", "program_id"),
        Index("ix_gateway_req_participant_created", "participant_id", "created_at"),
        Index("ix_gateway_req_org_created", "organization_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    organization_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"), nullable=False, index=True)
    participant_id: Mapped[int] = mapped_column(
        ForeignKey("participant_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    api_key_id: Mapped[int | None] = mapped_column(
        ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    pricing_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("model_pricing_versions.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    http_status: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(255), nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cached_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reasoning_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_cost_micros: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reserved_cost_micros: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    accounting_state: Mapped[str] = mapped_column(String(24), nullable=False, default="none", index=True)
    usage_metadata_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_role: Mapped[str] = mapped_column(String(20), nullable=False, default="system")
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(48), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
