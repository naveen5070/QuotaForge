"""Atomic budget reservation, settlement, release, and ledger engine."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models import AccountingLedgerEntry, BudgetAccount, BudgetReservation


class InsufficientBudgetError(Exception):
    """Raised when organization, program, or participant budget cannot cover a reservation."""

    def __init__(self, scope: str, message: str) -> None:
        super().__init__(message)
        self.scope = scope


@dataclass
class ReservationResult:
    reservation: BudgetReservation
    is_idempotent_replay: bool = False


def get_or_create_budget_account(
    db: Session,
    scope_type: str,
    scope_id: int,
    initial_allocated_micros: int = 0,
) -> BudgetAccount:
    acct = db.scalar(
        select(BudgetAccount).where(
            BudgetAccount.scope_type == scope_type,
            BudgetAccount.scope_id == scope_id,
        )
    )
    if acct is None:
        acct = BudgetAccount(
            scope_type=scope_type,
            scope_id=scope_id,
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
) -> BudgetAccount:
    """Atomically adjust a budget account's allocated_micros and record a ledger entry."""
    acct = get_or_create_budget_account(db, scope_type, scope_id, 0)
    new_allocated = acct.allocated_micros + delta_micros
    if new_allocated < 0:
        raise ValueError("Budget allocation cannot become negative.")
    acct.allocated_micros = new_allocated
    acct.updated_at = utcnow()
    db.flush()

    avail = available_micros(acct)
    db.add(
        AccountingLedgerEntry(
            entry_type=entry_type,
            scope_type=scope_type,
            scope_id=scope_id,
            amount_micros=delta_micros,
            balance_after_micros=avail,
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
) -> ReservationResult:
    """Atomically reserve funds across organization, program, and participant accounts.

    Uses conditional atomic UPDATE statements so concurrent requests cannot overspend
    shared organization, program, or participant budgets.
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
                (BudgetAccount.allocated_micros - BudgetAccount.consumed_micros - BudgetAccount.reserved_micros)
                >= amount_micros,
            )
            .values(
                reserved_micros=BudgetAccount.reserved_micros + amount_micros,
                updated_at=utcnow(),
            )
        )
        res = db.execute(stmt)
        if res.rowcount != 1:
            db.rollback()
            raise InsufficientBudgetError(
                scope_type,
                f"Insufficient available {scope_type} budget for this request.",
            )

    reservation = BudgetReservation(
        request_id=request_id,
        idempotency_key=idempotency_key,
        organization_id=organization_id,
        program_id=program_id,
        participant_id=participant_id,
        pricing_version_id=pricing_version_id,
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
            )
        )
        assert acct is not None
        db.add(
            AccountingLedgerEntry(
                entry_type="reservation",
                scope_type=scope_type,
                scope_id=scope_id,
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


def settle_reservation(
    db: Session,
    *,
    request_id: str,
    actual_cost_micros: int,
    model_id: str,
) -> BudgetReservation | None:
    """Idempotently settle a reservation, consuming actual cost and releasing unused funds."""
    reservation = db.scalar(
        select(BudgetReservation).where(BudgetReservation.request_id == request_id)
    )
    if reservation is None:
        return None
    if reservation.status != "reserved":
        return reservation

    reserved = reservation.reserved_micros
    unused = max(0, reserved - actual_cost_micros)

    scopes = [
        ("organization", reservation.organization_id),
        ("program", reservation.program_id),
        ("participant", reservation.participant_id),
    ]
    for scope_type, scope_id in scopes:
        acct = db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == scope_type,
                BudgetAccount.scope_id == scope_id,
            )
        )
        if acct is None:
            continue
        acct.reserved_micros = max(0, acct.reserved_micros - reserved)
        acct.consumed_micros = acct.consumed_micros + actual_cost_micros
        acct.updated_at = utcnow()
        db.flush()

        db.add(
            AccountingLedgerEntry(
                entry_type="settlement",
                scope_type=scope_type,
                scope_id=scope_id,
                amount_micros=-actual_cost_micros,
                balance_after_micros=available_micros(acct),
                request_id=request_id,
                reservation_id=reservation.id,
                pricing_version_id=reservation.pricing_version_id,
                model_id=model_id,
                description=f"Settled actual usage ({actual_cost_micros} micros)",
            )
        )
        if unused > 0:
            db.add(
                AccountingLedgerEntry(
                    entry_type="release",
                    scope_type=scope_type,
                    scope_id=scope_id,
                    amount_micros=unused,
                    balance_after_micros=available_micros(acct),
                    request_id=request_id,
                    reservation_id=reservation.id,
                    pricing_version_id=reservation.pricing_version_id,
                    model_id=model_id,
                    description=f"Released unused reservation ({unused} micros)",
                )
            )

    reservation.status = "settled"
    reservation.settled_micros = actual_cost_micros
    reservation.settled_at = utcnow()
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
    """Idempotently release 100% of a reservation when no billable provider work occurred."""
    reservation = db.scalar(
        select(BudgetReservation).where(BudgetReservation.request_id == request_id)
    )
    if reservation is None:
        return None
    if reservation.status != "reserved":
        return reservation

    reserved = reservation.reserved_micros
    scopes = [
        ("organization", reservation.organization_id),
        ("program", reservation.program_id),
        ("participant", reservation.participant_id),
    ]
    for scope_type, scope_id in scopes:
        acct = db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == scope_type,
                BudgetAccount.scope_id == scope_id,
            )
        )
        if acct is None:
            continue
        acct.reserved_micros = max(0, acct.reserved_micros - reserved)
        acct.updated_at = utcnow()
        db.flush()
        db.add(
            AccountingLedgerEntry(
                entry_type="release",
                scope_type=scope_type,
                scope_id=scope_id,
                amount_micros=reserved,
                balance_after_micros=available_micros(acct),
                request_id=request_id,
                reservation_id=reservation.id,
                pricing_version_id=reservation.pricing_version_id,
                model_id=model_id,
                description=f"Released reservation: {reason}",
            )
        )

    reservation.status = "released"
    reservation.settled_micros = 0
    reservation.settled_at = utcnow()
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
    """Hold reservation in unresolved state when provider outcome is uncertain."""
    reservation = db.scalar(
        select(BudgetReservation).where(BudgetReservation.request_id == request_id)
    )
    if reservation is None:
        return None
    if reservation.status != "reserved":
        return reservation

    reservation.status = "unresolved"
    db.flush()

    acct = db.scalar(
        select(BudgetAccount).where(
            BudgetAccount.scope_type == "participant",
            BudgetAccount.scope_id == reservation.participant_id,
        )
    )
    bal = available_micros(acct) if acct else 0
    db.add(
        AccountingLedgerEntry(
            entry_type="unresolved_hold",
            scope_type="participant",
            scope_id=reservation.participant_id,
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
    """Admin reconciliation for an unresolved reservation ('settle' or 'release')."""
    reservation = db.scalar(
        select(BudgetReservation).where(BudgetReservation.request_id == request_id)
    )
    if reservation is None:
        raise ValueError("Reservation not found.")
    if reservation.status != "unresolved":
        raise ValueError(f"Reservation is already in '{reservation.status}' state.")

    reserved = reservation.reserved_micros
    final_cost = settled_micros if action == "settle" else 0
    scopes = [
        ("organization", reservation.organization_id),
        ("program", reservation.program_id),
        ("participant", reservation.participant_id),
    ]
    for scope_type, scope_id in scopes:
        acct = db.scalar(
            select(BudgetAccount).where(
                BudgetAccount.scope_type == scope_type,
                BudgetAccount.scope_id == scope_id,
            )
        )
        if acct is None:
            continue
        acct.reserved_micros = max(0, acct.reserved_micros - reserved)
        acct.consumed_micros = acct.consumed_micros + final_cost
        acct.updated_at = utcnow()
        db.flush()
        db.add(
            AccountingLedgerEntry(
                entry_type="settlement" if action == "settle" else "release",
                scope_type=scope_type,
                scope_id=scope_id,
                amount_micros=-final_cost if action == "settle" else reserved,
                balance_after_micros=available_micros(acct),
                request_id=request_id,
                reservation_id=reservation.id,
                pricing_version_id=reservation.pricing_version_id,
                description=f"Admin resolved ({action}): {note}",
                created_by_user_id=actor_user_id,
            )
        )

    reservation.status = "settled" if action == "settle" else "released"
    reservation.settled_micros = final_cost
    reservation.settled_at = utcnow()
    db.commit()
    db.refresh(reservation)
    return reservation
