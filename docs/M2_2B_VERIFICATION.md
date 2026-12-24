# M2.2B — Live Read-only PostgreSQL Verification

**Verdict: BLOCKED.** The local PostgreSQL endpoint refused TCP connections at
`127.0.0.1:5432`. No authenticated database session or repository integration
query ran. This report separates the blocked live checks from offline checks;
it makes no fresh claims about database contents, cluster ID, schema
fingerprint, revision, roles, permissions, markers, audit rows, or sequences.

## Baseline and repository history

- Root: `/Users/ihebsayah/Documents/my portfolio/nexus-ai`.
- Starting HEAD: `45ce52dc3e3d07412c6d2ce69c476a7e9df5b677`.
- `git merge-base --is-ancestor 9f9ea8ce740a8a4af886e5ef2d05a08e040c38a3 45ce52dc3e3d07412c6d2ce69c476a7e9df5b677`: exit 0.
- Intervening commits:
  - `1917af3` — “Add verification documentation for M2.1 and M2.2A; introduce ADRs for tool execution and readiness.” Adds the approved M2.1 contract baseline, tests and ADR-0003/0004; no migration or security policy changes.
  - `45ce52d` — “feat: Finalize M2.1 contracts with bounded customer resolution, typed repository failures, and audit row count semantics.” Completes R3 contracts, tests and docs; no migration or security policy changes.
- `git diff --check HEAD`: exit 0.
- Frozen migration SHA-256: `b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c`.
- The initial worktree had the four known M2.2A files: modified `docs/M2_2A_VERIFICATION.md` and untracked `backend/READ_PERSISTENCE.md`, `backend/src/nexus/persistence/business_reads.py`, and `backend/tests/test_m22_persistence.py`. These were preserved. #028 adds only this report and `backend/tests/test_m22_postgres.py`.

## Connection and identity outcome

The existing `infra/.env.runtime` was checked without displaying or recording
its contents. Observed mode was `0600`; `git check-ignore` succeeded and
`git ls-files --error-unmatch` showed it is untracked. The preflight selected
only the `nexus_tool` target settings and suppressed SQLAlchemy parameters.

First, a password-free loopback TCP probe in the sandbox returned `EPERM`.
The already authorized read-only identity preflight was retried with broader
local permissions. It still failed at connection acquisition with sanitized
SQLAlchemy/psycopg `OperationalError` and no SQLSTATE. A separate elevated,
password-free TCP probe returned `ECONNREFUSED` (errno 61). This is evidence
that no PostgreSQL listener accepted a connection; it is not an authentication
failure. No credential was sent to a server and no SQL statement ran.

As a result, current database/user, server version/address, approved-view
availability, schema fingerprint, cluster identifier, migration revision,
business row counts, seed comparison, runtime permissions, and all preservation
state are **not freshly established**. Historical values in M2.2A and M1.5
remain historical only. The integration suite must not be enabled until the
owner has made the existing PostgreSQL service available; this report does not
authorize starting or changing Docker/PostgreSQL.

## Gated integration tests prepared

Added `backend/tests/test_m22_postgres.py`. The entire module is skipped unless
`NEXUS_M22_ALLOW_DB_READS=1`. It uses the existing ignored mode-0600 runtime
file, selects only `nexus_tool`, validates the fixed local `nexus_ai` target,
and constructs the actual `PostgresBusinessReadAdapter` with the existing
factory. It has no setup/teardown writes, fixtures, database creation, migration
execution, seed application, or write probes. A live run was not attempted
because the listener refused connections.

The source includes checks for all seven port methods, seed-backed order and
event comparisons, exact and case-insensitive customer selectors, the existing
two-name ambiguity, email-ambiguity exclusion by the frozen lower-email unique
index, pagination, overdue projections, a supplementary read-only strict
timestamp scalar check, privilege metadata (including column privileges),
transaction settings, and cleanup. The bounded timeout test replaces only the
business SELECT in a test-local SQLAlchemy event with `SELECT pg_sleep(2)`;
the adapter's transaction-local `1500ms` timeout bounds the single attempt.
It expects the repository timeout classification and `DB_TIMEOUT`, then makes
one ordinary read to check recovery. This test was not run live. The existing
adapter currently maps generic `QueryCanceled` to `RepositoryExecutionError`;
whether PostgreSQL's actual statement-timeout diagnostic can be reliably
distinguished from caller cancellation remains unverified and is a required
live investigation, not a fresh defect finding.

The historical four-customer manifest supports a two-candidate case-insensitive
name ambiguity, has four distinct emails, and cannot establish 10/11-candidate
behavior. The lower(email) unique index structurally excludes duplicate
case-insensitive emails in valid schema state. Latest-event ties and an exact
end-to-end deadline equality are also not present in the fixed seed. No fixtures
were created. The 10/11 cases remain offline verified and live DEFERRED.

## Commands and results

