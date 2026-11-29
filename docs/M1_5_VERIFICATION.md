# M1.5 — Synthetic data and integration preparation (#016)

Date: 2026-11-08 (Africa/Tunis)
Status after #017: source/offline review PASS; final preparation sign-off BLOCKED on live preservation. Overall M1.5 PARTIAL. No insertion or integration-test mutation authorized.

## Scope and discovered acceptance criteria

Root: `/Users/ihebsayah/Documents/my portfolio/nexus-ai`. Reviewed project instructions,
architecture/data model/business rules, requirements, roadmap M1.5, M1.4 evidence,
frozen revision/models, database runbooks and existing test opt-ins. The starting
source snapshot preserves 89 non-secret files and existing uncommitted work.
OpenCode configuration/Big Pickle, credentials, dependencies and both Proposed ADRs
are outside the change scope.

Roadmap exit gates: deterministic/idempotent seed, order/customer domain tests,
PostgreSQL constraint/index/view/role integration tests, recorded outputs, and two
actual seed executions with compared counts/checksums. Preparation can validate
source and offline data; it cannot claim these database execution gates complete.
Coverage remains FR-010 foundation, FR-012, FR-014, NFR-004/005/006/008/011.

Permitted schema is frozen 0001_initial_schema: customers(id,name,email,created_at),
orders(id,customer_id,status,created_at,expected_delivery_at),
shipment_events(id,order_id,event_type,occurred_at), and unchanged audit_events.
Business keys are UUIDs; audit uses its existing bigint identity. There are nine
checks, two RESTRICT FKs and eight secondary indexes. Statuses are pending,
confirmed,in_transit,delivered,cancelled; event types are created,picked_up,
in_transit,out_for_delivery,delivered,exception. Expected delivery must be at least
creation time, emails are case-insensitively unique, and required timestamps are
UTC-aware. Do not add an enum, column, table, role or grant.

## Read-only baseline

Selected Docker inspection exited 0: healthy PostgreSQL, sole 127.0.0.1:5432 host
binding. Existing-state SELECT-only inspection exited 0: PostgreSQL16.15 ARM64,
cluster 7705524319955709990, schema fingerprint
8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6,
revision0001, four empty application tables, expected views/roles/ACLs/defaults.
Only app/tool have SCRAM-backed LOGIN; owner remains NOLOGIN/passwordless. No
credentials were printed or changed. The official security checker exited 0,
all22 assertions PASS. M1.2 marker and exact M1.3 schema/revision/owners/ACLs/zero
rows are preserved. Audit sequence is last_value1,is_calledtrue, not reset.
Non-secret baseline snapshots are retained for final preservation comparison.

## Architectural decision before implementation

Use an additive administrative seed utility, never startup/API/tool execution.
Offline plan/validate must not load secrets or connect. Explicit check uses READ
ONLY transactions. Separately approved future apply uses the existing bootstrap
administrator path, pins exact database/host/cluster/revision/fingerprint and checks
the deployed security policy. Runtime roles receive no new privilege.

Within one future transaction, use bounded deterministic business-table write
locks, revalidate the exact target and classify all business rows: EMPTY allows
explicit INSERT in FK order; EXACT complete manifest is a no-op; partial/missing/
extra/foreign/modified data refuses. Never upsert, update, delete, truncate, reset,
auto-migrate or silently reuse conflicting records. Verify full rows/counts/canonical
checksum before commit. Lost acknowledgement requires read-only check, never blind
repair. Audit rows/sequence are preserved independently; legitimate audit rows must
not be treated as synthetic seed content.

Do not reuse or relax initial_contract: its empty-table requirement protects the
old initial-only deployment. A seed-specific guard reuses identity/fingerprint and
head/object/security checks without changing migration/security code.

Rejected alternatives: upserts can hide mixed data and overwrite changes; a new
seed role or tracking table broadens grants/schema unnecessarily. The small exact
manifest is deliberately strict and must be versioned/reviewed if data evolves.

## Sequential delegation

1. architect — read-only boundaries/acceptance/guard analysis, completed.
2. data-engineer — dataset matrix/counts/oracles before implementation, completed.
3. backend — source-only seed/inspection implementation, completed.
4. QA — offline tests and prepared gated integration checks, completed.
5. reviewer — independent source review under #017; final findings below.

Dataset design, prepared files, actual checks, execution proposal and final verdict
will be recorded below. No database mutation, seed insertion or sequence-advancing
M1.4/M1.3 test run is authorized in this stage.


## Dataset contract declared before implementation

[Dataset design](M1_5_DATASET.md) fixes **4 customers, 9 orders and 10 shipment events**
(23 business records, zero audit records). Fixed UUIDv5 namespace, keys and UTC anchor
2026-11-08T12:00:00Z define every ID/timestamp. Literal row matrices and independent
selection/order oracles cover all statuses/event types, strict due equality/one-second
before/after/subday cases, terminal exclusion, UUID ties, missing/multiple events,
case-insensitive ambiguous names, distinct emails and a no-orders customer. All names
are clearly fictional and email addresses use example.invalid. No external data.

Parent independently recomputed all 23 documented UUIDs (exit0) before backend
implementation. Canonical full-row JSON and its checksum will be frozen from this
contract offline; no observed database seed checksum is claimed. Limits1/2 test
truncation without a volume fixture; this is not a benchmark dataset. Fixed historical
expectations use the explicit anchor; future live-clock results will age.

## Prepared files and static evidence

New source: domain/seed_data.py (immutable literal records/validation/canonical data),
domain/order_rules.py (pure explicit-clock selectors/order/pagination rules), and
persistence/seed.py (offline plan/validate, READ ONLY check, future guarded apply).
New runbook: [backend/SEED_RUNBOOK.md](../backend/SEED_RUNBOOK.md). New tests:
test_m15_domain.py, test_m15_seed.py and test_m15_postgres.py. Existing migration,
security, runtime-credential, application and infrastructure implementation files
are unchanged.

