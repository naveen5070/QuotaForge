"""Deterministic synthetic demo data seeder for QuotaForge."""

from __future__ import annotations

import hashlib
import random
import uuid
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.accounting.ledger import allocate_or_adjust_budget
from app.core.time import utcnow
from app.models import (
    AccountingLedgerEntry,
    ApiKey,
    AuditEvent,
    AuthActionToken,
    BudgetAccount,
    BudgetReservation,
    GatewayRequest,
    Invitation,
    LocalEmailMessage,
    ModelCatalog,
    ModelPricingVersion,
    Organization,
    OrganizationMembership,
    OrganizationModelOverride,
    ParticipantProfile,
    Program,
    ProviderCredential,
    User,
    UserSession,
)
from app.security.passwords import hash_password
from app.security.tokens import generate_api_key


def _ensure_models_and_pricing(db: Session) -> None:
    models = [
        {
            "model_id": "demo-chat",
            "display_name": "Demo Chat (Simulated)",
            "provider": "demo",
            "description": "Balanced deterministic simulated chat model for local evaluation.",
            "is_demo_only": True,
            "supports_reasoning_tokens": False,
            "in_micros": 500_000,   # $0.50 / 1M (explicitly fictional demo rate)
            "out_micros": 1_500_000, # $1.50 / 1M
            "source": "Fictional Demo Pricing v1",
            "verified": True,
        },
        {
            "model_id": "demo-reasoner",
            "display_name": "Demo Reasoner (Simulated)",
            "provider": "demo",
            "description": "Simulated reasoning model generating thought-token accounting entries.",
            "is_demo_only": True,
            "supports_reasoning_tokens": True,
            "in_micros": 1_200_000,
            "out_micros": 4_000_000,
            "source": "Fictional Demo Pricing v1",
            "verified": True,
        },
        {
            "model_id": "demo-fast",
            "display_name": "Demo Fast (Simulated)",
            "provider": "demo",
            "description": "Low-cost, low-latency simulated model for high-volume hackathon tasks.",
            "is_demo_only": True,
            "supports_reasoning_tokens": False,
            "in_micros": 150_000,
            "out_micros": 400_000,
            "source": "Fictional Demo Pricing v1",
            "verified": True,
        },
        {
            "model_id": "gemini-2.5-flash",
            "display_name": "Gemini 2.5 Flash (Live)",
            "provider": "gemini",
            "description": "Official Google Gemini 2.5 Flash model (requires LIVE mode + GEMINI_API_KEY).",
            "is_demo_only": False,
            "supports_reasoning_tokens": True,
            "in_micros": 0,
            "out_micros": 0,
            "source": "Unverified placeholder — set from official Gemini pricing before live billing",
            "verified": False,
        },
        {
            "model_id": "gemini-2.5-pro",
            "display_name": "Gemini 2.5 Pro (Live)",
            "provider": "gemini",
            "description": "Official Google Gemini 2.5 Pro model (requires LIVE mode + GEMINI_API_KEY).",
            "is_demo_only": False,
            "supports_reasoning_tokens": True,
            "in_micros": 0,
            "out_micros": 0,
            "source": "Unverified placeholder — set from official Gemini pricing before live billing",
            "verified": False,
        },
    ]

    for m in models:
        existing = db.scalar(select(ModelCatalog).where(ModelCatalog.model_id == m["model_id"]))
        if existing is None:
            cat = ModelCatalog(
                model_id=m["model_id"],
                display_name=m["display_name"],
                provider=m["provider"],
                description=m["description"],
                is_enabled=True,
                is_demo_only=m["is_demo_only"],
                supports_reasoning_tokens=m["supports_reasoning_tokens"],
            )
            db.add(cat)
            db.flush()
            db.add(
                ModelPricingVersion(
                    model_id=m["model_id"],
                    version=1,
                    provider=m["provider"],
                    input_cost_per_million_micros=m["in_micros"],
                    output_cost_per_million_micros=m["out_micros"],
                    cached_input_cost_per_million_micros=0,
                    reasoning_cost_per_million_micros=m["out_micros"],
                    pricing_source=m["source"],
                    is_verified=m["verified"],
                    is_active=True,
                )
            )


