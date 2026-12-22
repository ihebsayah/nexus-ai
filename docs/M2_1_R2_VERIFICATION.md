# M2.1-R2 — Overdue Projection Contract Verification

**Verdict: BLOCKED.** The authorized overdue projection correction is implemented
and verified offline. Independent review found three additional material contract
gaps that #025 did not authorize us to amend. No persistence implementation or
live PostgreSQL verification occurred.

## Baseline and scope

- Starting HEAD: `9f9ea8ce740a8a4af886e5ef2d05a08e040c38a3`.
- Starting worktree contained the expected uncommitted M2.1, R1, and #023 report
  changes. They were preserved.
- Frozen migration SHA-256 remains
  `b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c`.
- No adapter, SQL query, database session, dependency, Docker, MCP, FastAPI, or
  credential work was performed.

## Root cause and changes

FR-005 requires overdue results to include each order, its customer summary, and
the latest shipment event. The prior port returned only `OrderRecord`, forcing
per-order reads or an interface bypass. R1 separately established the single
database evaluation timestamp contract.

Added `OverdueOrderProjection` in `backend/src/nexus/domain/tool_contracts.py`
with:

- `order: OrderSummary`
- `customer: CustomerSummary` (ID and name only)
- `latest_shipment_event: ShipmentEventSummary | None`

Construction checks customer/order and event/order identity. Optional events
represent orders with no shipment-event record. The projection intentionally
does not duplicate `OverdueOrder`'s calculated `is_overdue`, `overdue_seconds`,
and `days_overdue`; the application maps the projection using the `TimedPage`
timestamp and existing pure domain rules.

`BusinessReadPort.overdue_orders` now returns
`TimedPage[OverdueOrderProjection]`, with no caller-provided clock. Its contract
documents eligible status/time rules, one projection per order, latest-event
ordering, order sorting, and order-level truncation. `TimedPage` remains mandatory,
aware, and UTC-normalized.

## Requirements-to-contract matrix