Frozen business checksum:
`4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf`.
Parent independently parsed the Markdown row matrices and serialized them using
the declared column/table/UUID/time order; bytes match the implementation's full
manifest and checksum (exit0). This is offline reproducibility evidence, not an
observed seeded-database checksum. The actual database remains EMPTY.

Executed offline commands, all exit0:

```sh
backend/.venv/bin/python -m nexus.persistence.seed plan
backend/.venv/bin/python -m nexus.persistence.seed validate
```

They reported 4/9/10 proposed rows and the frozen checksum, explicit EMPTY/EXACT/
REFUSE semantics and separate-approval requirement. Backend also ran --help, Ruff
and strict mypy on its new modules successfully; it opened no database connection.

Executed new READ ONLY inspector, exit0:

```sh
backend/.venv/bin/python -m nexus.persistence.seed check --database nexus_ai --expected-cluster-id 7705524319955709990 --expected-schema-sha256 8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6 --env-file infra/.env
```

Actual output: `EMPTY; expected counts=4/9/10; expected SHA256=4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf`.
Expected counts/digest describe the proposed fixture; no seeded count/checksum is
claimed. Check uses REPEATABLE READ READ ONLY and does not take write locks.

Before final review, safe backend command exited0:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 make backend-lint backend-typecheck backend-test
```

Ruff check/format PASS (36 files), strict mypy PASS (31 files), pytest **110 passed,
151 skipped**, one existing Starlette/httpx deprecation warning. All database test
opt-ins were zero. New coverage includes 19 domain/manifest cases and 17 safety/mock
cases; no seed transaction was executed against PostgreSQL. Nine future integration
cases (three read-only after seeding and six clone-only constraint cases) were
skipped, together with 36 M1.3, 49 M1.4 runtime and 57 M1.4 read-only fixture cases.
A mock insertion test proves call ordering only; it is not a live integration PASS.

QA separately checked the security migration environment with strict mypy and
checked the ordinary migration environment with backend source included for import
resolution. Initial combined invocations collided on duplicate env modules or
missing source typing; separate commands resolved those tool-invocation issues.
No old migration environment or dependency was changed to make checks pass.

`make frontend-lint frontend-typecheck frontend-test frontend-build NEXT_BUILD_FLAGS=--webpack`
exited0: ESLint, route types/TypeScript, one Vitest test and Next.js16.4.5 Webpack
production build PASS. Frontend source was unchanged; no additional frontend run
is claimed or needed after backend-only edits.

Material safeguards added during preparation: n+1 bounded inspection prevents
large unexpected targets exhausting local memory; any extra row refuses. Custom
business triggers/rewrite rules are rejected before and under future write locks
because the historical schema fingerprint does not include them. Per-record email
validation also enforces a nonempty local part, matching the frozen CHECK. No
migration/security guard was relaxed. A genuinely empty/unmigrated database refuses;
only a migrated, secured target with empty business tables is eligible for first load.

## Separate future execution proposal — UNEXECUTED

All commands and manual SQL are in the [seed runbook](../backend/SEED_RUNBOOK.md).
No --execute/apply, clone creation, COMMENT or integration mutation below ran in
preparation. Approvals are distinct; neither is implied by M1.4 approval or this
preparation request.

### Approval A: 23 business rows and the two-run idempotence gate

Target is exact nexus_ai / 127.0.0.1:5432 / cluster7705524319955709990 /
revision0001_initial_schema / schema fingerprint8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6.
Use existing bootstrap postgres administration, not runtime app/tool privileges.
No role, grant, credential or schema change is needed. Recheck sources, identity,
security, empty tables, audit count/sequence and protected database state first.

Exact proposed apply command (repeat only if the owner explicitly approves the
two-run gate and the first command/verification succeed):

```sh
backend/.venv/bin/python -m nexus.persistence.seed apply --execute --database nexus_ai --expected-cluster-id 7705524319955709990 --expected-schema-sha256 8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6 --env-file infra/.env
```

Expected persistent effect of first successful run: exactly 4 customers, 9 orders,
10 events, no audit row or sequence effect. The second should be EXACT/no-op, with
identical counts/full rows/checksum. Both use one transaction and bounded locks;
stop on conflict, partial/foreign/drift state, guard failure or checksum mismatch.
No upsert/deletion/repair mode. A failure before commit rolls back business data;
a lost commit acknowledgement is uncertain: inspect READ ONLY, never blindly retry.
Retain any committed seed; deletion/reset is not an approved recovery action.

Run seed check after each authorized apply, record actual counts/digest and compare.
The runbook's future three-case seeded suite uses READ ONLY transactions and bound
queries at the fixed reference instant, with no runtime audit insert. It includes
full row/FK/type/timestamp validation, exact schema/index/security/view checks,
pending/overdue results, customer history and event ordering. Empty data is not a
seeded integration PASS. Live-clock production overdue output may differ as fixed
fixture dates age; do not change the manifest clock to force a live result.

### Distinct approval B: optional isolated clone and constraint mutations

This is broader than seed insertion and is NOT implicitly authorized by approval A.
Before any future creation, confirm nexus_m15_checks is absent and source clients
are quiescent. No forced disconnect. Proposed manual administrator SQL, outside a
transaction, creating only a clone of existing schema/data:

```sql
CREATE DATABASE nexus_m15_checks TEMPLATE nexus_ai;
COMMENT ON DATABASE nexus_m15_checks IS 'nexus-ai:m1.5-constraints-disposable';
```

Run COMMENT only after CREATE succeeds; an existing name or failed copy stops.
The test fixture never creates/clones/migrates/drops a database. Clone-level database
PUBLIC defaults may differ from nexus_ai; this target is administrator-only for
these tests, not proof of runtime confinement there. No new roles/grants/HBA or
protected-database changes are proposed. Owner approval must explicitly include
this persistent disposable database/comment as well as its rollback-scoped DML.

Six gated cases target only marked nexus_m15_checks on the approved PG16 cluster,
with postgres superuser/owner, exact source/head/fingerprint/data, and no custom
business triggers/rules. They test orphan FK, invalid status/event type, due before
creation, duplicate case-insensitive email and RESTRICT deletion through expected
IntegrityError SQLSTATEs. Each business UPDATE/DELETE runs in a savepoint under an
outer rollback. No identity/default/audit/sequence operation is intended. Stop on
unexpected success/error; never change constraints/grants or reset a sequence to
make tests pass. Leave the clone in place; no automated cleanup/drop is provided.

After any approved execution, recheck counts/checksum, official22security assertions,
roles/memberships/views/owners/ACLs, frozen source/head/fingerprint, M1.2/M1.3 markers/
objects, audit row count/last_value/is_called, Git secret exclusion and unchanged
credentials. Existing M1.4 authenticated tests remain excluded to avoid consuming
another audit identity. Any further mutating regression requires its own approval.

## #016 interim checkpoint (superseded by #017 and #017A)

Source/data design, offline validation, safety/domain tests, frontend regressions,
new READ ONLY EMPTY classification and existing security checks PASS. Actual
seed-twice idempotence and all nine new PostgreSQL integration cases are BLOCKED /
unexecuted pending separate approvals and target data. Overall M1.5 is PARTIAL;
At this #016 checkpoint, the final independent source/preservation review was pending. See the later #017 and #017A sections for their distinct findings and live-inspection limits.

## #017 final independent review — 2026-11-14 (Africa/Tunis)

This section records prompt #017. Prompt #017A has a separate, fresh review and
results below.

## Final independent review #017A — 2026-11-14 (Africa/Tunis)

**Source/offline preparation review PASS. Final preparation sign-off BLOCKED on
live preservation. M1.5 OVERALL PARTIAL.** The dataset anchor remains November 8;
it is fixed fixture data, not the current date. Earlier sections record historical
#016 observations and do not establish fresh #017 live verification.

### Independent reviewer

The independently delegated reviewer inspected all nine prepared files (this
report, dataset document, seed runbook, three implementation modules and three test
modules). No material code defect was found; no implementation correction was
needed. Frozen schema compatibility, all23 UUIDv5 values, full manifest timestamps,
selectors, EMPTY/EXACT/REFUSE and complete-row comparison passed source review.
The reviewer confirmed exact target/cluster/fingerprint/head checks, enforcement
of all22 security assertions, trigger/rule refusal, bounded reads, lock ordering
and revalidation, INSERT-only future mutation, redacted failure output and no
runtime privilege escalation. No dependency, protected configuration or ADR change
was found. The frozen initial migration hash matched
`b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c`.

Independent safe M1.5 pytest execution exited0: **36passed,9skipped**, with all DB
opt-ins disabled. Independent canonical serialization and23 UUID computations
exited0 and matched the expected manifest SHA256. Independent diff whitespace
check exited0. Skipped PostgreSQL cases were not counted as passing.

Documentation findings corrected: completed backend/QA delegation status, stale
README/roadmap claims that M1.5 was unstarted, final status, and separation of
historical evidence from current observations. The reviewer cannot sign off current
database preservation while Docker/PostgreSQL inspection is unavailable.

### Fresh #017 commands and results

All commands were run from the confirmed repository root. No installation occurred.

```bash
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 make backend-lint backend-typecheck backend-test
make frontend-lint frontend-typecheck frontend-test frontend-build NEXT_BUILD_FLAGS=--webpack
backend/.venv/bin/python -m nexus.persistence.seed plan
backend/.venv/bin/python -m nexus.persistence.seed validate
git diff --check
```

Each command exited0. Backend: Ruff check/format36files, strict mypy31source files,
**110passed,151skipped**, one existing Starlette/httpx deprecation warning. Skips:
36M1.3,49authenticated M1.4,57M1.4 verifier fixtures,9M1.5 PostgreSQL cases. Frontend:
ESLint, route type generation/TypeScript, Vitest1test and Next16.4.5 Webpack production
build passed. Both offline manifest commands matched4/9/10 and SHA256
`4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf`.
No authenticated M1.4 test ran and no mutation opt-in was enabled.

Authorized read-only live checks were attempted with broader local access:

```bash
docker inspect --format '{{.State.Health.Status}} {{json .NetworkSettings.Ports}}' nexus-ai-postgres-1
backend/.venv/bin/python -m nexus.persistence.seed check --database nexus_ai --expected-cluster-id 7705524319955709990 --expected-schema-sha256 8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6 --env-file infra/.env
backend/.venv/bin/python -m nexus.persistence.security_admin check --database nexus_ai --expected-cluster-id 7705524319955709990 --env-file infra/.env
```

All three exited1. Docker reported its Unix socket absent; seed check returned
`FAILED: details suppressed; inspect read-only before any retry.` Security checker
returned its corresponding sensitive-details-suppressed failure. These failures
do not prove a database state change. No Docker lifecycle action was attempted.

| Required preservation observation | #017 result |
| --- | --- |
| PostgreSQL16.15, cluster7705524319955709990, exact schema fingerprint | BLOCKED: unavailable live inspection |
| Four empty application tables / current business classification | BLOCKED: historical #016 EMPTY; current state unconfirmed |
| All22 security assertions | BLOCKED: checker exited1; historical PASS is not a fresh PASS |
| M1.2 marker and M1.3 schema/data preservation | BLOCKED: no current database connection |
| Audit rows and sequence(1,true) | BLOCKED: historical baseline only; no sequence operation attempted |
| Runtime credential files | PASS for #017: byte-identical before/after, private0600, non-symlink, ignored/untracked |
| Both ADRs Proposed | PASS: inspected current source |

### Source preservation and exact #017 modifications

Only these files changed during #017:

- README.md — current M1.5 preparation/execution boundary and evidence links.
- docs/ROADMAP.md — current partial/blocker status; acceptance gates preserved.
- docs/M1_5_VERIFICATION.md — final review, observed checks and limitations.

A fresh non-secret source snapshot and private in-process credential digest comparison
were made before those edits. Comparison exited0: all other pre-existing source
bytes unchanged during #017, including the nine #016 prepared files, frozen
migration, security code/SQL, dependency manifests/locks, OpenCode configuration,
prior milestone reports and credentials. Credential values/digests were not printed.
Git check-ignore and absence from tracked files passed for both private files.
Git HEAD remains0e3536f, index is empty, and git diff --check exited0. Existing
uncommitted work from earlier prompts was retained; no commit or push occurred.

The historical #016 temporary89-file snapshot and catalog snapshots are no longer
available in /tmp. Their exact historical comparison cannot be independently
repeated. The fresh #017 comparison must not be presented as proof of byte-for-byte
preservation since the start of #016. Prior recorded observations remain historical.

Reviewed source SHA256 values (not credential hashes):

```text
8473a79016577b9a1dbdd1c4694050ac906cca64e7dd2f4d49d4d2917bd79500 backend/src/nexus/domain/seed_data.py
ab206c74ea2b6ed4f24f97f0f0517e469cb7a0a2fabfd9ba7146a5ba82431253 backend/src/nexus/domain/order_rules.py
22c8ae6b92983d0d1bcea8f14798d5f02cfd7a45e80fdbac2b470705fd28bca4 backend/src/nexus/persistence/seed.py
ebbfab0299d7c44c06cad266b4c77e06e1cd6fecd6ed0a1d74f0b0d45f155ca9 backend/tests/test_m15_domain.py
4d6ab18e0ffd7bb01328cd4055c7a95be1da22be80b2319a03745adb01d2bd59 backend/tests/test_m15_seed.py
b5b8b4d42291284aef5c171375a81321433e7f7fbf971b0f33380455165c320c backend/tests/test_m15_postgres.py
```

### Separate approval scopes and remaining gates

**Scope A — NOT APPROVED / NOT EXECUTED:** after fresh read-only preservation passes,
authorize the exact guarded apply command above in the execution proposal twice
against nexus_ai: first insert4customers/9orders/10shipment events; second exact-row
no-op. No audit insertion/sequence effect. Validate actual counts/full checksum,
read-only seeded integration cases and all preservation evidence. Existing approved
bootstrap administrator is required; no new role or grant. Approval is limited to
this dataset and guarded execution, with no deletion/repair or blind retry.

**Scope B — NOT APPROVED / NOT EXECUTED:** separately authorize the proposed
nexus_m15_checks clone/comment and six rollback-scoped constraint cases documented
above and in the runbook. This includes persistent clone creation; it is not
implicit in Scope A. No automatic provisioning or cleanup. Do not use nexus_ai,
nexus_m12_verify or nexus_m13_test for constraint writes.

Remaining acceptance gates: fresh live preservation/sign-off; two actual seed runs
with equal counts/checksums and no-op evidence; three seeded read-only PostgreSQL
cases; six separately approved clone constraint cases; post-execution preservation.
No unexecuted gate is PASS. No seed, clone, database DDL/DCL/DML, role/grant change,
credential change, sequence reset, infrastructure lifecycle or M1.6 work occurred.
Stop here; request separate owner approval before either execution scope.

Final documentation re-review for #017: independent reviewer sign-off PASS. The reviewer
confirmed the corrected README/roadmap and the #017 section accurately report
source/offline PASS, live preservation BLOCKED, overall PARTIAL, historical snapshot
limitations and separate unexecuted approval scopes. No material inconsistency
remained. No source changes or additional database commands occurred in re-review.

### Independent reviewer verdict and correction

Independent source review: **PASS**, with no material code findings. The reviewer
verified the synthetic dataset/checksum, frozen-schema compatibility, guarded
EMPTY/EXACT/REFUSE behavior, complete-row exact comparison, target/security checks,
transaction boundary/locks, domain selectors/pagination, PostgreSQL fixture isolation
and least-privilege preservation by source inspection. The documented manifest is
4 customers, 9 orders, 10 events, zero audit records with expected SHA256
`4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf`.

The reviewer found the earlier heading saying review was pending. It was corrected
to identify that paragraph as the superseded #016 interim checkpoint and describe
the pending review as historical. The exact requested #017A heading was then added.
The reviewer confirmed both documentation corrections. No code correction was needed.

### Commands and exit codes

Executed during #017A from the repository root:

| Command/check | Exit | Observed result |
| --- | ---: | --- |
| `docker inspect --format '{{.State.Health.Status}} {{json .NetworkSettings.Ports}}' nexus-ai-postgres-1` | 1 | Docker socket `/Users/ihebsayah/.docker/run/docker.sock` absent; no lifecycle action attempted. |
| `backend/.venv/bin/python -m nexus.persistence.seed check --database nexus_ai --expected-cluster-id 7705524319955709990 --expected-schema-sha256 8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6 --env-file infra/.env` | 1 | Redacted `FAILED: details suppressed; inspect read-only before any retry.` No live identity or classification output. |
| `backend/.venv/bin/python -m nexus.persistence.security_admin check --database nexus_ai --expected-cluster-id 7705524319955709990 --env-file infra/.env` | 1 | Redacted sensitive-details failure; no fresh assertion results. |
| `NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 make backend-lint backend-typecheck backend-test` | 0 | Ruff check/format36 files PASS; strict mypy31 source files PASS; pytest110 passed,151 skipped,1 existing Starlette/httpx deprecation warning. All mutation/read opt-ins disabled. |
| `make frontend-lint frontend-typecheck frontend-test frontend-build NEXT_BUILD_FLAGS=--webpack` | 0 | ESLint, Next route type generation, TypeScript, Vitest1 test and Next16.4.5 Webpack production build PASS. |
| `backend/.venv/bin/python -m nexus.persistence.seed plan` and `... validate` | 0 each | Offline-only; 4/9/10 manifest and expected SHA256 matched; no credentials/database access. |
| `git diff --check` | 0 | No whitespace errors after documentation edits. |

The151 skipped pytest cases include36 M1.3 database cases,49 M1.4 authenticated
runtime cases,57 M1.4 verifier database fixtures and9 M1.5 PostgreSQL cases. Skips
are not passes. No authenticated mutation test or M1.4 permission test was run.

### Live database preservation — BLOCKED

No #017A database fact below could be reconfirmed because the Docker daemon socket
was absent and both read-only database commands exited1. The following remain
**unverified now**, despite historical #016/#017 observations:

- PostgreSQL16.15, ARM64, cluster ID7705524319955709990, localhost-only binding and
  schema fingerprint `8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6`.
- Current EMPTY classification for customers/orders/shipment_events/audit_events.
- All22 deployed security assertions; current roles, grants, views and ownership.
- M1.2 persistence marker and M1.3 disposable schema/revision/rows/ACL preservation.
- Current audit row count and sequence state.

The failures provide no evidence of mutation; no DDL, DCL, DML, seed, clone, sequence
operation, credential change or lifecycle action was issued. Since live access failed,
this report does not substitute older results or claim those checks passed.

### Git and source preservation

The #017A Git diff review found existing earlier milestone changes and additions;
those were retained. HEAD remains `0e3536f`; no commit or push occurred. A fresh
#017A source comparison was not established before this prompt's review, so no
byte-for-byte baseline claim is made here. The #017 reviewer’s earlier same-session
source snapshot found only README.md, docs/ROADMAP.md and docs/M1_5_VERIFICATION.md
changed during that prior review; that earlier snapshot does not prove the present
#017A baseline. Current `git diff --check` passed. Both ADR files currently state
Proposed. No dependency installation or OpenCode config edit occurred.

### Remaining approval gates

**Scope A — separate owner approval required:** after the read-only live preflight
passes, run the exact guarded seed apply in the runbook twice on the pinned `nexus_ai`
target, verifying first insertion of exactly4/9/10 rows and the second EXACT no-op,
with actual counts/full checksum and preservation checks. Existing bootstrap
administrator only; no role/grant/credential change. No audit row or sequence effect.

**Scope B — distinct separate owner approval required:** create and mark the
`nexus_m15_checks` clone, then run six rollback-scoped constraint tests there. The
clone creation is a persistent DDL mutation and is not included in Scope A approval.
Never use nexus_ai, nexus_m12_verify or nexus_m13_test for constraint writes.

Current result: **source review and safe regressions PASS; live preservation BLOCKED;
M1.5 PREPARATION BLOCKED under #017A; M1.5 OVERALL PARTIAL**. Stop and request the
separate approvals before either execution scope.

Final #017A document review: independent reviewer confirmed the exact requested
heading and the completed #017A results section. The earlier interim heading is
clearly historical, and #017 and #017A command results are recorded in separate
sections. No additional source issue was raised.

After the #017A results were recorded, a fresh comparison across 98 nonignored,
tracked/untracked repository files exited0: only docs/M1_5_VERIFICATION.md changed
since that #017A snapshot. This is limited to the final review interval and does
not establish the earlier #016/#017 starting baseline. `git diff --check` exited0.

## Live preservation recovery #018

**M1.5 PREPARATION PASS. M1.5 OVERALL PARTIAL.** Live preservation has now been
reconfirmed with fresh read-only observations. No seed apply/insertion, clone,
DDL, DCL, DML, authenticated runtime test, role/grant/credential change, sequence
operation, Docker lifecycle action, installation or migration command occurred.

### Docker connectivity and PostgreSQL service

Executed from the repository root. The initial sandbox attempts to `docker info`
and `docker ps` exited1 with permission denied for the Docker Desktop socket. After
using the user-authorized minimum broader access for read-only Docker calls, each
retry exited0. No daemon lifecycle command ran.

| Command | Exit | Observed result |
| --- | ---: | --- |
| `docker context show` | 0 | `desktop-linux` |
| `docker context ls` | 0 | `desktop-linux` selected; Docker Desktop endpoint `unix:///Users/ihebsayah/.docker/run/docker.sock` |
| `docker info` (sandbox attempt / authorized retry) | 1 / 0 | Sandbox socket permission denied; retry connected. Docker Desktop Engine29.1.2, Linux `aarch64`, server running. |
| `docker ps` (sandbox attempt / authorized retry) | 1 / 0 | Sandbox socket permission denied; retry listed the running PostgreSQL container as healthy. |
| `docker inspect --format '{{.State.Health.Status}} {{json .NetworkSettings.Ports}}' nexus-ai-postgres-1` | 0 | `healthy`; only `127.0.0.1:5432->5432/tcp`. |
| `docker inspect --format 'image={{.Config.Image}} health={{.State.Health.Status}} ports={{json .NetworkSettings.Ports}} mounts={{json .Mounts}}' nexus-ai-postgres-1` | 0 | Pinned image digest; healthy; localhost-only binding; named volume `nexus-ai-postgres-data` attached at the PostgreSQL data path. |
| `docker inspect --format '{{.Image}}' nexus-ai-postgres-1` | 0 | Running image ID `sha256:5264710be20f409750ac6dc4e5706dcef929c87e241605463f0f9aefa932a8d9`. |
| `docker image inspect --format '{{.Os}}/{{.Architecture}} {{.Id}}' sha256:5264710be20f409750ac6dc4e5706dcef929c87e241605463f0f9aefa932a8d9` | 0 | `linux/arm64`, exact expected image digest. |
| `docker image inspect --format '{{.Os}}/{{.Architecture}}' postgres:16.15-bookworm` | 1 | Local tag absent. The running container's immutable digest was inspected successfully instead; no pull occurred. |

