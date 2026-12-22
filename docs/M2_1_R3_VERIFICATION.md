# M2.1-R3 — Contract Finalization Verification

**Verdict: PASS.** The three owner-approved decisions are implemented and
independently reviewed. Focused and full safe backend regressions, static checks,
and preservation checks pass. M2.1 is fully revalidated at the contract level;
this does not verify runtime/database behavior or mark M2.2A/M2 complete.

## Baseline and scope

- Repository root: `/Users/ihebsayah/Documents/my portfolio/nexus-ai`.
- Starting Git HEAD: `9f9ea8ce740a8a4af886e5ef2d05a08e040c38a3`; unchanged so far.
- Existing staged and unstaged M2.1, R1, R2, and verification work was present
  and preserved. This report and R3-specific additions are uncommitted.
- Frozen migration SHA-256 remains
  `b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c`.
- No nested `AGENTS.md` files were found under `backend/` or `docs/`.
- The migration defines nullable `audit_events.row_count integer` with
  `CHECK (row_count >= 0)`. Null is valid under SQL CHECK semantics; zero and
  positive counts satisfy the constraint. No schema change is needed.
- Approved customer view source remains `id`, `name`, and `email`; email is
  lookup-only. Order and event fields used by R1/R2 remain available in their
  approved views. No view/security source was changed.

## Decisions A–C

### A. Bounded customer resolution

`MAX_CUSTOMER_CANDIDATES` is the sole public candidate bound (10), and
`CUSTOMER_CANDIDATE_FETCH_LIMIT` is derived as 11. The `CustomerResolution`
contract distinguishes not-found, unique, and ambiguous states by candidate
cardinality; only a unique resolution exposes `.customer`. Candidate summaries
contain only UUID and name, must be unique, and use UUID-ascending order.
`customer_resolution_from_candidates` accepts no more than 11 matches, returns
the first 10, and uses the eleventh only to set `truncated`. Ten matches remain
untruncated; eleven matches return ten and `truncated=true`. The repository port
now returns this typed resolution and documents the bounded approved-view query
obligation. No fuzzy matching or selector behavior changed.

`AmbiguousCustomerData` independently enforces 2–10 unique, ordered candidates.
`ToolResult` requires ambiguous metadata to report zero business results and to
mirror candidate truncation. Ambiguity does not select a customer or authorize a
dependent order query. ID selectors remain UUID-typed and resolve to at most one.

### B. Typed repository failures

`nexus.ports.errors` defines `RepositoryError`, `RepositoryTimeoutError`, and
`RepositoryExecutionError` without SQLAlchemy, psycopg, FastAPI, or MCP imports.
Their messages are fixed and carry no driver text. The pure application mapper
maps timeout to retryable `DB_TIMEOUT` and other classified database execution
failure to retryable `DB_ERROR`; unsupported exceptions fail with `TypeError`
rather than being silently classified. Public `ToolError` retains only code and
retryability. Future adapters must translate actual deadline failures separately
from caller cancellation, preserve cancellation, avoid partial results and
automatic retries, release resources, and keep sensitive exception details out
of public output and unredacted logs. No driver translation or runtime handler
was implemented.

### C. Audit `row_count`

`successful_result_row_count` uses explicit result types: pending, overdue, and
customer-history results count their returned order rows; order details count
one order regardless of nested customer/events. A successful empty page is zero;
a truncated page counts only returned rows. Unknown data types raise `TypeError`.
`audit_row_count` returns that count only for `ToolStatus.OK`; not-found,
ambiguous, and error results return `None` for SQL NULL. Denied invocations,
request/pre-execution records, and errors likewise cannot carry a count.
`OutcomeAudit` compares a completed event's nullable count to the associated
typed result, distinguishing a successful empty result (0) from completed
ambiguity (NULL) and a not-found error outcome (NULL). Nested records and
internal candidates never inflate the count.

The frozen migration and model both allow NULL and enforce nonnegative values.
The accepted ADR-0003 lifecycle is preserved: request and decision correlation,
confirmed/definite-failure/uncertain persistence states, fail-closed result
release, and no automatic retry. No audit insert implementation was added.