def ensure_models_and_pricing(db: Session) -> None:
    _ensure_models_and_pricing(db)
    db.commit()


def seed_demo_database(db: Session, *, force_reset: bool = False) -> None:
    """Populate deterministic synthetic demo data. Safe and idempotent.

    When force_reset=True, ONLY organizations with is_demo=True and their exclusively
    scoped child records are deleted. Real registered organizations, their users,
    credentials, budgets, programs, requests, and global model catalogs are preserved.
    """
    if force_reset:
        demo_org_ids = list(
            db.scalars(select(Organization.id).where(Organization.is_demo == True)).all()  # noqa: E712
        )
        if demo_org_ids:
            demo_program_ids = list(
                db.scalars(select(Program.id).where(Program.organization_id.in_(demo_org_ids))).all()
            )
            demo_participant_ids = list(
                db.scalars(
                    select(ParticipantProfile.id).where(
                        ParticipantProfile.organization_id.in_(demo_org_ids)
                    )
                ).all()
            )
            demo_member_user_ids = list(
                db.scalars(
                    select(OrganizationMembership.user_id).where(
                        OrganizationMembership.organization_id.in_(demo_org_ids)
                    )
                ).all()
            )
            # Only delete users who belong EXCLUSIVELY to demo org(s)
            shared_user_ids = (
                set(
                    db.scalars(
                        select(OrganizationMembership.user_id).where(
                            OrganizationMembership.user_id.in_(demo_member_user_ids),
                            OrganizationMembership.organization_id.notin_(demo_org_ids),
                        )
                    ).all()
                )
                if demo_member_user_ids
                else set()
            )
            exclusive_demo_user_ids = [
                uid for uid in set(demo_member_user_ids) if uid not in shared_user_ids
            ]

            db.execute(delete(AuditEvent).where(AuditEvent.organization_id.in_(demo_org_ids)))
            db.execute(delete(LocalEmailMessage).where(LocalEmailMessage.organization_id.in_(demo_org_ids)))
            db.execute(delete(Invitation).where(Invitation.organization_id.in_(demo_org_ids)))
            db.execute(delete(ProviderCredential).where(ProviderCredential.organization_id.in_(demo_org_ids)))
            db.execute(
                delete(OrganizationModelOverride).where(
                    OrganizationModelOverride.organization_id.in_(demo_org_ids)
                )
            )
            db.execute(delete(GatewayRequest).where(GatewayRequest.organization_id.in_(demo_org_ids)))

            demo_res_ids = list(
                db.scalars(
                    select(BudgetReservation.id).where(
                        BudgetReservation.organization_id.in_(demo_org_ids)
                    )
                ).all()
            )
            if demo_res_ids:
                db.execute(
                    delete(AccountingLedgerEntry).where(
                        AccountingLedgerEntry.reservation_id.in_(demo_res_ids)
                    )
                )
            db.execute(
                delete(AccountingLedgerEntry).where(
                    AccountingLedgerEntry.scope_type == "organization",
                    AccountingLedgerEntry.scope_id.in_(demo_org_ids),
                )
            )
            db.execute(
                delete(BudgetAccount).where(
                    BudgetAccount.scope_type == "organization",
                    BudgetAccount.scope_id.in_(demo_org_ids),
                )
            )
            if demo_program_ids:
                db.execute(
                    delete(AccountingLedgerEntry).where(
                        AccountingLedgerEntry.scope_type == "program",
                        AccountingLedgerEntry.scope_id.in_(demo_program_ids),
                    )
                )
                db.execute(
                    delete(BudgetAccount).where(
                        BudgetAccount.scope_type == "program",
                        BudgetAccount.scope_id.in_(demo_program_ids),
                    )
                )
            if demo_participant_ids:
                db.execute(
                    delete(AccountingLedgerEntry).where(
                        AccountingLedgerEntry.scope_type == "participant",
                        AccountingLedgerEntry.scope_id.in_(demo_participant_ids),
                    )
                )
                db.execute(
                    delete(BudgetAccount).where(
                        BudgetAccount.scope_type == "participant",
                        BudgetAccount.scope_id.in_(demo_participant_ids),
                    )
                )
                db.execute(delete(ApiKey).where(ApiKey.participant_id.in_(demo_participant_ids)))
            db.execute(
                delete(BudgetReservation).where(BudgetReservation.organization_id.in_(demo_org_ids))
            )
            db.execute(
                delete(ParticipantProfile).where(ParticipantProfile.organization_id.in_(demo_org_ids))
            )
            db.execute(delete(Program).where(Program.organization_id.in_(demo_org_ids)))
            db.execute(
                delete(OrganizationMembership).where(
                    OrganizationMembership.organization_id.in_(demo_org_ids)
                )
            )
            if exclusive_demo_user_ids:
                db.execute(delete(AuthActionToken).where(AuthActionToken.user_id.in_(exclusive_demo_user_ids)))
                db.execute(delete(UserSession).where(UserSession.user_id.in_(exclusive_demo_user_ids)))
                db.execute(delete(User).where(User.id.in_(exclusive_demo_user_ids)))
            db.execute(delete(Organization).where(Organization.id.in_(demo_org_ids)))
            db.commit()

    existing_demo = db.scalar(select(Organization).where(Organization.is_demo == True).limit(1))  # noqa: E712
    if existing_demo is not None:
        return

    rng = random.Random(20261230)
    now = utcnow()
    _ensure_models_and_pricing(db)

    org = Organization(
        name="QuotaForge Demo Organization",
        slug="quotaforge-demo-org",
        is_demo=True,
        operating_mode="simulated",
        intended_use="Hackathon & Evaluation Demo",
        expected_participants=50,
        timezone="UTC",
        onboarding_step=6,
        onboarding_completed_at=now,
    )
    db.add(org)
    db.flush()

    # Admin user (demo only)
    admin_user = User(
        email="admin@quotaforge.local",
        name="Alex Rivera (Demo Admin)",
        password_hash=hash_password("DemoAdmin!2026"),
        role="admin",
        is_active=True,
        email_verified=True,
        email_verified_at=now,
    )
    db.add(admin_user)
    db.flush()
    db.add(
        OrganizationMembership(
            organization_id=org.id,
            user_id=admin_user.id,
            role="owner",
            is_active=True,
        )
    )

    # Org budget: $2,500.00
    allocate_or_adjust_budget(
        db,
        scope_type="organization",
        scope_id=org.id,
        delta_micros=2_500_000_000,
        description="Initial demo organization budget ($2,500.00)",
        actor_user_id=admin_user.id,
        entry_type="allocation",
    )

    programs_spec = [
        {
            "name": "AI Developer Talent Hunt",
            "slug": "ai-developer-talent-hunt",
            "description": "48-hour competitive AI engineering hackathon with multi-model access.",
            "status": "active",
            "starts_at": now - timedelta(days=15),
            "ends_at": now + timedelta(days=14),
            "total_micros": 1_000_000_000,
            "default_micros": 15_000_000,
            "models": ["demo-chat", "demo-reasoner", "demo-fast"],
            "rpm": 40,
            "tpm": 80000,
            "max_out": 1024,
        },
        {
            "name": "Student AI Bootcamp",
            "slug": "student-ai-bootcamp",
            "description": "Cohort-based university workshop covering RAG and structured outputs.",
            "status": "active",
            "starts_at": now - timedelta(days=20),
            "ends_at": now + timedelta(days=7),
            "total_micros": 600_000_000,
            "default_micros": 10_000_000,
            "models": ["demo-chat", "demo-fast"],
            "rpm": 25,
            "tpm": 40000,
            "max_out": 768,
        },
        {
            "name": "Internal AI Workshop",
            "slug": "internal-ai-workshop",
            "description": "Hands-on engineering enablement sprint (closing within 36 hours).",
            "status": "active",
            "starts_at": now - timedelta(days=10),
            "ends_at": now + timedelta(hours=36),
            "total_micros": 400_000_000,
            "default_micros": 12_000_000,
            "models": ["demo-chat", "demo-reasoner", "demo-fast"],
            "rpm": 30,
            "tpm": 60000,
            "max_out": 1024,
        },
    ]

    programs: list[Program] = []
    for ps in programs_spec:
        prog = Program(
            organization_id=org.id,
            name=ps["name"],
            slug=ps["slug"],
            description=ps["description"],
            status=ps["status"],
            starts_at=ps["starts_at"],
            ends_at=ps["ends_at"],
            total_budget_micros=ps["total_micros"],
            default_participant_budget_micros=ps["default_micros"],
            allowed_models_json=ps["models"],
            rpm_limit=ps["rpm"],
            tpm_limit=ps["tpm"],
            max_output_tokens=ps["max_out"],
        )
        db.add(prog)
        db.flush()
        allocate_or_adjust_budget(
            db,
            scope_type="program",
            scope_id=prog.id,
            delta_micros=ps["total_micros"],
            description=f"Initial program allocation for {prog.name}",
            actor_user_id=admin_user.id,
            entry_type="allocation",
        )
        programs.append(prog)

    # 50 fictional participants (Maya Patel is participant #1)
    first_names = [
        "Maya", "Liam", "Sofia", "Noah", "Ananya", "Ethan", "Chloe", "Lucas", "Zara", "Mateo",
        "Hana", "Owen", "Nadia", "Caleb", "Elena", "Julian", "Kira", "Devon", "Sana", "Felix",
        "Rohan", "Clara", "Isaac", "Nora", "Tariq", "Leah", "Victor", "Amara", "Leo", "Tessa",
        "Arjun", "Mina", "Jasper", "Sienna", "Darius", "Iris", "Gavin", "Yuna", "Simon", "Lila",
        "Nikhil", "Freya", "Theo", "Camila", "omar", "Ruby", "Kian", "Aisha", "Miles", "Vera",
    ]
    last_names = [
        "Patel", "Chen", "Rodriguez", "Kim", "Sharma", "Brooks", "Tanaka", "Weber", "Hassan", "Silva",
        "Park", "Carter", "Alvarez", "Foster", "Novak", "Bennett", "Sato", "Hayes", "Malik", "Lindqvist",
    ]

    participants: list[ParticipantProfile] = []
    demo_pw_hash = hash_password("DemoUser!2026")
    for idx in range(50):
        fname = first_names[idx].capitalize()
        lname = last_names[idx % len(last_names)]
        full_name = f"{fname} {lname}"
        email = (
            "maya.patel@demo.quotaforge.local"
            if idx == 0
            else f"{fname.lower()}.{lname.lower()}.{idx + 1}@demo.quotaforge.local"
        )
        prog = programs[idx % len(programs)]

        if idx in (42, 43):
            p_status = "suspended"
        elif idx in (44, 45):
            p_status = "expired"
        else:
            p_status = "active"

        user = User(
            email=email,
            name=full_name,
            password_hash=demo_pw_hash,
            role="participant",
            is_active=(p_status != "revoked"),
            email_verified=True,
            email_verified_at=now,
        )
        db.add(user)
        db.flush()
        db.add(
            OrganizationMembership(
                organization_id=org.id,
                user_id=user.id,
                role="participant",
                is_active=(p_status != "revoked"),
            )
        )

        alloc_micros = prog.default_participant_budget_micros
        prof = ParticipantProfile(
            user_id=user.id,
            organization_id=org.id,
            program_id=prog.id,
            status=p_status,
            allow_self_key_rotation=True,
            expires_at=(now - timedelta(days=1)) if p_status == "expired" else prog.ends_at,
            last_activity_at=now - timedelta(hours=rng.randint(1, 120)),
        )
        db.add(prof)
        db.flush()

        allocate_or_adjust_budget(
            db,
            scope_type="participant",
            scope_id=prof.id,
            delta_micros=alloc_micros,
            description=f"Demo allocation for {full_name}",
            actor_user_id=admin_user.id,
            entry_type="allocation",
        )

        # Create 1 active key per active participant
        gen = generate_api_key("demo")
        db.add(
            ApiKey(
                participant_id=prof.id,
                program_id=prog.id,
                name="Primary Hackathon Key",
                key_prefix=gen.prefix,
                masked_key=gen.masked,
                key_hash=gen.key_hash,
                status="active" if p_status == "active" else "revoked",
                expires_at=prof.expires_at,
                last_used_at=prof.last_activity_at,
            )
        )
        participants.append(prof)

    db.flush()

    pricing_map = {
        pv.model_id: pv
        for pv in db.scalars(
            select(ModelPricingVersion).where(ModelPricingVersion.is_active == True)  # noqa: E712
        ).all()
    }

    # Generate 30 days of internally consistent synthetic requests
    org_acct = db.scalar(
        select(BudgetAccount).where(
            BudgetAccount.scope_type == "organization", BudgetAccount.scope_id == org.id
        )
    )
    assert org_acct is not None

    for req_idx in range(180):
        # Spread across participants (some high consumers, some low, keep Maya Patel clean with light usage)
        if req_idx < 3:
            prof = participants[0]  # Maya Patel: light usage so she has plenty of balance
        elif req_idx < 30:
            prof = participants[1]  # Exhausted / near-exhausted consumer
        elif req_idx < 50:
            prof = participants[2]  # Low-balance consumer
        else:
            prof = participants[rng.randint(3, 40)]

        prog = next(p for p in programs if p.id == prof.program_id)
        model_id = rng.choice(prog.allowed_models_json)
        pv = pricing_map[model_id]
        created_at = now - timedelta(days=rng.randint(0, 29), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
        req_id = f"req_demo_{hashlib.sha256(f'{req_idx}'.encode()).hexdigest()[:16]}"

        # Mix of outcomes
        outcome_roll = rng.random()
        if outcome_roll < 0.86:
            in_tok = rng.randint(120, 1400)
            out_tok = rng.randint(60, 650)
            reas_tok = rng.randint(40, 200) if model_id == "demo-reasoner" else 0
            # Scale cost slightly for demo visibility on heavy consumers
            cost_micros = max(
                1000,
                int(
                    (in_tok * pv.input_cost_per_million_micros) // 1_000_000
                    + (out_tok * pv.output_cost_per_million_micros) // 1_000_000
                    + (reas_tok * pv.reasoning_cost_per_million_micros) // 1_000_000
                ),
            )
            if prof.id == participants[1].id:
                cost_micros = 500_000  # $0.50 each -> ~27 requests = $13.50 / $15.00 (>=90%)
            elif prof.id == participants[2].id:
                cost_micros = 650_000

            p_acct = db.scalar(
                select(BudgetAccount).where(
                    BudgetAccount.scope_type == "participant", BudgetAccount.scope_id == prof.id
                )
            )
            prog_acct = db.scalar(
                select(BudgetAccount).where(
                    BudgetAccount.scope_type == "program", BudgetAccount.scope_id == prog.id
                )
            )
            if p_acct and prog_acct and (p_acct.allocated_micros - p_acct.consumed_micros) >= cost_micros:
                p_acct.consumed_micros += cost_micros
                prog_acct.consumed_micros += cost_micros
                org_acct.consumed_micros += cost_micros

                db.add(
                    GatewayRequest(
                        request_id=req_id,
                        organization_id=org.id,
                        program_id=prog.id,
                        participant_id=prof.id,
                        provider="demo",
                        model_id=model_id,
                        pricing_version_id=pv.id,
                        status="success",
                        http_status=200,
                        input_tokens=in_tok,
                        output_tokens=out_tok,
                        reasoning_tokens=reas_tok,
                        total_tokens=in_tok + out_tok + reas_tok,
                        estimated_cost_micros=cost_micros,
                        reserved_cost_micros=cost_micros + 500,
                        latency_ms=rng.randint(35, 240),
                        is_simulated=True,
                        accounting_state="settled",
                        usage_metadata_available=True,
                        created_at=created_at,
                    )
                )
        elif outcome_roll < 0.95:
            db.add(
                GatewayRequest(
                    request_id=req_id,
                    organization_id=org.id,
                    program_id=prog.id,
                    participant_id=prof.id,
                    provider="demo",
                    model_id=model_id,
                    pricing_version_id=pv.id,
                    status="rejected",
                    http_status=429,
                    error_code="rate_limit_exceeded",
                    error_message="Simulated rate limit exceeded.",
                    latency_ms=5,
                    is_simulated=True,
                    accounting_state="none",
                    usage_metadata_available=False,
                    created_at=created_at,
                )
            )
        else:
            db.add(
                GatewayRequest(
                    request_id=req_id,
                    organization_id=org.id,
                    program_id=prog.id,
                    participant_id=prof.id,
                    provider="demo",
                    model_id=model_id,
                    pricing_version_id=pv.id,
                    status="provider_error",
                    http_status=502,
                    error_code="simulated_upstream_error",
                    error_message="Simulated provider error (reservation released).",
                    latency_ms=110,
                    is_simulated=True,
                    accounting_state="released",
                    usage_metadata_available=False,
                    created_at=created_at,
                )
            )

    # Add 2 example unresolved accounting entries
    for u_idx in range(2):
        prof = participants[4 + u_idx]
        prog = next(p for p in programs if p.id == prof.program_id)
        pv = pricing_map["demo-chat"]
        u_req_id = f"req_demo_unresolved_{u_idx + 1}_{uuid.uuid4().hex[:8]}"
        hold_micros = 250_000

        for st, sid in [("organization", org.id), ("program", prog.id), ("participant", prof.id)]:
            acct = db.scalar(
                select(BudgetAccount).where(BudgetAccount.scope_type == st, BudgetAccount.scope_id == sid)
            )
            if acct:
                acct.reserved_micros += hold_micros

        db.add(
            BudgetReservation(
                request_id=u_req_id,
                organization_id=org.id,
                program_id=prog.id,
                participant_id=prof.id,
                pricing_version_id=pv.id,
                reserved_micros=hold_micros,
                settled_micros=0,
                status="unresolved",
            )
        )
        db.add(
            GatewayRequest(
                request_id=u_req_id,
                organization_id=org.id,
                program_id=prog.id,
                participant_id=prof.id,
                provider="demo",
                model_id="demo-chat",
                pricing_version_id=pv.id,
                status="unresolved",
                http_status=504,
                error_code="provider_timeout",
                error_message="Example unresolved timeout entry awaiting admin reconciliation.",
                reserved_cost_micros=hold_micros,
                latency_ms=30000,
                is_simulated=True,
                accounting_state="unresolved",
                usage_metadata_available=False,
                created_at=now - timedelta(hours=4 + u_idx),
            )
        )

    db.add(
        AuditEvent(
            organization_id=org.id,
            actor_user_id=admin_user.id,
            actor_role="admin",
            action="demo.seed_initialized",
            target_type="system",
            target_id="demo",
            metadata_json={"programs": 3, "participants": 50, "synthetic": True},
        )
    )
    db.commit()