`docker ps` showed one running container, `nexus-ai-postgres-1`, using
`postgres:16.15-bookworm`, healthy and up. No container, network or volume was
started, stopped, restarted, recreated, removed or pruned.

### Fresh database and security observations

The documented seed check exited0:

```bash
backend/.venv/bin/python -m nexus.persistence.seed check --database nexus_ai --expected-cluster-id 7705524319955709990 --expected-schema-sha256 8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6 --env-file infra/.env
```

It reported `EMPTY; expected counts=4/9/10; expected SHA256=4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf`. The counts and digest after “expected” describe the proposed manifest; the actual database contains zero business rows. The command's own output confirms audit records/identity sequence were not inspected by that utility; separate read-only SQL below recorded them.

The official security checker exited0. All22 assertions passed:
`database_owner_unchanged`, `designated_object_ownership`,
`exact_effective_column_privileges`, `exact_effective_table_privileges`,
`global_creator_function_default_revoked`, `no_memberships_in_either_direction`,
`no_public_functions`, `no_row_isolation_claim`, `no_sequence_privileges`,
`owner_cannot_login`, `owner_rights_exact_views`, `public_database_revoked`,
`public_relation_and_column_revoked`, `public_relation_count`,
`public_schema_revoked`, `runtime_database_scope`, `runtime_login_search_paths`,
`runtime_schema_scope`, `schema_owner`, `server_major_16`, `target_database`, and
`three_safe_roles`.