Sources: [REQUIREMENTS.md](REQUIREMENTS.md) FR-003–007 at lines 30–34, FR-010–015
at lines 37–42, and error mappings at lines 123–139;
[ARCHITECTURE.md](ARCHITECTURE.md#8-tool-contracts) §8 at lines 191–303;
[ROADMAP.md](ROADMAP.md#6-m2--read-only-tools-and-fastapi-api) M2 at lines 265–315.

| Tool / requirement | Inputs and validation | Result and repository contract | Business rules, metadata and tests | Compatibility |
| --- | --- | --- | --- | --- |
| `list_pending_orders` (FR-003, FR-007, FR-010) | Optional `customer_selector` with exactly one of UUID/email/name; `limit` defaults to 20, range 1–50. Strict parser rejects unknown fields, invalid UUIDs, blank text, and invalid bounds. | `PendingOrdersData` contains `OrderSummary` rows. Port resolves a selector to an ID/name summary, then reads orders by optional `customer_id`. Customer email is not returned. | Only `pending`; `created_at ASC, id ASC`; fetch one extra matching order for `truncated`. Page/metadata fields exist. Offline parser/result tests cover bounds and shape; SQL behavior is deferred. | PASS |
| `get_order_details` (FR-004, FR-010) | Required `order_id` UUID; `event_limit` defaults to 20, range 1–50. | `OrderDetailsData` requires one order summary, one customer ID/name summary, and event summaries. Port exposes order-by-ID, customer-by-ID, and bounded events-by-order; absence of order maps to `NOT_FOUND`. | Events order `occurred_at DESC, id DESC`; event page fetches one extra for truncation. Reads are a fixed number for one order, not per-row N+1. Missing customer for an existing order is adapter/data-integrity failure, not fabricated data. Offline contracts cover types and UUID/time constraints; SQL behavior is deferred. | PASS |
| `get_overdue_orders` (FR-005, FR-007, FR-010) | Optional customer selector; `limit` defaults to 20, range 1–50. No caller clock. | `TimedPage[OverdueOrderProjection]` returns order, ID/name customer, optional latest event, and the authoritative evaluation timestamp. Projection validates related IDs. Application maps it to `OverdueOrder`. | Exclude `delivered`/`cancelled`; require `expected_delivery_at < evaluated_at`; calculate seconds and complete 24-hour days with existing rules; order `expected_delivery_at ASC, id ASC`; truncation is based on an extra eligible order, not joined event rows. Offline tests cover timestamp retention, identity, optional events, boundary, and output mapping. Actual latest-event selection is deferred to adapter tests. | PASS at contract level |
| `get_customer_orders` (FR-006, FR-007, FR-010) | Required exact-one customer selector; optional documented status; `limit` defaults to 20, range 1–50. | Resolve zero/one/many matches through the customer selector port; unique ID then reads `Page[OrderRecord]`; `CustomerOrdersData` carries customer ID/name and order summaries. | `created_at DESC, id DESC`; fetch one extra order for truncation. Ambiguity carries candidate ID/name values and no orders. The repository returns an unrestricted sequence of matches, and the candidate result has no cap/truncation policy. | GAP: bounded ambiguity behavior is unspecified |
| Customer resolution across selector tools (FR-007; ARCHITECTURE.md lines 225–235, 292) | Exactly one of UUID/email/name; name/email exact case-insensitive matching. | `CustomerSelector` expresses the input; `resolve_customer` returns `Sequence[CustomerSummary]`, and ambiguity data holds a nonempty candidate tuple. | No candidate cap, truncation policy, or maximum returned match count is specified. A name may match more than one row. | GAP: bounded ambiguity output needs owner policy |
| Cross-tool result and errors (FR-011, FR-012, FR-013) | Exact error-code enum; retryability is checked against REQUIREMENTS §5.2. | `ToolResult` supports `ok`, `not_found`, `ambiguous_customer`, and `error` with constrained data/error combinations. `ToolError` carries a documented public code and retryability, but the repository port does not define typed persistence-failure outcomes or the timeout-vs-database-error handoff. Audit contracts are separate; no audit writer exists. | No raw selectors in error messages; customer email remains lookup-only. `ToolMetadata` expresses row count, truncation, and evaluated timestamp. The source documents do not define the row-count unit for nested results. | GAP: repository failure contract and row-count semantics need owner decisions |
| Readiness and liveness (FR-015, ADR-0004) | Fixed resource request; no caller SQL or view/column names. | Existing `ReadinessPort`, `ReadinessResourceRequest/Response`, and `/health`/`/ready` shape contracts from M2.1 remain unchanged. | M2.2A does not implement or verify readiness probes. | DEFERRED to M2.4 |

### Approved source projections

Source definitions in `backend/security/apply_security.sql` and
`backend/security/README.md` expose:

- `public.v_customers`: `id`, `name`, `email` (email for exact matching only).
- `public.v_orders`: `id`, `customer_id`, `status`, `created_at`,
  `expected_delivery_at`.
- `public.v_shipment_events`: `id`, `order_id`, `event_type`, `occurred_at`.

The overdue projection uses only fields available from those views. It adds no
columns, views, tables, indexes, or grants. The repository contract returns no
customer email.

## Projection invariants and ownership

Pure projection validation enforces customer ID equals order customer ID, and a
present event's order ID equals the projected order ID. Existing summary types
validate UUIDs, documented statuses/event types, and timezone-aware datetimes.

The collection-level rules belong to the future adapter and its tests: one row per
order, no duplicate order IDs, stable order-level sorting, one latest event at most,
and truncation determined before related rows can multiply results. No fake SQL
test or runtime collection validation was added to imply PostgreSQL behavior.

## Future bounded retrieval design

The preferred design is one bounded joined projection statement after capturing
the transaction-scoped database timestamp in the same short read-only transaction.
Select at most `limit + 1` eligible orders in deterministic order before adding
related data; attach the required customer row and at most one event selected by
`occurred_at DESC, id DESC`. A left join preserves orders with no events. Trim the
sentinel order only after deriving `truncated`. This is a fixed two client round
trips including timestamp capture; internal PostgreSQL plan operations are not
client-side N+1 round trips.

A bounded batch alternative reads the ordered `limit + 1` order set, then fetches
customer and latest-event projections for those IDs in fixed-size additional
queries. It avoids per-order calls but adds round trips and needs a stable
transaction snapshot across queries. The one-statement join avoids cross-statement
snapshot drift. No SQL, execution plan, performance measurement, or PostgreSQL
behavior was verified here.

## Verification

The known database opt-ins were inspected and set to `0`. Tests used `env -i`,
disabled pytest plugin autoload, and did not inherit database connection settings.

| Command | Result |
| --- | --- |
| `env -i PATH="$PATH" HOME="$HOME" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 .venv/bin/python -m pytest -q tests/test_m21_contracts.py tests/test_m21_r1_timed_page.py tests/test_m21_r2_overdue_projection.py` | Exit 0; 44 passed. |
| Same isolated environment and opt-ins, `.venv/bin/python -m pytest -q` | Exit 0; 154 passed, 151 skipped. Skips were existing PostgreSQL/security-runtime tests requiring separate opt-ins. One existing Starlette/httpx deprecation warning was observed. |
| `.venv/bin/ruff check .` | Exit 0; all checks passed. |
| `.venv/bin/ruff format --check .` | Exit 0; 43 files already formatted. |
| `.venv/bin/mypy --no-incremental` | Exit 0; no issues in 38 source files. |
| `git diff --check` | Pending final run. |

## Independent review and status

The independent reviewer returned **PARTIAL**. The R2 overdue projection itself
passed review: it carries database evaluation time, preserves optional latest
events, validates related identifiers, and supports order-level pagination. The
reviewer identified these unresolved material gaps:

1. **Ambiguous-customer output is unbounded.** `resolve_customer` returns an
   unrestricted `Sequence`, and `AmbiguousCustomerData.candidates` has no maximum
   or truncation policy. FR-007 and the architecture require candidate identifiers
   and names but do not say whether to return all or cap them. Approve a bound and
   its truncation behavior, or explicitly accept unbounded candidates.
2. **Repository failures have no typed outcome contract.** Public `ToolError`
   values do not specify how a repository reports `DB_TIMEOUT` versus `DB_ERROR`
   to the application without leaking driver exceptions. Approve a framework-
   independent repository failure contract or explicitly define the mapping
   boundary.
3. **`row_count` has no unit for nested results.** `ToolMetadata` only requires a
   nonnegative integer; details may contain one order plus multiple events. Define
   whether this counts primary records or nested records before result/audit
   acceptance.

No further source changes were made to address these findings because they extend
beyond the overdue projection authorized by #025. No M2.2A persistence adapter
has been implemented. Actual view permissions, SQL behavior, latest-event
selection, database-clock acquisition, N+1 avoidance, server timeout enforcement,
and query performance require the separately approved M2.2A/M2.2B stages.

## Follow-up #026

The owner-approved R3 contract finalization resolves the three decisions below:
bounded customer resolution, typed repository failures, and audit row-count
semantics. See [M2.1-R3 verification](M2_1_R3_VERIFICATION.md) for updated
contracts, tests, the complete refreshed matrix, and review status. The earlier
review findings remain accurately recorded here as historical R2 findings.
