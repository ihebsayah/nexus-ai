# M2.2A — Read-only Persistence Verification

**Verdict: BLOCKED before implementation.** No M2.2A source or tests were
changed. The accepted M2.1 port cannot express a required database-clock result
without a contract change, and the #023 prompt says to report this before changing
that contract.

## Starting baseline and preservation

- Repository root: `/Users/ihebsayah/Documents/my portfolio/nexus-ai`.
- HEAD remained `9f9ea8ce740a8a4af886e5ef2d05a08e040c38a3`.
- The worktree contained the expected uncommitted M2.1 files before this step;
  they were preserved. This report is the only file added for M2.2A.
- `git diff --check` exited 0 before the report was added.
- The frozen migration SHA-256 remains
  `b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c`.
- No database, secret, Docker, MCP, or credential access occurred.

## Contract incompatibility

`backend/src/nexus/ports/contracts.py:46-48` defines:

```python
overdue_orders(*, customer_id, clock: datetime, limit) -> Page[OrderRecord]
```

That method accepts a clock from its caller but returns neither the database's
clock value nor `evaluated_at`. The port has no database-clock operation. This
cannot implement the requirements consistently:

- [REQUIREMENTS.md](REQUIREMENTS.md#3-mvp-functional-requirements) FR-005,
  line 32, requires the overdue boundary and calculated durations to use the
  database clock.
- [ARCHITECTURE.md](ARCHITECTURE.md#8-tool-contracts) lines 203–210 requires
  `evaluated_at` to come from the database clock for time-sensitive queries;
  lines 271–277 define overdue filtering, duration, ordering, and truncation.
- The M2.1 `ToolMetadata` contract requires `evaluated_at`, while `Page` carries
  only rows and `truncated`.

Using the caller's `clock` would make filtering and duration calculations depend
on a non-database timestamp. Filtering with SQL `now()` while calculating with a
caller timestamp could produce inconsistent results. Ignoring the supplied clock
still leaves no way to return the exact timestamp for result calculations and
metadata, including for an empty page.

An independent reviewer confirmed that there is no contract-preserving path
through the current port. This review was read-only and involved no database or
service access.

## Proposed resolution for owner decision

Before M2.2A implementation, authorize a narrow M2.1 port amendment. One suitable
shape is a typed timed page containing both `Page[OrderRecord]` and the exact
database `evaluated_at`; remove the caller-supplied `clock` from overdue lookup.
The adapter would capture one database timestamp and use that same value for the
overdue predicate, duration calculation, and response metadata, including when
the result has no rows. The contract and tests should define that consistency
rule before adapter code is written.

This proposal is not implemented or accepted. No M2.1 contract was changed.

## Checks and status

- `git rev-parse HEAD`: exit 0; expected HEAD observed.
- `git diff --check`: exit 0 before this report was added.
- Live PostgreSQL checks and adapter tests: not run; implementation stopped at
  the contract boundary.
- Historical cluster, schema, counts, credentials, and sequence values were not
  rechecked and are not claimed as fresh evidence.

All other M2.2A work remains unstarted. M2.2B, MCP, FastAPI, and later steps were
not begun. Resume after the owner explicitly authorizes the narrow contract
revision; then rerun M2.1 tests/review before continuing M2.2A.

## Follow-up #024

The authorized timestamp amendment is now implemented as `TimedPage` and the
overdue port no longer accepts an application clock. See
[M2.1-R1 verification](M2_1_R1_VERIFICATION.md) for offline results and the
independent review. That review found another material issue: the overdue port
returns only orders, while FR-005 requires customer summaries and latest shipment
events. The current contract therefore needs per-order lookups or a bypass, which
conflicts with the bounded, non-N+1 adapter requirement. #024 did not authorize
expanding its narrow correction, so no adapter implementation has begun and
M2.2A remains blocked pending a separate owner-approved port correction.

## Follow-up #025

The overdue projection and timed-page contract have since been amended under
explicit #024/#025 authorization; see
[M2.1-R2 verification](M2_1_R2_VERIFICATION.md). Independent review confirms
that projection resolves the previous per-order related-data port gap. M2.2A
remains blocked before implementation by three additional contract issues from
the comprehensive review: ambiguous-customer candidate bounds/truncation,
repository failure outcome typing, and the unit for `row_count` in nested tool
results. No adapter or database work was started.

## Follow-up #026

R3 implemented the approved bounded customer resolution, typed repository
failure, and audit-count contracts. See [M2.1-R3 verification](M2_1_R3_VERIFICATION.md)
for final contract review and current readiness status. No persistence adapter,
SQL, or database work occurred under #026.

## #027 Read-only implementation verification

**Preparation verdict: pending independent review.** This section records the
offline implementation and source-level checks for #027. No PostgreSQL
connection or SQL execution occurred.

### Starting baseline and scope

- Project root: `/Users/ihebsayah/Documents/my portfolio/nexus-ai`.
- Starting HEAD: `45ce52dc3e3d07412c6d2ce69c476a7e9df5b677` (`master`,
  `origin/master`), whose parent chain includes the prompt's older
  `9f9ea8ce740a8a4af886e5ef2d05a08e040c38a3` baseline and the intervening
  M2.1/R1/R2 contract commits.
- At the start of this implementation continuation, `git status --short`
  showed two untracked files already created for M2.2A
  (`business_reads.py` and `test_m22_persistence.py`) and no tracked changes;
  `git diff --check HEAD` was clean. These files were preserved and completed.
  Existing M2.1 source is committed and unchanged by this implementation.
- Frozen migration SHA-256: `b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c`
  (verified from the file).
- Changes are limited to this report, `backend/READ_PERSISTENCE.md`,
  `backend/src/nexus/persistence/business_reads.py`, and
  `backend/tests/test_m22_persistence.py`.

### Implementation and traceability

`PostgresBusinessReadAdapter` structurally implements all seven methods on the
finalized `BusinessReadPort`, covering the four tools' required repository
operations: pending orders; order, customer, and shipment-event reads; overdue
orders; customer resolution; and customer order history. It accepts an injected
SQLAlchemy engine. `create_read_engine()` validates an explicit
`postgresql+psycopg` URL for `nexus_tool`, `nexus_ai`, `127.0.0.1:5432`, uses
`NullPool`, hides SQLAlchemy parameter rendering, and never connects while
constructing the engine or adapter. Credentials must be supplied by the caller;
the module does not read files or search for credentials.

Every operation owns one short transaction and connection: repeatable-read,
read-only transaction setup, transaction-local 1500 ms statement timeout, and
one fixed business SELECT. The configured connection-establishment timeout is
one second. There is no retry or overall operation deadline. Order, customer,
and event methods are separate calls/snapshots under the finalized port;
cross-call snapshot consistency is not claimed. Overdue is a single statement,
so one `statement_timestamp()` governs its strict eligibility predicate and
returned `TimedPage.evaluated_at`, including an empty page. Its query selects
at most `limit + 1` orders before one lateral latest-event lookup per selected
order. This is bounded source structure and avoids application-level N+1
round trips; no query plan or performance claim was made.

All business SQL uses explicit columns from only `public.v_customers`,
`public.v_orders`, and `public.v_shipment_events`; none touches base tables or
`audit_events`. Customer ID/email/name matching is exact, email/name matching
is case-insensitive with deterministic UUID ordering, at most 11 candidate
rows are fetched and at most 10 returned. Every caller value is a bound
parameter. Pending, shipment, overdue, and customer-history retrieval use
deterministic ordering and `limit + 1` sentinels where the contract requires
pages. The overdue projection validates customer and event identities. Mapping
validates row shapes, UUIDs, timestamp awareness/UTC, vocabularies, and order
timestamp consistency. The complete query inventory and source-level limits
are in [backend/READ_PERSISTENCE.md](../backend/READ_PERSISTENCE.md).

Connection/pool timeout and psycopg connection timeout map to the fixed safe
`RepositoryTimeoutError`; other driver failures map to safe
`RepositoryExecutionError`. Ambiguous PostgreSQL query cancellation remains an
execution error. Python cancellation propagates, without swallowing it.
Programming and SQLAlchemy statement construction errors use an internal
programming-error class rather than being represented as ordinary database
failures. Exceptions suppress sensitive driver chaining. No runtime HTTP/MCP
error handling was added.

### Offline verification executed

All test commands used the existing `backend/.venv`, `env -i`, disabled pytest
plugin autoload, and explicitly disabled all six discovered database/runtime
opt-ins (`NEXUS_M13_ALLOW_DB_TESTS`, `NEXUS_M13_ALLOW_TEST_DOWNGRADE`,
`NEXUS_M14_ALLOW_DB_TESTS`, `NEXUS_M14_ALLOW_VERIFIER_READS`,
`NEXUS_M15_ALLOW_DB_READS`, `NEXUS_M15_ALLOW_CONSTRAINT_WRITES`, each `0`).
The new adapter tests inject fake engines/connections and compile fixed
statements with the PostgreSQL dialect; they cannot establish actual PostgreSQL
predicate or permission behavior.

- `cd backend && .venv/bin/ruff check .` — exit 0, passed.
- `cd backend && .venv/bin/ruff format --check .` — exit 0, 49 files already
  formatted. One newly added test was formatted before this final check.
- `cd backend && .venv/bin/mypy --no-incremental` — exit 0, 43 source files,
  no issues.
- Focused adapter plus M2.1/R1/R2/R3 contracts:
  `env -i PATH="$PATH" HOME="$HOME" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 .venv/bin/pytest -q -o addopts='' tests/test_m22_persistence.py tests/test_m21_contracts.py tests/test_m21_r1_timed_page.py tests/test_m21_r2_overdue_projection.py tests/test_m21_r3_contract_finalization.py`
  — exit 0, 111 passed.
- Full safe backend suite with the same isolated environment and flags:
  `env -i PATH="$PATH" HOME="$HOME" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 .venv/bin/pytest -q -o addopts=''`
  — exit 0, 221 passed, 151 skipped. One existing Starlette/httpx deprecation
  warning was emitted. Skipped tests are database/runtime gated and are not
  claimed as passed.
- `git diff --check HEAD` — exit 0 at initial discovery; rerun after final
  edits/review.

### Preservation and remaining gates

Migration hash was verified. Git history shows the current starting commit is
newer than the prompt's listed HEAD but descends from it. No existing contract,
migration, security SQL, dependency/lockfile, frontend, infrastructure,
OpenCode configuration, or credential file is being edited. Runtime credential
files were not read. No DB, Docker, network, or Git write/commit command was
used. Final diff/status checks remain to be recorded after review.

The reviewer requested that the M2.2B description reflect the real manifest.
Inspection of the synthetic manifest shows two case-insensitive matching
customer names and four distinct emails. The existing seed can cover the
two-name ambiguity case, but not email ambiguity or 10/11 candidate boundaries.

M2.2B is proposed only. Separate live read-only authorization is needed for
actual PostgreSQL execution, timestamp and boundary behavior, permissions,
timeout behavior, and transaction/resource behavior. The existing four
customers cannot prove 10/11 candidate boundaries. Any extra fixtures or
constraint/write-based testing need separately approved isolated data or a
disposable database; none was created. See the M2.2B proposal in
`backend/READ_PERSISTENCE.md`.

### Final independent review and preservation result

The independent read-only reviewer returned **PASS**. The reviewer found no
source-level material issue. Its one low-severity documentation finding was
that the seed's ambiguity coverage needed to be stated from the actual
manifest. The report and M2.2B proposal now record two case-insensitive matching
names, four distinct emails, name ambiguity supported, and email ambiguity not
supported. The reviewer rechecked that correction and confirmed the finding is
resolved; no source correction was needed.

Final observed preservation checks:

- `git rev-parse HEAD` — exit 0; unchanged at
  `45ce52dc3e3d07412c6d2ce69c476a7e9df5b677`.
- `git diff --check HEAD` — exit 0; no whitespace errors.
- `git status --short` — exactly one modified tracked file
  (`docs/M2_2A_VERIFICATION.md`) and three untracked #027 deliverables:
  `backend/READ_PERSISTENCE.md`,
  `backend/src/nexus/persistence/business_reads.py`, and
  `backend/tests/test_m22_persistence.py`.
- A scoped `git diff HEAD --` over the frozen migration, security policy,
  backend dependency metadata/lockfile, frontend, infra, OpenCode configuration,
  `AGENTS.md`, and ADRs produced no changes.
- Frozen migration SHA-256 rechecked as
  `b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c`.
- No live database, Docker, credential, or runtime integration command was run.

**M2.2A verdict: PASS for offline implementation verification only.** Actual
PostgreSQL execution, runtime permissions and timeout behavior, transaction
behavior under a server, and performance remain unverified and belong to a
separately authorized M2.2B. #028 supplies that authorization; the M2.2B live
checks are awaiting an available PostgreSQL service. This report does not
authorize M2.2C.

## Follow-up #028 — M2.2B live verification

M2.2B verification was authorized, and an opt-in read-only integration suite
was added at `backend/tests/test_m22_postgres.py`. The suite is disabled unless
`NEXUS_M22_ALLOW_DB_READS=1`. Before any authenticated query, the local TCP
listener check initially hit sandbox `EPERM`; a broader-permission retry then
returned `ECONNREFUSED` on `127.0.0.1:5432`. The sanitized authenticated
preflight could not acquire a connection. No SQL ran, and no fresh database,
credential-authentication, permission, dataset, or preservation observation
was made. No Docker or PostgreSQL lifecycle action was taken.

The new integration module skipped all 13 live cases with its opt-in set to
zero. The full offline backend suite passed **221 tests**, skipped **164** (13
new live-only cases included), and emitted one existing Starlette/httpx
deprecation warning. Ruff, formatting, strict mypy, and `git diff --check HEAD`
passed. Details and the full requirement matrix are in
[M2.2B verification](M2_2B_VERIFICATION.md).

**M2.2B verdict: BLOCKED** because PostgreSQL refused the local connection
before identity or integration checks. The possible PostgreSQL statement
timeout classification issue remains unverified; no production correction was
made. The independent reviewer passed the read-only test/evidence review and
confirmed the environment blocker and final permission assertions. M2.2C was
not started.