Read-only SQL helper in `/tmp/nexus_m15_live_preservation.py` exited0. It used
repeatable-read read-only transactions and observed:

- `nexus_ai`, session user postgres, PostgreSQL `16.15 (Debian 16.15-1.pgdg12+2)`, cluster ID `7705524319955709990`, database owner postgres.
- Revision `0001_initial_schema`; exact fingerprint `8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6`.
- Actual counts: customers0, orders0, shipment_events0, audit_events0. Seed classification EMPTY; no unexpected application data.
- Audit identity sequence `(last_value=1, is_called=true)`, unchanged by this verification.
- All three views are owned by nexus_owner.
- `nexus_m12_verify`: owner postgres, marker `nexus-m1.2-persistence-probe`, zero public relations.
- `nexus_m13_test`: owner postgres, marker `nexus-ai:m1.3-disposable`, revision `0001_initial_schema`, 19 public relations, all owned by postgres with NULL relation ACLs, public schema owner `pg_database_owner`, database ACL NULL, public-schema ACL `{pg_database_owner=UC/pg_database_owner,=U/pg_database_owner}`, zero default ACLs, and zero rows in all four application tables.

The helper's exact M1.3 assertions passed. A separate `/tmp/nexus_m15_acl_readonly.py`
read-only query exited0 and observed the database/schema ACL values above.
A read-only role-attribute query's first invocation exited1 because a literal `%`
was interpreted by psycopg as a parameter marker; it returned no role data and
performed no write. The corrected `/tmp/nexus_m15_roles_readonly.py` exited0 and
confirmed `nexus_app` and `nexus_tool` LOGIN with SCRAM verifier presence, and
`nexus_owner` NOLOGIN with no password; all three lack superuser, create-db,
create-role, inheritance, replication and bypass-RLS attributes. The query selected
only a boolean for verifier presence; no credential verifier was selected or shown.

