# M1.4 security verification tests

During preparation no runtime tests ran. Under separately approved #015, the
fail-fast authenticated suite ran once: **49 passed**. Future state-changing probes
need explicit approval; do not repeat them merely for read-only review. Default discovery skips every
`security_runtime` case before reading files or connecting. No fixture provisions
credentials, creates roles/schema, seeds data, or touches the M1.2/M1.3 databases.

Static verification from the repository root:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 make backend-lint backend-typecheck backend-test
(cd backend && .venv/bin/mypy --strict security/migrations/env.py)
```

Pure tests cover offline/no-secret/no-connection behavior, exact target/cluster
identity, initial source freezing, empty target conflicts, catalog fingerprints
including same-named changed checks, partial deployment, role conflicts, secret
error redaction, credential gates and exact grant/view policy source. Source
assertions do not prove PostgreSQL syntax or effective deployed behavior.

Executed once under #015 after separate activation and test approvals. The
following command is a reference; a future state-changing run requires approval:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 \
NEXUS_M14_ALLOW_DB_TESTS=1 NEXUS_M14_ACK_TARGET_SCOPE=1 \
NEXUS_M14_DATABASE=nexus_ai \
NEXUS_M14_EXPECTED_CLUSTER_ID=7705524319955709990 \
NEXUS_M14_ADMIN_ENV_FILE="$PWD/infra/.env" \
NEXUS_M14_RUNTIME_ENV_FILE="$PWD/infra/.env.runtime" \
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 backend/.venv/bin/python -m pytest backend/tests/test_security_runtime.py -q -x
```

The runtime fixture requires exact target/cluster, mode0600 non-symlink runtime
credentials, already enabled runtime logins and all effective read-only catalog
checks. It stops on incomplete grants rather than continuing test mutations.
Actual app/tool connections prove authentication and login search paths; SET ROLE
alone cannot prove these. The owner role must remain NOLOGIN.

Positive tests check all three view projections and explicit audit INSERT without
RETURNING. Negative statements must fail with SQLSTATE `42501`; a syntax, missing
object or constraint error is not accepted as a permission denial. Tests cover
base/audit/migration reads, view/base writes, runtime DDL, role switching and grant
escalation, sequence reads and nextval, audit mutation, forced identity and RETURNING.
No permanent seed rows are needed for permission checks.

Transactions/savepoints roll back DML and unexpected DDL, including a mistakenly
successful forbidden operation. **Audit identity INSERT consumes a sequence value
even after rollback.** A mistakenly authorized nextval can also consume a value.
Separate execution approval must cover those sequence effects. No direct setval
negative statement is executed: a grant regression could reset persistent state
and rollback would not undo it. Its forbidden sequence UPDATE privilege is checked
by the effective read-only verifier instead. No DROP, database reset, downgrade or
sequence reset is a recovery step. A failed negative test is a security failure;
retain state and inspect before any separately approved forward repair.

Tests do not prove tenant isolation (views are unfiltered), all future database
objects/defaults, cloud security, audit retention, or cross-database confinement.
The SQL verifier checks creating-role global function defaults and absence of
runtime future-object default grants; an actual future-object default probe would
need separately reviewed owner DDL and is not included in this suite. Email remains
visible in the customer view. Retention remains an M5 policy gate.

## Read-only verifier correction fixtures (#014)

These are administrator catalog checks, separate from authenticated runtime
permission tests. The existing PostgreSQL deployment must already exist. After
explicit catalog-read approval, run from the repository root:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 backend/.venv/bin/python -m pytest backend/tests/test_security_verifier.py -q --tb=short -x
```

The focused run executed: **62 passed**. Five tests are pure failed-assertion
propagation checks; 57 use a fixed nexus_ai bootstrap-admin connection, approved
cluster identity and `SET TRANSACTION READ ONLY`. The fixture opt-in is checked
before loading credentials. No fixture authenticates as an app/tool role, creates
an object, changes a grant, inserts a row or advances a sequence.

Catalog-shaped CTEs and ACL arrays provide negative inputs to the production SQL
without mutating catalogs. Tests distinguish NULL defaults from explicit empty
ACLs, retain PUBLIC/role/grant-option entries, verify inherited column rights,
audit INSERT grants and sequence denial, and reject overprivileged catalog-role
fixtures. View fixtures cover approved deparsing and reject changed order, types,
source OID, ownership, security options, joins, filters, expressions and extra SQL.
A NULL-options test prevents bool_and from ignoring a failed per-view condition.

The view verifier accepts a closed plain-projection grammar, not arbitrary SQL
that happens to be equivalent. All tokens must match an approved SELECT shape;
exact output names/types/order and source relation OIDs are checked independently.
The original effective has_*_privilege assertions remain authoritative for real
table/column/database/schema/sequence permissions. A missing ACL is never treated
as proof of denied effective access. Default safe discovery skips these 57 reads
unless explicitly enabled; the separately gated 49 runtime tests are excluded from safe regression runs.
Their one approved execution and sequence effect are recorded in M1_4_VERIFICATION.md.


The #015 hardening adds an explicit tool TRUNCATE denial and representative app
business UPDATE/DELETE denial probes. Authentication checks compare both session_user
and current_user against the intended login, in addition to login search_path. The
command above uses `-x`: stop on the first failure or error, including any forbidden
statement that unexpectedly succeeds. Do not repeat a failed mutating suite or
change grants to make it pass. Record both last_value and is_called before/after
the authorized run; do not reset the sequence.