## R1/R2 preservation

- `TimedPage[T]` remains frozen, requires aware `evaluated_at`, normalizes to UTC,
  and preserves timestamps for empty and truncated pages. The overdue port has
  no caller clock; explicit clocks remain in pure calculation rules.
- `OverdueOrderProjection` retains order, ID/name customer, optional latest event,
  matching identity checks, and the bounded order-level port semantics.
- No SQL or live database check establishes actual query behavior, timestamp
  acquisition, event selection, pagination, or query performance.

## Requirements-to-contract matrix

Sources: [REQUIREMENTS.md](REQUIREMENTS.md) FR-003–007, FR-010–013 and FR-015;
[ARCHITECTURE.md](ARCHITECTURE.md#8-tool-contracts) §8 and business rules;
[ROADMAP.md](ROADMAP.md#6-m2--read-only-tools-and-fastapi-api) M2; accepted
[ADR-0003](adr/0003-m2-tool-execution-and-audit-orchestration.md) and
[ADR-0004](adr/0004-m2-non-mutating-readiness.md); frozen migration
`backend/migrations/versions/0001_initial_schema.py`; approved views in
`backend/security/apply_security.sql` and `backend/security/README.md`.

| Tool / requirement | Input and resolution contract | Domain responsibility | Repository responsibility | Application responsibility | Audit / error contract | Tests and future obligation | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `list_pending_orders` / FR-003, 007, 010 | Strict optional selector; exactly one UUID/email/name key; `limit` 1–50 default 20; exact case-insensitive match; typed zero/unique/ambiguous resolution. | Pending status and `OrderSummary` vocabulary; email omitted from public summary. | Return bounded page ordered `created_at ASC, id ASC`; fetch one extra row for truncation; use approved views. | Parse strict inputs, stop on not-found/ambiguity before order lookup, shape `PendingOrdersData`, and set metadata from returned rows/page. | Count returned orders; ambiguity has no dependent query and audit count NULL; classified DB failures map to fixed retryable codes. | Parser/summary tests; approved-view parameterized query and timeout later. | PASS contract; adapter DEFERRED |
| `get_order_details` / FR-004, 010 | Required UUID `order_id`; `event_limit` 1–50 default 20; unknown order has typed not-found result. | Type order/customer/event summaries; absent event collection is empty. | Read one order, its ID/name customer, and bounded events ordered `occurred_at DESC, id DESC`; missing customer for existing order is integrity failure. | Convert absence to not-found; assemble one details result; reject partial related data on repository failure. | Successful result count is 1 regardless of nested event/customer count; not-found audit count NULL; DB failures map without partial result. | Input/result contracts and existing offline tests; approved-view query and consistency later. | PASS contract; adapter DEFERRED |
| `get_overdue_orders` / FR-005, 007, 010 | Optional selector as above; `limit` 1–50 default 20; no caller-supplied clock. | `TimedPage[OverdueOrderProjection]`; calculate overdue values from the same evaluation time; enforce documented terminal/boundary semantics. | Return one bounded projection per order with optional latest event; sort `expected_delivery_at ASC, id ASC`; order-level truncation. | Resolve selectors before query, map projections to tool output, and carry `evaluated_at` into calculations and metadata. | Count returned projections only; ambiguity/errors produce no partial result; preserve timeout/error retryability. | R1/R2/R3 offline suites cover timestamps, identity, optional events and count; SQL and permission checks later. | PASS contract; adapter DEFERRED |
| `get_customer_orders` / FR-006, 007, 010 | Required exact-one selector; optional status; `limit` 1–50 default 20; resolution returns zero, one, or up to ten ordered candidates from at most eleven matches. | Candidate identity/name privacy and ambiguous state; no automatic selection. | Match exact approved-view name/email; deterministic UUID ordering; inspect at most 11; return bounded typed resolution. | Map zero to not-found, one to customer history, many to ambiguity with no order lookup; propagate candidate truncation. | Successful result counts order rows; ambiguous/not-found audit count is NULL. | Tests cover 0, 1, 2, 9, 10, 11 matches, sentinel, ordering and uniqueness; database matching later. | PASS contract; adapter DEFERRED |
| Cross-tool inputs / FR-007, FR-010 | Parser rejects unknown fields, invalid UUIDs, blank text, invalid statuses, and out-of-range limits; ID and name/email selectors remain distinct; no fuzzy matching. | Candidate summaries expose only ID/name; deterministic UUID order; at most 10 exposed and 11 examined; no selection on ambiguity. | Approved-view lookup is bounded, exact, parameterized, and returns typed resolution; no email in results. | Stop before dependent reads on ambiguity; map resolution to tool result without raw selector leakage. | Fixed public codes/retryability; no raw selector in errors or audit. | `test_m21_contracts.py` and R3 resolution tests; database matching later. | PASS contract; query DEFERRED |
| Cross-tool repository failures / FR-011, NFR-013 | Framework-independent typed timeout and execution failures at the port boundary. | Error code vocabulary and retryability remain the documented `DB_TIMEOUT` / `DB_ERROR` semantics. | Adapters translate only actual database deadline/execution failures; cancellation, programming errors, and invalid input remain distinct; no partial results or automatic retries. | Map typed failures to safe `ToolError`; preserve cancellation and resource ownership. | Timeout → `DB_TIMEOUT`, other classified DB execution → `DB_ERROR`; both HTTP 503/retryable; no driver text. | R3 hierarchy/mapping tests; driver translation and HTTP runtime mapping are not claimed. | PASS contract; runtime DEFERRED |
| Cross-tool audit / FR-012, ADR-0003 | Request/invocation UUID and ordinal; hash remains opaque. | Count only top-level successful results: pending N, details 1, overdue N, history N; successful empty 0; nested/sentinel rows excluded. | Repository/internal rows and candidate matches do not define the audit count. | Compute count from typed result; validate it against terminal event; preserve confirmed/definite-failure/uncertain persistence and fail-closed release. | Denied, failed, ambiguous, not-found, request, and pre-execution decision counts are NULL. | R3 count/lifecycle tests; frozen nullable integer/check compatible; writer deferred. | PASS contract; writer DEFERRED |
| Allowlist / readiness / FR-015, ADR-0004 | Four server-side tool names; fixed readiness resource request/response. | No arbitrary SQL/resource names; health/readiness semantics remain distinct. | Readiness port only addresses fixed resource; no arbitrary business query implied. | Enforce tool allowlist; readiness remains outside business audit per ADR-0004. | `TOOL_POLICY_DENIED` is representable; readiness has its own status-only contract. | Existing M2.1 tests; MCP/FastAPI routes and actual probes later. | PASS contract; runtime DEFERRED |

### Later-stage decisions classified

| Item | Classification | Reason and gate |
| --- | --- | --- |
| Normalized argument hash algorithm/canonical serialization | DEFERRED | M2.1 accepts only the opaque typed hash wrapper and never stores raw arguments. Choose/test the producer format before audit persistence; not a business tool contract incompatibility. |
| MCP SDK metadata mapping | DEFERRED | ADR-0003 records an SDK-supported context mechanism; verify the selected SDK mapping in M2.3 before runtime integration. |
| MCP transport failure public mapping | DEFERRED, owner decision before M2.3 | Requirements define no transport-specific public code and ADR-0003 forbids inventing one. Runtime transport must remain sanitized; decide mapping before implementing the affected handler. No current business repository contract gap. |
| Malformed pre-gateway MCP frames and audit boundary | DEFERRED, owner decision before M2.3/M2.4 | ADR-0003 explicitly leaves pre-acceptance frames outside accepted-request audit contracts. Define operational handling before transport/audit runtime; it does not prevent expressing accepted application requests. |

## Verification

Database opt-ins were inspected in test fixtures. Run all commands with plugin
autoload disabled, `env -i`, no inherited database connection values, and these
known opt-ins set to zero: `NEXUS_M13_ALLOW_DB_TESTS`,
`NEXUS_M13_ALLOW_TEST_DOWNGRADE`, `NEXUS_M14_ALLOW_DB_TESTS`,
`NEXUS_M14_ALLOW_VERIFIER_READS`, `NEXUS_M15_ALLOW_DB_READS`, and
`NEXUS_M15_ALLOW_CONSTRAINT_WRITES`. Additional opt-ins must be searched before
the full run.

| Command | Result |
| --- | --- |
| `env -i PATH="$PATH" HOME="$HOME" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 .venv/bin/python -m pytest -q tests/test_m21_contracts.py tests/test_m21_r1_timed_page.py tests/test_m21_r2_overdue_projection.py tests/test_m21_r3_contract_finalization.py` (cwd `backend/`) | Exit 0; 63 passed. |
| Same isolated `env -i` command and opt-ins, `.venv/bin/python -m pytest -q` (cwd `backend/`) | Exit 0; 173 passed, 151 skipped. Skips are existing PostgreSQL/schema/security-runtime tests that require explicit opt-ins. One existing Starlette/httpx deprecation warning. Compared with reported baseline: +19 passed, same 151 skipped. |
| `.venv/bin/ruff check .` | Exit 0; all checks passed. |
| `.venv/bin/ruff format --check .` | Exit 0; 46 files already formatted. |
| `.venv/bin/mypy --no-incremental` | Exit 0; no issues in 41 source files. |
| `git diff --check HEAD` | Exit 0; no whitespace errors across staged and unstaged tracked changes. |

The focused R3 suite contains 63 passing tests, including 27 original M2.1
contract tests, R1/R2 preservation tests, and R3 boundary/mapping/count tests.
All known database opt-ins were set to `0`; source inspection found no other
database opt-in names. The skipped tests were not treated as passing integration
checks.

## Independent review and preservation

- Independent reviewer verdict: **PASS**, no material contract findings. The
  reviewer checked Decisions A–C, schema compatibility, R1/R2, the complete
  matrix, tests, and preservation. Earlier review findings were fixed by adding
  negative/unsupported-count tests, clarifying not-found audit mapping, and
  completing all eight matrix columns.
- Final HEAD remains
  `9f9ea8ce740a8a4af886e5ef2d05a08e040c38a3`.
- Frozen migration hash remains
  `b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c`.
- Protected-file comparison exited 0 with no diff for migration/security,
  Compose/infrastructure, dependency manifests and locks, M1.5 seed sources and
  tests, ADR-0001/0002, OpenCode configuration/instructions, and frontend.
- ADR-0001 and ADR-0002 remain Proposed; ADR-0003 and ADR-0004 remain Accepted.
- `infra/.env` and `infra/.env.runtime` are ignored by `.gitignore` and absent
  from tracked paths. Their contents were not read.
- Git HEAD was not changed and no commit or push occurred. Existing staged and
  unstaged M2.1/R1/R2 work remains present alongside the R3 changes.
- `git diff --check` exited 0. No live database preservation check was performed.
- An additional trailing-whitespace scan found none in all 21 changed or
  untracked files.

## Files created and modified

R3 source changes: modified `backend/src/nexus/domain/tool_contracts.py`,
`backend/src/nexus/ports/contracts.py`, `backend/src/nexus/application/contracts.py`,
and `backend/tests/test_m21_contracts.py`; added
`backend/src/nexus/ports/errors.py`,
`backend/src/nexus/application/error_mapping.py`, and
`backend/tests/test_m21_r3_contract_finalization.py`.

R3 documentation changes: modified `docs/ARCHITECTURE.md`,
`docs/REQUIREMENTS.md`, and ADR-0003; added this report. Concise #026 follow-ups
were appended to the M2.1, R1, R2, and M2.2A verification reports. Earlier
staged M2.1/R1/R2 source and reports were preserved, not recreated or discarded.

## Current gate

M2.1 is fully revalidated at the contract level, and the five identified
contract blockers (R1, R2, and R3 decisions A–C) are resolved. M2.2A is ready to
resume only after separate owner authorization. Persistence adapters, SQL,
database integration, audit writing, MCP/FastAPI runtime behavior, normalized
hash production, SDK metadata mapping, transport-failure policy, and malformed
pre-gateway frame handling remain later-stage obligations. No M2.2A or overall
M2 PASS is claimed.