The documented seed check, official security checker and all preservation SQL
completed without a guard failure. All database access was read-only.

### Credential and source preservation

Both existing `infra/.env` and `infra/.env.runtime` were verified as regular,
non-symlink mode0600 files, Git-ignored and untracked. A private in-process digest
snapshot was compared at the end of verification: both file contents, modes, owner
IDs and sizes were unchanged during the verification work. All invoked database and
Docker commands were read-only. No credential values or digests were printed.
`git check-ignore` and untracked checks passed.

A #018 source snapshot covered98 nonignored tracked/untracked repository files.
The final comparison exited0: README.md, docs/ROADMAP.md and this verification report
are the only changed files during #018. README and roadmap received a current-status
update after live recovery. No application source, dependency lock, security policy,
protected OpenCode config, ADR or credential file changed. Existing earlier
uncommitted work was retained.
No commit or push occurred. Both ADRs remain Proposed.

### Independent reviewer confirmation

Independent reviewer verdict: **PASS**. The reviewer separately confirmed Docker
health and localhost-only binding, the pinned image digest, seed check EMPTY result,
all22 official assertions, PostgreSQL16.15/cluster/revision/fingerprint, zero rows in
all four target tables, audit sequence `(1,true)`, M1.2 marker, M1.3 marker/head,
19 postgres-owned relations and ACL preservation, and private/excluded credentials.
All its database probes were read-only. It reported no unexpected state or material
finding and observed no database or Docker resource mutation.

