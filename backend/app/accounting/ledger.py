"""Atomic budget reservation, settlement, release, and ledger engine."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models import AccountingLedgerEntry, BudgetAccount, BudgetReservation


class InsufficientBudgetError(Exception):
    """Raised when organization, program, program daily, or participant budget cannot cover a reservation."""

    def __init__(self, scope: str, message: str) -> None:
        super().__init__(message)
        self.scope = scope


@dataclass
class ReservationResult:
    reservation: BudgetReservation
    is_idempotent_replay: bool = False


def _utc_day_start():
    now = utcnow()
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def get_or_create_budget_account(
    db: Session,
    scope_type: str,
    scope_id: int,
    initial_allocated_micros: int = 0,
    pool: str = "simulated",
) -> BudgetAccount:
    acct = db.scalar(
        select(BudgetAccount).where(
            BudgetAccount.scope_type == scope_type,
            BudgetAccount.scope_id == scope_id,
            BudgetAccount.pool == pool,
        )
    )
    if acct is None:
        acct = BudgetAccount(
            scope_type=scope_type,
            scope_id=scope_id,
            pool=pool,
            allocated_micros=initial_allocated_micros,
            consumed_micros=0,
            reserved_micros=0,
        )
        db.add(acct)
        db.flush()
    return acct


def available_micros(account: BudgetAccount) -> int:
    return max(0, account.allocated_micros - account.consumed_micros - account.reserved_micros)


def allocate_or_adjust_budget(
    db: Session,
    *,
    scope_type: str,
    scope_id: int,
    delta_micros: int,
    description: str,
    actor_user_id: int | None,
    entry_type: str = "adjustment",
    pool: str = "simulated",
) -> BudgetAccount:
    """Atomically adjust a budget account's allocated_micros and record a ledger entry."""
    get_or_create_budget_account(db, scope_type, scope_id, 0, pool=pool)
    now = utcnow()
    res = db.execute(
        update(BudgetAccount)
        .where(
            BudgetAccount.scope_type == scope_type,
            BudgetAccount.scope_id == scope_id,
            BudgetAccount.pool == pool,
            (BudgetAccount.allocated_micros + delta_micros) >= 0,
        )
        .values(
            allocated_micros=BudgetAccount.allocated_micros + delta_micros,
            updated_at=now,
        )
    )
    if res.rowcount != 1:
        raise ValueError("Budget allocation cannot become negative.")

    acct = db.scalar(
        select(BudgetAccount).where(
            BudgetAccount.scope_type == scope_type,
            BudgetAccount.scope_id == scope_id,
            BudgetAccount.pool == pool,
        )
    )
    assert acct is not None
    db.add(
        AccountingLedgerEntry(
            entry_type=entry_type,
            scope_type=scope_type,
            scope_id=scope_id,
            pool=pool,
            amount_micros=delta_micros,
            balance_after_micros=available_micros(acct),
            description=description,
            created_by_user_id=actor_user_id,
        )
    )
    return acct


def reserve_budget_atomic(
    db: Session,
    *,
    request_id: str,
    idempotency_key: str | None,
    organization_id: int,
    program_id: int,
    participant_id: int,
    pricing_version_id: int,
    amount_micros: int,
    model_id: str,
    program_max_daily_cost_micros: int | None = None,
    pool: str = "simulated",
) -> ReservationResult:
    """Atomically reserve funds across organization, program, and participant accounts.

    Uses conditional atomic UPDATE statements in consistent lock order
    (organization -> program -> participant) so concurrent requests cannot overspend
    shared budgets or bypass the UTC daily program cap.
    """
    if idempotency_key:
        existing = db.scalar(
            select(BudgetReservation).where(
                BudgetReservation.participant_id == participant_id,
                BudgetReservation.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return ReservationResult(reservation=existing, is_idempotent_replay=True)

    now = utcnow()
    scopes = [
        ("organization", organization_id),
        ("program", program_id),
        ("participant", participant_id),
    ]

    for scope_type, scope_id in scopes:
        stmt = (
            update(BudgetAccount)
            .where(
                BudgetAccount.scope_type == scope_type,
                BudgetAccount.scope_id == scope_id,
                BudgetAccount.pool == pool,
                (BudgetAccount.allocated_micros - BudgetAccount.consumed_micros - BudgetAccount.reserved_micros)
                >= amount_micros,
            )
            .values(
                reserved_micros=BudgetAccount.reserved_micros + amount_micros,
                updated_at=now,
            )
        )
        res = db.execute(stmt)
        if res.rowcount != 1:
            db.rollback()
            raise InsufficientBudgetError(
                scope_type,
                f"Insufficient available {scope_type} ({pool}) budget for this request.",
            )

    # Enforce UTC daily program cap while holding the program BudgetAccount row lock
    if program_max_daily_cost_micros is not None:
        day_start = _utc_day_start()
        settled_today = int(
            db.scalar(
                select(func.coalesce(func.sum(BudgetReservation.settled_micros), 0)).where(
                    BudgetReservation.program_id == program_id,
                    BudgetReservation.pool == pool,
                    BudgetReservation.created_at >= day_start,
                    BudgetReservation.status == "settled",
                )
            )
            or 0
        )
        pending_today = int(
            db.scalar(
                select(func.coalesce(func.sum(BudgetReservation.reserved_micros), 0)).where(
                    BudgetReservation.program_id == program_id,
                    BudgetReservation.pool == pool,
                    BudgetReservation.created_at >= day_start,
                    BudgetReservation.status.in_(["reserved", "unresolved"]),
                )
            )
            or 0
        )
        if (settled_today + pending_today + amount_micros) > program_max_daily_cost_micros:
            db.rollback()
            raise InsufficientBudgetError(
                "program_daily",
                "Program UTC daily spending limit (settled + reserved + unresolved) has been reached.",
            )

    reservation = BudgetReservation(
        request_id=request_id,
        idempotency_key=idempotency_key,
        organization_id=organization_id,
        program_id=program_id,
        participant_id=participant_id,
        pricing_version_id=pricing_version_id,
        pool=pool,
        reserved_micros=amount_micros,
        settled_micros=0,
        status="reserved",
    )
    db.add(reservation)
    db.flush()

    for scope_type, scope_id in scopes:
        acct = db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == scope_type,
                BudgetAccount.scope_id == scope_id,
                BudgetAccount.pool == pool,
            )
        )
        assert acct is not None
        db.add(
            AccountingLedgerEntry(
                entry_type="reservation",
                scope_type=scope_type,
                scope_id=scope_id,
                pool=pool,
                amount_micros=-amount_micros,
                balance_after_micros=available_micros(acct),
                request_id=request_id,
                reservation_id=reservation.id,
                pricing_version_id=pricing_version_id,
                model_id=model_id,
                description=f"Pre-flight reservation for {model_id}",
            )
        )

    db.commit()
    db.refresh(reservation)
    return ReservationResult(reservation=reservation, is_idempotent_replay=False)


