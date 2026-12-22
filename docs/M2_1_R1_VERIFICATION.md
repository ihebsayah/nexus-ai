# M2.1-R1 — Database Clock Contract Correction

**Verdict: BLOCKED for M2.1 revalidation.** The authorized timestamp correction
is implemented and its offline checks pass. Independent review found a separate
material overdue-result projection gap in `BusinessReadPort`. #024 prohibits
expanding this amendment without owner authorization, so that gap remains open.

## Baseline and scope

- Repository root: `/Users/ihebsayah/Documents/my portfolio/nexus-ai`.
- Starting and final Git HEAD: `9f9ea8ce740a8a4af886e5ef2d05a08e040c38a3`.
- The expected uncommitted M2.1 files and #023 blocker report were present and
  preserved. No unrelated starting changes were found.
- Frozen migration SHA-256 remains
  `b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c`.
- No database connection, secret access, Docker operation, dependency change,
  adapter, MCP, FastAPI, or audit-writer implementation occurred.

## Root cause and contract correction

Before #024, `BusinessReadPort.overdue_orders` accepted `clock: datetime` from its
caller and returned `Page[OrderRecord]`. FR-005 requires the database clock for
the overdue cutoff and durations, while architecture requires database-derived
`evaluated_at` for time-sensitive results. A caller clock could disagree with the
database, and a plain `Page` could not return the authoritative timestamp for an
empty result.

Added `TimedPage[T]` to `backend/src/nexus/domain/order_rules.py`. It is frozen,
contains the existing `Page[T]` unchanged, requires `evaluated_at`, rejects naive
timestamps, and normalizes aware timestamps to UTC. The overdue port now has this
signature:

```python
overdue_orders(*, customer_id: UUID | None, limit: int) -> TimedPage[OrderRecord]
```

The caller-supplied clock was removed only from the repository boundary. The
existing explicit-clock parameters in pure `overdue_orders` and
`overdue_seconds` domain rules remain unchanged for deterministic use. Future
adapter code must use the same database-derived timestamp for filtering, every
duration calculation, and result metadata, including empty and truncated pages.

## Future adapter timestamp strategy

No SQL was implemented or executed. The following are design comparisons only:

| Strategy | Consistency and empty results | Trade-off |
| --- | --- | --- |
| Transaction-scoped timestamp (`now()` / `transaction_timestamp()`) | One stable value for the transaction; capture and return it separately so an empty result still carries it. Reuse the captured value in the overdue predicate and calculations. | Recommended for a short, read-only repository transaction. Requires keeping one connection/transaction open for timestamp capture and the bounded query; transaction duration must stay short. |
| Statement-scoped timestamp (`statement_timestamp()`) | Stable within one SQL statement. A single statement can use the same instant for predicate and calculated values, but a zero-row result does not naturally return a metadata row. Separate statements can observe different statement times. | Useful when the query itself returns a row; empty-page metadata needs additional query structure or another timestamp read. |
| Capture one database timestamp, then bind it throughout | The captured value is explicit, can be returned independently of rows, and can be used for the predicate and calculations. | Requires one timestamp read and one bounded business query on the same owned connection; the adapter must reuse the captured value exactly and avoid application-clock fallback. |

Recommended future implementation: inside one short read-only transaction, capture
the transaction-scoped database timestamp once, normalize the returned aware
datetime to UTC, bind that value into the overdue query, and return it in
`TimedPage`. This supports empty results and keeps filtering, duration calculation,
and metadata aligned. Connection ownership, transaction closure, and the 1.5s
statement timeout remain adapter responsibilities. These behaviors are not
verified against PostgreSQL here.

## Remaining read-port compatibility review

The independent reviewer confirmed a second material gap:

- FR-005 requires each overdue result to include the order, customer summary, and
  latest shipment event ([REQUIREMENTS.md](REQUIREMENTS.md#3-mvp-functional-requirements)
  line 32; [ARCHITECTURE.md](ARCHITECTURE.md#83-get_overdue_orders) lines 271–277).
- The output type `OverdueOrder` contains those fields
  (`backend/src/nexus/domain/tool_contracts.py:348-367`).
- The amended port returns only `TimedPage[OrderRecord]`
  (`backend/src/nexus/ports/contracts.py:45-48`). The only customer and event
  reads are one-customer and one-order-at-a-time (`:41-44`). A consumer must make
  per-order event/customer calls or bypass the declared port, creating an N+1
  pattern or violating the interface.

The other operations remain expressible through the existing port: pending and
customer-order pages return bounded ordered orders; order details are for one
order and have separate customer/event reads; selector resolution returns ID/name
summaries and can be ambiguity-bounded by its adapter. The reviewer identified no
additional material incompatibility in those operations.

The recommended separate owner-approved contract correction is a bounded timed
overdue projection containing an order, its ID/name customer summary, and its
latest shipment event when present. That would let one repository operation
return the required related data and timestamp without per-order calls. This
proposal is not implemented; it is outside #024's narrow amendment scope.

## Verification

Database-related test opt-ins were inspected and explicitly set to `0`; tests ran
under `env -i` with plugin autoload disabled and no inherited DB connection
settings.

| Command | Result |
| --- | --- |
| `env -i PATH="$PATH" HOME="$HOME" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 .venv/bin/python -m pytest -q tests/test_m21_contracts.py tests/test_m21_r1_timed_page.py` | Exit 0; 36 passed. |
| Same isolated environment and opt-ins, `.venv/bin/python -m pytest -q` | Exit 0; 146 passed, 151 skipped. Skips were the existing PostgreSQL/security runtime tests requiring separate opt-ins. One existing Starlette/httpx deprecation warning was observed. |
| `.venv/bin/ruff check .` | Exit 0; all checks passed. |
| `.venv/bin/ruff format --check .` | Exit 0; 42 files already formatted. |
| `.venv/bin/mypy --no-incremental` | Exit 0; no issues in 37 source files. |
| `git diff --check` | Exit 0; no whitespace errors. |

The independent reviewer confirmed the TimedPage correction, no caller clock in
the port, timestamp retention for empty/truncated results, and meaningful offline
tests. The reviewer also confirmed the remaining overdue related-data/N+1
incompatibility described above. No live database behavior is claimed.

## Result and next gate

The original #023 timestamp blocker is resolved in source. M2.1-R1 acceptance
remains **BLOCKED** by the separately scoped overdue projection contract issue.
M2.1 is not revalidated for resuming M2.2A. No M2.2A adapter implementation has
started. Obtain owner authorization for the second narrow contract correction,
then update the port and tests before resuming M2.2A under separate authorization.

## Follow-up #025

The authorized R2 correction now changes the overdue port to
`TimedPage[OverdueOrderProjection]`; see
[M2.1-R2 verification](M2_1_R2_VERIFICATION.md). Independent review confirmed
the order/customer/optional-event projection and its database-clock contract.
The full M2.1 revalidation remains **BLOCKED** by three additional contract
decisions recorded in the R2 report: bounded ambiguity candidates, typed
repository failure outcomes, and the `row_count` unit for nested results. No
M2.2A adapter code has been started.

## Follow-up #026

R3 retains `TimedPage` and the overdue projection while finalizing the adjacent
customer-resolution, repository-failure, and audit-count contracts. See
[M2.1-R3 verification](M2_1_R3_VERIFICATION.md) for final revalidation; no
database behavior was verified as part of that contract-only work.