### Current status and approval gates

The source/offline preparation gates and fresh read-only preservation recovery now
pass. The two-run seed/idempotence gate and nine seeded PostgreSQL integration cases
remain unexecuted. Therefore **M1.5 PREPARATION PASS; M1.5 OVERALL PARTIAL**.

**Scope A still needs separate owner approval before execution.** It covers only the
exact guarded seed command against nexus_ai, after another immediate read-only
preflight: first insertion of4 customers/9 orders/10 shipment events, then a verified
EXACT no-op run, with actual row/checksum validation and preservation checks. No
audit row or sequence effect is intended. Scope B's marked clone and six constraint
mutations remain a separate approval and are not included in Scope A.

Stop after this verification. Do not execute seed or integration mutations until
separate approval is received.

## Scope A execution after owner approval

The owner approved Scope A conditionally on successful fresh database preflight.
Every gate passed before mutation. Only then was the exact guarded seed command
executed twice against `nexus_ai`; no Scope B or clone operation was authorized.

### Fresh preflight

The following checks were refreshed immediately before seed execution:

- Docker context `desktop-linux`; `docker info` and `docker ps` succeeded with
  authorized read-only socket access. The existing PostgreSQL container was healthy.
  Port binding was solely `127.0.0.1:5432`; the expected named volume was attached.
- The running image digest was
  `sha256:5264710be20f409750ac6dc4e5706dcef929c87e241605463f0f9aefa932a8d9`,
  image platform `linux/arm64`.
- The documented `nexus.persistence.seed check` exited0 and reported EMPTY with
  the pinned cluster and schema fingerprint. PostgreSQL identity was16.15,
  cluster7705524319955709990, revision `0001_initial_schema`, fingerprint
  `8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6`.