def _apply_atomic_settlement_to_accounts(
    db: Session,
    *,
    reservation: BudgetReservation,
    reserved: int,
    final_cost: int,
    model_id: str | None,
    entry_action: str,
    settlement_desc: str,
    actor_user_id: int | None = None,
) -> None:
    """Apply atomic SQL arithmetic updates across organization -> program -> participant."""
    now = utcnow()
    unused = max(0, reserved - final_cost)
    overage = max(0, final_cost - reserved)

    scopes = [
        ("organization", reservation.organization_id),
        ("program", reservation.program_id),
        ("participant", reservation.participant_id),
    ]
    pool = reservation.pool or "simulated"
    for scope_type, scope_id in scopes:
        db.execute(
            update(BudgetAccount)
            .where(
                BudgetAccount.scope_type == scope_type,
                BudgetAccount.scope_id == scope_id,
                BudgetAccount.pool == pool,
            )
            .values(
                reserved_micros=case(
                    (BudgetAccount.reserved_micros >= reserved, BudgetAccount.reserved_micros - reserved),
                    else_=0,
                ),
                consumed_micros=BudgetAccount.consumed_micros + final_cost,
                updated_at=now,
            )
        )
        acct = db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == scope_type,
                BudgetAccount.scope_id == scope_id,
                BudgetAccount.pool == pool,
            )
        )
        if acct is None:
            continue
        avail = available_micros(acct)

        if entry_action == "settle":
            desc = settlement_desc
            if overage > 0:
                desc = f"{settlement_desc} [OVERAGE: +{overage} micros above reservation]"
            db.add(
                AccountingLedgerEntry(
                    entry_type="settlement",
                    scope_type=scope_type,
                    scope_id=scope_id,
                    pool=pool,
                    amount_micros=-final_cost,
                    balance_after_micros=avail,
                    request_id=reservation.request_id,
                    reservation_id=reservation.id,
                    pricing_version_id=reservation.pricing_version_id,
                    model_id=model_id,
                    description=desc[:255],
                    created_by_user_id=actor_user_id,
                )
            )
            if unused > 0:
                db.add(
                    AccountingLedgerEntry(
                        entry_type="release",
                        scope_type=scope_type,
                        scope_id=scope_id,
                        pool=pool,
                        amount_micros=unused,
                        balance_after_micros=avail,
                        request_id=reservation.request_id,
                        reservation_id=reservation.id,
                        pricing_version_id=reservation.pricing_version_id,
                        model_id=model_id,
                        description=f"Released unused reservation ({unused} micros)",
                        created_by_user_id=actor_user_id,
                    )
                )
        else:
            db.add(
                AccountingLedgerEntry(
                    entry_type="release",
                    scope_type=scope_type,
                    scope_id=scope_id,
                    pool=pool,
                    amount_micros=reserved,
                    balance_after_micros=avail,
                    request_id=reservation.request_id,
                    reservation_id=reservation.id,
                    pricing_version_id=reservation.pricing_version_id,
                    model_id=model_id,
                    description=settlement_desc[:255],
                    created_by_user_id=actor_user_id,
                )
            )


