# M1.5 seed preparation

Preparation only. No database seed or mutating integration test has been executed.
This additive administrative utility uses the existing bootstrap administrator;
application/runtime tool roles gain no privileges. It is never imported by startup.
The literal [dataset contract](../docs/M1_5_DATASET.md) defines 4 customers, 9 orders,
10 events and zero audit records. Canonical SHA256 is
`4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf`.
This is the offline expected checksum, not observed database evidence.

From the repository root, existing installed tools suffice:

```bash
backend/.venv/bin/python -m nexus.persistence.seed plan
backend/.venv/bin/python -m nexus.persistence.seed validate
backend/.venv/bin/python -m nexus.persistence.seed --help
```

These commands do not read credentials, import environment settings or connect.
The manifest uses explicit UUIDs/timestamps; repeated serialization is deterministic.
Names are fictional and emails use example.invalid. No audit content enters checksums.

## Future approved online procedure

The read-only check below executed under #016 and reported EMPTY. All apply,
seeded integration and clone/constraint commands remain UNEXECUTED proposals needing
separate owner approval. Use the existing ignored administrator file infra/.env
from the repository root (regular, not symlink, no group/other access, mode0600).
Do not copy its values into commands, source, logs or documentation. The utility
reads only its existing NEXUS_DB_ADMIN_PASSWORD entry. It pins postgres session/current
user, postgres database owner, PostgreSQL 16 and 127.0.0.1:5432.

```bash
backend/.venv/bin/python -m nexus.persistence.seed check --database nexus_ai --expected-cluster-id 7705524319955709990 --expected-schema-sha256 8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6 --env-file infra/.env
```

Check runs in a REPEATABLE READ READ ONLY transaction. It checks frozen migration
source/head, exact relation/role inventory, pinned schema fingerprint and all 22
existing deployed security assertions. It also rejects custom business-table
triggers and rewrite rules that the historical fingerprint does not encode.
Reads are bounded to each expected row count plus one: any extra row refuses,
while a potentially EXACT dataset is read completely. It never reads audit
rows or the identity sequence. EMPTY means all three business tables are empty;
EXACT means complete canonical rows equal the manifest and expected checksum;
anything partial, foreign, extra or changed refuses. Existing audit population is
independent of this classification. No initial_contract requirement is weakened.

Only after separate seed authorization:

```bash
backend/.venv/bin/python -m nexus.persistence.seed apply --execute --database nexus_ai --expected-cluster-id 7705524319955709990 --expected-schema-sha256 8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6 --env-file infra/.env
```

Apply is one transaction with 5-second lock and 30-second statement timeouts.
It guards the target, takes SHARE ROW EXCLUSIVE locks in customers/orders/events
FK order, revalidates under locks and classifies complete rows. These locks block
concurrent business writers/seeders while permitting reads. EMPTY inserts explicit
UUIDs and timestamps in FK order; EXACT succeeds with zero DML. All other states
refuse. Complete canonical rows, counts and checksum are checked before commit.
There are no updates, deletes, upserts, truncation, sequence resets or schema changes.
Audit rows and its sequence remain untouched, including the baseline 1/true state.
Concurrent legitimate audit writes are neither blocked nor classified as fixture drift.

After first apply, run the approved check, then (if authorized for the two-run gate)
repeat exactly the apply command and check again. Expected first result INSERTED,
second EXACT; both checks EXACT, counts 4/9/10 and checksum above. Record actual
outputs separately. EMPTY check reports expected counts, not observed seeded counts.
A REFUSE result requires read-only investigation; the utility provides no repair mode.
Any insertion/verification failure rolls back all business changes. Connection loss
near commit has uncertain outcome: never retry automatically; run read-only check
first. No automated cleanup or rollback deletion is provided.

## Integration boundary

QA prepares offline domain/guard tests and explicitly gated database checks.
Read-only fixture/role checks on nexus_ai may run only after separately approved
seeding. Constraint DML tests need distinct approval and a manually prepared marked
`nexus_m15_checks` clone (owner postgres, comment
`nexus-ai:m1.5-constraints-disposable`) made with TEMPLATE nexus_ai. Clone creation,
COMMENT and test DML are separate future operations; fixtures must not create,
upgrade, reset or change credentials/roles/grants. Never use nexus_m13_test or
nexus_m12_verify. The prepared constraint cases use only business UPDATE/DELETE statements and
roll back, with no intended sequence operation or audit insert. No protected
database audit sequence may advance; no sequence may be reset. This utility accepts nexus_ai
only and does not create the clone. No integration PASS is claimed by preparation.

## Prepared QA suites (no database execution in preparation)

`tests/test_m15_domain.py` and `tests/test_m15_seed.py` run offline. They compare
literal documented IDs/orderings, boundaries and the frozen canonical checksum;
mock transactions verify FK insertion order, exact no-op, refusal/postcheck,
pre-secret flag validation, redaction and bounded n+1 inspection. These checks do
not establish that a database has been seeded.