- The official security checker exited0; all22 assertions passed before insertion.
- Fresh SELECT-only preservation checks confirmed the M1.2 marker; M1.3 marker,
  head, 19 postgres-owned relations with NULL relation ACLs, database/schema ACLs,
  zero default ACLs and empty application tables; and nexus_ai audit count0/sequence
  `(1,true)`.
- Existing roles and their expected LOGIN/NOLOGIN, safe attributes and SCRAM
  presence were verified using boolean-only password-verifier metadata; no verifier
  values were read or displayed.
- `infra/.env` and `infra/.env.runtime` remained private regular mode0600 files,
  ignored and untracked. Their contents and metadata matched the private snapshot.

### Seed execution and verification

Exact guarded command, run1, exited0:

```bash
backend/.venv/bin/python -m nexus.persistence.seed apply --execute --database nexus_ai --expected-cluster-id 7705524319955709990 --expected-schema-sha256 8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6 --env-file infra/.env
```

Observed output: `INSERTED; expected counts=4/9/10; expected SHA256=4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf`.

Before run2, the read-only seed check exited0 and reported EXACT; all22 security
assertions passed; preservation SQL exited0 and observed actual counts4/9/10/0,
audit sequence `(1,true)`, and intact M1.2/M1.3 markers/state. Thus the first
transaction committed and its verification passed before the second command.

The identical guarded apply command, run2, exited0 and reported EXACT with the same
expected manifest digest. It performed the approved exact-data no-op path. A separate
read-only full-row calculation exited0 and reported classification EXACT, actual
counts4/9/10 and actual canonical SHA256
`4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf`.

Approved seeded read-only integration command exited0:

```bash
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=1 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 NEXUS_M15_BOOTSTRAP_FILE="$PWD/infra/.env" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 backend/.venv/bin/python -m pytest backend/tests/test_m15_postgres.py -k seeded -q -x
```

Result: **3 passed, 6 deselected**. These were the three read-only seeded cases;
constraint-write opt-in remained0. No M1.4 authenticated mutation tests ran.

### Final post-seed preservation and review

After run2 and integration checks, the read-only seed check exited0 and reported
EXACT. The official security checker exited0 with all22 assertions PASS. Fresh SQL
observed `nexus_ai` revision/fingerprint unchanged, counts customers4/orders9/
shipment_events10/audit_events0, and audit sequence `(1,true)`. The three approved
views remain owned by nexus_owner. The M1.2 marker/database and M1.3 marker, revision,
19 postgres-owned relations, relation/database/schema ACL state, zero default ACLs
and zero application rows remain intact.

The independent reviewer repeated read-only checks after Scope A and returned
**PASS**: seed state/counts/checksum, official security assertions, M1.2/M1.3
preservation, and credential privacy/exclusion all matched. No material finding or
unexpected mutation was reported. (Reviewer commands used only read-only checks;
no test with database writes, Docker lifecycle action, or credential output.)

A final source/credential comparison confirmed that Scope A changed only the three
status documents `README.md`, `docs/ROADMAP.md` and this report. Application source,
security/migration code, dependency locks, OpenCode configuration and ADRs remained
unchanged; both ADRs remain Proposed. Credential files were unchanged from preflight,
private0600 and ignored. Git HEAD remains `0e3536f`; no commit or push occurred.

**Scope A PASS. M1.5 PREPARATION PASS; M1.5 OVERALL PARTIAL.** The deterministic
seed is present and the guarded second run is a verified no-op. The three read-only
seeded integrations passed. Six isolated constraint cases remain unexecuted because
they require the distinct Scope B approval to create and mutate the marked clone.
No clone, constraint write, drop/reset, sequence operation, grant/credential change,
Docker lifecycle action, dependency installation or M1.6 work occurred. Request
separate Scope B approval before that work.

The independent reviewer had two auxiliary read-only probe attempts fail in its
own temporary verification scripts (a missing optional metadata key and an SQL
syntax typo). It corrected each probe and obtained exit0 results; neither attempt
changed database state or exposed credentials. The reviewer also confirmed the
preserved M1.3 database has a NULL explicit database ACL, so PostgreSQL defaults
still provide PUBLIC CONNECT/TEMP there; this is the existing M1.3 state. The
separate nexus_ai checker confirms its stricter target-database policy remains intact.

## M1.5 Scope B execution — #019

**M1.5 PASS.** Scope B was executed only after the owner's explicit #019 approval:
create and mark only `nexus_m15_checks`, run the six documented rollback-scoped
PostgreSQL constraint tests there, preserve `nexus_ai` and all existing databases,
and stop on unexpected results. Approval did not include unrelated mutations.

### Fresh preflight and preservation snapshot

Before database mutation, the following checks passed:

- Docker context `desktop-linux`; engine reachable, Docker Desktop29.1.2,
  container architecture `aarch64`. The only running container was healthy
  `nexus-ai-postgres-1` using the pinned PostgreSQL image digest
  `sha256:5264710be20f409750ac6dc4e5706dcef929c87e241605463f0f9aefa932a8d9`;
  image platform `linux/arm64`; only host binding `127.0.0.1:5432`; expected named
  data volume attached. No lifecycle command ran.
- Seed check exited0 and reported EXACT for `nexus_ai`; actual counts4/9/10/0 and
  full canonical SHA256 `4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf`.
- PostgreSQL16.15, cluster7705524319955709990, target `nexus_ai`, head
  `0001_initial_schema`, and schema fingerprint
  `8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6` matched.
- Official security checker exited0 with all22 assertions PASS. Runtime roles,
  memberships, view owners/ACLs and effective target grants matched the approved
  policy; `nexus_owner` remained NOLOGIN/passwordless and app/tool remained restricted.
- Audit count0 and sequence `(1,true)`; M1.2 marker intact; M1.3 marker, revision,
  19 postgres-owned relations, NULL relation ACLs, database/schema ACLs, zero
  default ACLs and zero business/audit rows matched the captured state.