def settle_reservation(
    db: Session,
    *,
    request_id: str,
    actual_cost_micros: int,
    model_id: str,
) -> BudgetReservation | None:
    """Atomically and idempotently settle a reservation exactly once."""
    now = utcnow()
    claim = db.execute(
        update(BudgetReservation)
        .where(
            BudgetReservation.request_id == request_id,
            BudgetReservation.status == "reserved",
        )
        .values(
            status="settled",
            settled_micros=actual_cost_micros,
            settled_at=now,
        )
    )
    reservation = db.scalar(
        select(BudgetReservation).where(BudgetReservation.request_id == request_id)
    )
    if reservation is None:
        return None
    if claim.rowcount != 1:
        db.rollback()
        return reservation

    _apply_atomic_settlement_to_accounts(
        db,
        reservation=reservation,
        reserved=reservation.reserved_micros,
        final_cost=actual_cost_micros,
        model_id=model_id,
        entry_action="settle",
        settlement_desc=f"Settled actual usage ({actual_cost_micros} micros)",
    )
    db.commit()
    db.refresh(reservation)
    return reservation


def release_reservation(
    db: Session,
    *,
    request_id: str,
    model_id: str,
    reason: str,
) -> BudgetReservation | None:
    """Atomically and idempotently release 100% of a reservation exactly once."""
    now = utcnow()
    claim = db.execute(
        update(BudgetReservation)
        .where(
            BudgetReservation.request_id == request_id,
            BudgetReservation.status == "reserved",
        )
        .values(
            status="released",
            settled_micros=0,
            settled_at=now,
        )
    )
    reservation = db.scalar(
        select(BudgetReservation).where(BudgetReservation.request_id == request_id)
    )
    if reservation is None:
        return None
    if claim.rowcount != 1:
        db.rollback()
        return reservation

    _apply_atomic_settlement_to_accounts(
        db,
        reservation=reservation,
        reserved=reservation.reserved_micros,
        final_cost=0,
        model_id=model_id,
        entry_action="release",
        settlement_desc=f"Released reservation: {reason}",
    )
    db.commit()
    db.refresh(reservation)
    return reservation


def mark_reservation_unresolved(
    db: Session,
    *,
    request_id: str,
    model_id: str,
    reason: str,
) -> BudgetReservation | None:
    """Atomically hold reservation in unresolved state when provider outcome is uncertain."""
    claim = db.execute(
        update(BudgetReservation)
        .where(
            BudgetReservation.request_id == request_id,
            BudgetReservation.status == "reserved",
        )
        .values(status="unresolved")
    )
    reservation = db.scalar(
        select(BudgetReservation).where(BudgetReservation.request_id == request_id)
    )
    if reservation is None:
        return None
    if claim.rowcount != 1:
        db.rollback()
        return reservation

    pool = reservation.pool or "simulated"
    acct = db.scalar(
        select(BudgetAccount).where(
            BudgetAccount.scope_type == "participant",
            BudgetAccount.scope_id == reservation.participant_id,
            BudgetAccount.pool == pool,
        )
    )
    bal = available_micros(acct) if acct else 0
    db.add(
        AccountingLedgerEntry(
            entry_type="unresolved_hold",
            scope_type="participant",
            scope_id=reservation.participant_id,
            pool=pool,
            amount_micros=0,
            balance_after_micros=bal,
            request_id=request_id,
            reservation_id=reservation.id,
            pricing_version_id=reservation.pricing_version_id,
            model_id=model_id,
            description=f"Marked unresolved: {reason}",
        )
    )
    db.commit()
    db.refresh(reservation)
    return reservation


def resolve_unresolved_reservation(
    db: Session,
    *,
    request_id: str,
    action: str,
    settled_micros: int,
    actor_user_id: int,
    note: str,
) -> BudgetReservation:
    """Atomically reconcile an unresolved reservation ('settle' or 'release') exactly once."""
    now = utcnow()
    final_cost = settled_micros if action == "settle" else 0
    target_status = "settled" if action == "settle" else "released"

    claim = db.execute(
        update(BudgetReservation)
        .where(
            BudgetReservation.request_id == request_id,
            BudgetReservation.status == "unresolved",
        )
        .values(
            status=target_status,
            settled_micros=final_cost,
            settled_at=now,
        )
    )
    reservation = db.scalar(
        select(BudgetReservation).where(BudgetReservation.request_id == request_id)
    )
    if reservation is None:
        raise ValueError("Reservation not found.")
    if claim.rowcount != 1:
        db.rollback()
        raise ValueError(f"Reservation is already in '{reservation.status}' state.")

    _apply_atomic_settlement_to_accounts(
        db,
        reservation=reservation,
        reserved=reservation.reserved_micros,
        final_cost=final_cost,
        model_id=None,
        entry_action=action,
        settlement_desc=f"Admin resolved ({action}): {note}",
        actor_user_id=actor_user_id,
    )
    db.commit()
    db.refresh(reservation)
    return reservation
