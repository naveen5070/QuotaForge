# Accounting & Budget Engine

## Precision & Units
- All monetary balances are stored as **64-bit signed integers in micro-dollars** (`1 USD = 1,000,000 micros`).
- Intermediate token-to-micro-dollar calculations use Python `decimal.Decimal` (never binary `float`).
- Pre-flight reservations round **up** (`ROUND_CEILING`); settlements round to nearest (`ROUND_HALF_UP`).

## Multi-Level Atomic Reservations & UTC Daily Cap
Every billable request reserves a conservative upper bound across three `BudgetAccount` scopes simultaneously in consistent lock order:
1. `organization`
2. `program`
3. `participant`

Reservations use atomic conditional `UPDATE` statements:
```sql
UPDATE budget_accounts
SET reserved_micros = reserved_micros + :amount
WHERE scope_type = :scope_type
  AND scope_id = :scope_id
  AND (allocated_micros - consumed_micros - reserved_micros) >= :amount
```
If `program.max_daily_cost_micros` is configured, it is enforced **transactionally inside the same locked reservation transaction** using the **UTC calendar day boundary (`00:00:00 UTC` to `23:59:59.999999 UTC`)**. Daily spend includes:
- Already settled daily reservations (`status = 'settled'`)
- Outstanding active reservations (`status = 'reserved'`)
- Pending reconciliation entries (`status = 'unresolved'`)
- The incoming request's conservative reservation (`amount_micros`)

If any level or the UTC daily cap fails, the transaction rolls back and the gateway returns `402 Payment Required` before contacting the upstream LLM provider. Database transactions are **never** held open during upstream network calls.

## Atomic Settlement, Releases & Overage Handling
- **Exactly-once claim:** `settle_reservation`, `release_reservation`, `mark_reservation_unresolved`, and `resolve_unresolved_reservation` atomically transition `BudgetReservation.status` via conditional `UPDATE ... WHERE status = 'reserved'` (or `'unresolved'`) before touching account balances, preventing duplicate settlements or release-vs-settle races.
- **Atomic account updates:** `BudgetAccount.reserved_micros` and `BudgetAccount.consumed_micros` are updated with atomic SQL arithmetic (`reserved_micros - reserved`, `consumed_micros + final_cost`) rather than read-modify-write.
- **Estimated vs. Strict Spending & Overage Discrepancies:** Pre-flight character-count token estimates (e.g., `ceil(chars / 2.0) + 64` for Gemini) are conservative heuristics rather than guaranteed upper bounds for dense/non-ASCII inputs. If actual provider usage exceeds the pre-flight reservation (`actual_cost > reserved_micros`), QuotaForge settles the **full actual cost** without silently discarding the discrepancy and records `[OVERAGE: +N micros]` in `AccountingLedgerEntry` plus an `accounting.overage_detected` audit event.
- **Uncertain outcome (timeout, connection reset, or missing `usageMetadata`):** Marks the `BudgetReservation` and `GatewayRequest` as `unresolved` so the held funds remain visible in **Admin → Request Logs** for manual reconciliation (`settle` or `release`).

## Versioned Pricing
`ModelPricingVersion` rows are immutable once created. Updating a model's price creates a new version (`version + 1`) so historical requests always retain the exact pricing version applied at the time of execution.