- The proposed clone database did not exist. A READ ONLY query from maintenance
  database `postgres` found **zero active `nexus_ai` sessions**; no client was
  terminated. Source schema/data/security and database markers, roles, memberships,
  view ownership/ACLs, credentials, Git HEAD, and all98 nonignored tracked/untracked
  file hashes were captured in a mode0600 `/tmp` preservation snapshot. Credential
  hashes were private and never printed.
- Both credential files remained regular non-symlink mode0600, ignored/untracked;
  their private snapshot matched. Both ADRs were Proposed.

### Clone creation and validation

The immediate guard rechecked the maintenance database identity, expected cluster,
clone absence, and zero source sessions. It connected to `postgres` with autocommit
enabled. The helper exited0; each separate statement succeeded:

```sql
CREATE DATABASE nexus_m15_checks TEMPLATE nexus_ai;
COMMENT ON DATABASE nexus_m15_checks IS 'nexus-ai:m1.5-constraints-disposable';
```

No `IF EXISTS`, transaction wrapper, disconnection, retry, overwrite, cleanup or
other database creation was used.

The clone's read-only validation exited0: database exactly `nexus_m15_checks`,
owner/session postgres, marker `nexus-ai:m1.5-constraints-disposable`, PostgreSQL16.15,
cluster7705524319955709990, revision `0001_initial_schema`, pinned schema fingerprint,
exact four-table/five-table-including-version and three-view inventory, counts
4/9/10/0, and actual canonical SHA256
`4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf`. No unexpected
business trigger or rewrite rule existed. Clone database-level PUBLIC defaults are
not treated as proof of nexus_ai security. The fixture source was inspected and
confirms its fixed clone URL plus exact database/session/cluster/superuser/owner/marker
identity guard before yielding a writable connection; it does not create, migrate
or drop databases.

A first temporary validation wrapper exited1 after the database assertions passed,
because a supplementary source-string check expected a tuple on one line. The fixture
formats it over several lines. No database state was changed and no test ran on that
attempt. The corrected AST-based fixture check and complete read-only clone validation
exited0. No test implementation was changed.

### Six rollback-scoped constraint tests

Exact documented fail-fast command exited0:

```bash
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=1 NEXUS_M15_BOOTSTRAP_FILE="$PWD/infra/.env" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 backend/.venv/bin/python -m pytest backend/tests/test_m15_postgres.py -k clone_constraints -q -x
```

Observed result: `...... [100%]`, **6 passed, 3 deselected in 0.63s**. The six cases
were exactly:

| Constraint case | Expected SQLSTATE | Test result / observed assertion |
| --- | --- | --- |
| Orphan order customer FK | `23503` | PASS; actual psycopg SQLSTATE matched. |
| Invalid order status | `23514` | PASS; actual psycopg SQLSTATE matched. |
| Invalid shipment event type | `23514` | PASS; actual psycopg SQLSTATE matched. |
| Expected delivery before order creation | `23514` | PASS; actual psycopg SQLSTATE matched. |
| Case-insensitive duplicate customer email | `23505` | PASS; actual psycopg SQLSTATE matched. |
| RESTRICT deletion of customer with orders | `23503` | PASS; actual psycopg SQLSTATE matched. |

Each test ran its single business UPDATE/DELETE in a savepoint, asserted the exact
SQLSTATE, and read the rows back as EXACT after savepoint rollback. The fixture rolled
back its outer transaction for each case. The tests contain no audit insert, sequence
call/reset, database creation, migration, grant or role operation. M1.3 and M1.4
mutation opt-ins were0; the M1.5 read-only opt-in was0. Fail-fast `-x` was used.

### Post-test preservation

The post-test read-only comparison exited0 for `nexus_m15_checks`: exact marker,
revision and fingerprint; counts remain4/9/10/0; full data remains EXACT with the
same canonical checksum; sequence remains `(1,true)`; public relation inventory is
22; no unexpected business triggers/rules. No committed test rows or sequence effects
were observed. The clone remains in place as authorized.

The final source database checks exited0:

- Seed check reports EXACT; actual counts4/9/10/0 and the canonical checksum match.
- Official security checker: all22 assertions PASS.
- `nexus_ai` revision and fingerprint remain unchanged; audit sequence remains
  `(1,true)`; runtime role attributes, memberships, views and ownership match the
  pre-clone snapshot.
- `nexus_m12_verify` and `nexus_m13_test` match the complete captured preservation
  state, including markers, revision/relations/owners/ACLs/defaults and zero rows.
- Database inventory differs only by the new `nexus_m15_checks` name/marker; no
  existing database was changed.
- A final comparison found exactly three documentation files changed from the
  pre-clone 98-file snapshot: README.md, docs/ROADMAP.md and this report. The other
  95 nonignored files are unchanged; credential contents/metadata also matched. No
  dependency, migration, security, application, OpenCode or ADR source changed. Git
  HEAD remains `0e3536f`; no commit or push occurred; both ADRs remain Proposed.
  `git diff --check` exited0.

The independent reviewer returned **PASS, no material findings**. It reviewed the
owner scope, source fixture and SQLSTATE/rollback logic and independently ran fresh
read-only seed, security, clone, protected-database and credential checks. It did not
rerun the six write tests. The six-test and clone-creation stdout was observed in the
orchestrator execution transcript and recorded above; the reviewer noted it could not
locate a separately persisted raw transcript file. Its independent state confirmation
found the clone and primary database in the expected final state.

Exact persistent side effect: one database, `nexus_m15_checks`, created from
`nexus_ai` and marked with the approved comment. The seed records already present in
the source were copied into the clone. The six failed constraint statements committed
no changes. No other database, role, grant, credential, sequence, schema, container,
network, volume, dependency or source-code state changed.

**Final M1.5 verdict: PASS.** Preparation, Scope A, fresh preflight, clone creation
and marker, all six constraint tests, rollback checks, primary/protected database
preservation, all22 security assertions and independent review passed. The clone is
retained; no cleanup/drop was performed. Stop here; do not begin M1.6.
