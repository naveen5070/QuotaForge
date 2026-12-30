# Accounting & Budget Engine

## Precision & Units
- All monetary balances are stored as **64-bit signed integers in micro-dollars** (`1 USD = 1,000,000 micros`).
- Intermediate token-to-micro-dollar calculations use Python `decimal.Decimal` (never binary `float`).
- Pre-flight reservations round **up** (`ROUND_CEILING`); settlements round to nearest (`ROUND_HALF_UP`).

## Multi-Level Atomic Reservations
Every billable request reserves a conservative upper bound across three `BudgetAccount` scopes simultaneously:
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
If any level fails, the transaction rolls back and the gateway returns `402 Payment Required` before contacting the upstream LLM provider. Database transactions are **never** held open during upstream network calls.

## Settlement, Releases & Unresolved Entries
- **Normal completion with usage metadata**: Consumes actual cost, releases unused reserved funds, and writes `settlement` + `release` ledger entries.
- **Definitive non-billable error (e.g., 401/429)**: Releases 100% of the reservation.
- **Uncertain outcome (timeout, connection reset, or missing `usageMetadata`)**: Marks the `BudgetReservation` and `GatewayRequest` as `unresolved` so the held funds remain visible in **Admin → Request Logs** for manual reconciliation (`settle` or `release`).

## Versioned Pricing
`ModelPricingVersion` rows are immutable once created. Updating a model's price creates a new version (`version + 1`) so historical requests always retain the exact pricing version applied at the time of execution.