- `pwd` — exit 0; printed the project root above.
- `git rev-parse HEAD` — exit 0; `45ce52dc3e3d07412c6d2ce69c476a7e9df5b677`.
- `git merge-base --is-ancestor 9f9ea8ce740a8a4af886e5ef2d05a08e040c38a3 45ce52dc3e3d07412c6d2ce69c476a7e9df5b677` — exit 0.
- `git diff --check HEAD` — exit 0.
- `sha256sum backend/migrations/versions/0001_initial_schema.py` — exit 0; expected digest above.
- Sanitized credential/identity `python3 -` heredoc, run once in the sandbox and once with broader local permissions: path checks passed; each SQLAlchemy attempt exited 4 at connection acquisition with sanitized `OperationalError`, no SQLSTATE, details suppressed. The command selected only the approved role settings, used `hide_parameters=True`, and did not print values.
- Password-free loopback probe command: `python3 - <<'PY'` with `socket.socket().connect(('127.0.0.1', 5432))`, a one-second timeout, and sanitized errno reporting. Without broader permissions it reported `EPERM`; with broader local permissions it reported `ECONNREFUSED`, errno 61.
- `env -i PATH="$PATH" HOME="$HOME" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 NEXUS_M22_ALLOW_DB_READS=0 .venv/bin/pytest -q -o addopts='' tests/test_m22_postgres.py` — exit 0; **13 skipped**, zero live connections.
- `env -i PATH="$PATH" HOME="$HOME" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 NEXUS_M22_ALLOW_DB_READS=0 .venv/bin/pytest -q -o addopts=''` — exit 0; **221 passed, 164 skipped**, one existing Starlette/httpx deprecation warning. The 13 additional skips are the new live-only tests, not regressions.
- `cd backend && .venv/bin/ruff check .` — exit 0.
- `cd backend && .venv/bin/ruff format --check .` — exit 0; 50 files already formatted.
- `cd backend && .venv/bin/mypy --no-incremental` — exit 0; 44 source files.
- Final `git diff --check HEAD` — exit 0.

No authenticated live test, security checker, timeout query, post-verification
database snapshot, Docker lifecycle command, database mutation, sequence call,
dependency install, Git commit, or push occurred.

## Verification matrix

| Requirement | Method / evidence | Result | Remaining limitation |
| --- | --- | --- | --- |
| Git baseline/history | `git rev-parse`, ancestry check, two intervening commit summaries | PASS | None for source baseline. |
| Frozen migration | SHA-256 command | PASS | Does not establish live revision. |
| Credential-file privacy | Mode, ignore and tracked-state checks, no values printed | PASS | Authentication not reached. |
| Database identity / authentication | Read-only preflight and loopback probe | BLOCKED | Listener refused connection; no fresh server identity or authenticated user. |
| Cluster ID, revision, fingerprint | Would use permitted role/catalog checks | BLOCKED | No database connection; historical values are not fresh. |
| Dataset preservation | Approved-view snapshot and manifest comparison | BLOCKED | No visible row counts or values observed. |
| Customer UUID/email/name resolution | New gated integration test | BLOCKED | No live test executed. |
| Two-candidate name ambiguity and UUID order | New gated test against seed manifest | BLOCKED | Existing seed supports this case but no live rows were read. |
| 10/11 candidates / email ambiguity | Seed/index source analysis | DEFERRED | 10/11 needs isolated fixtures; duplicate lower-email matches are excluded by unique index. |
| Pending and customer history | New gated tests against pure domain rules and manifest | BLOCKED | No live query executed. |
| Order/customer/event reads | New gated tests including missing and empty cases | BLOCKED | No live query executed. |
| Overdue timestamp, strict boundary, projections, latest event | New gated tests; scalar boundary is supplementary | BLOCKED | No live database timestamp or projection observed; exact end-to-end equality is not in seed. |
| Runtime privileges | New read-only table/column/sequence/schema metadata test | BLOCKED | No catalog metadata observed as nexus_tool. |
| Actual transaction settings / cleanup | Test-local SQLAlchemy event instrumentation | BLOCKED | No adapter connection executed. |
| Actual PostgreSQL timeout and adapter classification | One bounded gated timeout probe | BLOCKED | Listener unavailable; no SQLSTATE or repository exception observed. Offline classification is not live evidence. |
| Post-verification preservation | Would repeat the accessible baseline | BLOCKED | No pre-verification database baseline could be captured. |
| Offline regression/static checks | Commands above | PASS | Does not substitute for live verification. |

## Review and next gate

The independent reviewer returned **PASS for the source and evidence review,
with live verification blocked**. It found the opt-in test read-only and
appropriately gated, and confirmed `ECONNREFUSED` supports the documented live
blocker. The final review also checked the added `rolinherit` and database TEMP
privilege assertions against the frozen `NOINHERIT` policy; no issue was found.
No live evidence exists for reviewer assessment of actual database behavior.

No production source was changed; the proposed timeout test may expose a
repository timeout classification defect if a real bounded server timeout maps
to `DB_ERROR`. That behavior remains unobserved. Any correction is outside #028
and requires a separate owner-authorized task.

**M2.2B remains BLOCKED**, not PASS or PARTIAL, because the required live
database identity and repository checks could not begin. M2.2C is not ready for
authorization from this result. Resume #028 only after PostgreSQL is available,
then rerun the fresh preflight before enabling the gated suite. No M2.2C work is
started.