Future read-only suite (requires approved seed to be EXACT first): from backend,
set `NEXUS_M15_BOOTSTRAP_FILE` to the explicit private bootstrap file and, only
after separate approval, run `NEXUS_M15_ALLOW_DB_READS=1
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest
 tests/test_m15_postgres.py -k 'seeded' -q -x`. This administrator transaction is
REPEATABLE READ READ ONLY. It checks all full rows/counts/checksum, frozen schema
fingerprint (constraints/indexes), the 22 security assertions/views, and direct
bound SELECTs at the fixed anchor. It never invokes runtime tools or app audit
INSERT. Default collection skips before loading credentials or connecting.

Constraint suite requires another distinct approval and an already prepared
`nexus_m15_checks` on the same localhost cluster. A separately approved manual
administrator session may issue `CREATE DATABASE nexus_m15_checks TEMPLATE
nexus_ai` then `COMMENT ON DATABASE nexus_m15_checks IS
'nexus-ai:m1.5-constraints-disposable'`. Ensure source connections are quiescent
first; stop if the clone already exists or source connections prevent copying.
Never terminate connections automatically, create roles/grants, auto-migrate,
reuse nexus_m13_test/nexus_m12_verify, or drop a database. Clone creation/COMMENT
are not performed by tests and are not authorized by this runbook.

After that separate approval, from backend run
`NEXUS_M15_ALLOW_CONSTRAINT_WRITES=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest tests/test_m15_postgres.py -k clone_constraints -q -x`
with the explicit bootstrap-file variable. A fixed endpoint/database, exact
cluster/admin/owner/comment, frozen source head/schema, EXACT rows and absence of
business triggers/rewrite rules are checked before DML. Six cases verify orphan
FK, invalid status/event type, expected-delivery ordering, case-insensitive email
uniqueness and FK RESTRICT. Each changes existing business UUID rows in a savepoint
and rolls back the outer transaction. No audit/identity/sequence/default operations
occur. The suite never creates, migrates, clones or drops databases. Both opt-ins
remain zero during preparation. These future checks remain unexecuted until approved.


## Exact proposed integration commands (UNEXECUTED)

After owner approval and successful seed-twice checks, from repository root:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=1 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 NEXUS_M15_BOOTSTRAP_FILE="$PWD/infra/.env" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 backend/.venv/bin/python -m pytest backend/tests/test_m15_postgres.py -k seeded -q -x
```

Three read-only cases check full seeded rows/view equality, pending/overdue
selection at the fixed anchor, customer history and shipment-event tie ordering.
They refuse EMPTY or foreign data; a correctly migrated empty target is eligible
for first seed, but not for a claimed seeded integration PASS. An empty/unmigrated
database is refused by the migration/schema/security guards, not auto-created.

Optional clone/constraint approval is separate from approving the real seed.
The source must be quiescent for TEMPLATE cloning; do not force-disconnect clients.
Preflight that nexus_m15_checks does not exist and stop if it does. In an explicitly
approved bootstrap administrator session connected to postgres, these are the
exact future SQL commands, issued separately (CREATE DATABASE cannot run in a
transaction). Run COMMENT only after CREATE succeeded:

```sql
SELECT datname FROM pg_database WHERE datname = 'nexus_m15_checks';
CREATE DATABASE nexus_m15_checks TEMPLATE nexus_ai;
COMMENT ON DATABASE nexus_m15_checks IS 'nexus-ai:m1.5-constraints-disposable';
```

Clone creation is persistent database DDL and is NOT authorized or performed in
preparation. It copies existing data/object ACLs; database-level defaults and
per-database role settings need not match nexus_ai. In particular PUBLIC CONNECT/
TEMP may apply in the clone. Tests are administrator-only there and make no claim
of runtime confinement in that database. No new roles/grants, HBA changes or
migration replay is proposed. Leave any created clone in place after testing;
there is no automatic DROP/cleanup or permission repair.

Only after distinct approval of that clone and its rollback-scoped test mutations:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=1 NEXUS_M15_BOOTSTRAP_FILE="$PWD/infra/.env" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 backend/.venv/bin/python -m pytest backend/tests/test_m15_postgres.py -k clone_constraints -q -x
```

Six expected IntegrityError cases are required to match the documented SQLSTATE.
If an invalid statement succeeds or a different error occurs, stop; outer rollback
restores clone rows. Never change constraints/grants, reset sequences, rerun committed
seed DML blindly, or repurpose nexus_ai/nexus_m13_test/nexus_m12_verify for this fixture.
The clone fixture verifies PostgreSQL16, superuser/admin identity, owner/marker,
frozen revision/schema and exact seeded data before yielding a writable connection.

Future validation queries in READ ONLY nexus_ai sessions include counts for all
three business tables and audit_events, the official security checker, seed check
EXACT/checksum, and the bound fixed-anchor SELECTs in the prepared tests. Snapshot
audit_events_id_seq last_value/is_called and protected markers/owners/ACLs before
and after. The seed tool never reads audit contents; external preservation checks
record counts/sequence only. Keep other administrative schema/role changes quiescent;
seed-table locks do not promise isolation from a concurrent trusted administrator.
