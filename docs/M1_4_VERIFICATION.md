# M1.4 — Database roles, views and security preparation (#011)

Date: 2026-11-08 (Africa/Tunis)
Current status: **#015 M1.4 PASS**. Explicitly approved activation, 49 authenticated permission tests, all 22 official assertions, final safe regressions and independent review passed. Only nexus_app/nexus_tool have SCRAM-backed LOGIN; nexus_owner remains NOLOGIN/passwordless. Credentials are private and Git-ignored. Target-scoped security was explicitly accepted. Earlier preparation/deployment/approval-pending sections are historical. M1.5 has not started.

## Discovery and baseline

Confirmed project root: `/Users/ihebsayah/Documents/my portfolio/nexus-ai`.

Read AGENTS, Architecture/Requirements/Roadmap, M1.3 evidence, both Proposed ADRs, backend migration runbook/models/revisions/tests and infrastructure. A pre-edit snapshot covers 81 non-secret files. Frozen initial revision is 0001_initial_schema; existing online migration tools remain restricted to marked nexus_m13_test. No dependency installation is required for this preparation.

Read-only PostgreSQL catalog query and selected container inspection exited 0. Observed PostgreSQL 16.15, healthy, sole binding 127.0.0.1:5432; cluster identifier 7705524319955709990. nexus_ai is empty and owned by postgres; nexus_m13_test remains owned/marked from M1.3; nexus_m12_verify retains nexus-m1.2-persistence-probe. All three target roles are absent, no related memberships exist, no custom default ACLs exist. In nexus_ai, public is owned by pg_database_owner with PUBLIC USAGE and owner USAGE/CREATE; database datacl is NULL, invoking PostgreSQL defaults including PUBLIC CONNECT/TEMP. No password or pg_authid secret column was queried.

## Proposed security/deployment plan (before implementation)

The architect pass recommended exactly three roles: nexus_owner NOLOGIN, and nexus_app/nexus_tool initially NOLOGIN, all elevated attributes disabled and no memberships. Bootstrap administration must perform privileged role creation/ownership work; controlled migrations may SET LOCAL ROLE nexus_owner. No owner password is needed. Database ownership remains with postgres; designated application objects/public namespace ownership moves to nexus_owner only in a separately approved future deployment.

The three views preserve exact Architecture §10.3 projections and use owner-rights security_invoker=false with schema-qualified sources. They belong to the non-superuser owner role. Invoker views were rejected because they require base-table privileges, defeating tool SELECT-only-on-views. No row filters/RLS/security-definer functions or extra roles are introduced. security_barrier is unnecessary for these unfiltered projections; future row policies would require review. These views project columns and expose all rows; they are not tenant isolation.

nexus_tool receives only SELECT on v_customers/v_orders/v_shipment_events and required target database CONNECT/schema USAGE. nexus_app receives only column-level INSERT on the 11 audit writer columns, excluding generated id; no SELECT/RETURNING, UPDATE/DELETE/TRUNCATE or sequence privileges. PostgreSQL16 implicit ALWAYS identity insertion does not need direct sequence USAGE; future positive insertion and denied nextval/setval/read tests must verify this rather than grant excess sequence access.

Revoke target PUBLIC CONNECT/TEMP and schema rights; grant required target access explicitly. Revoke existing runtime/PUBLIC object rights before exact grants. Default privileges are scoped to creator nexus_owner in nexus_ai, with no blanket future runtime table grants. PUBLIC function EXECUTE defaults must be removed at the creator-global-within-database level; schema-only default revocation cannot subtract global defaults. Deployment uses explicit search_path and qualified SQL; SET ROLE does not load ALTER ROLE login GUC defaults, so tests must distinguish role simulation from actual authenticated login behavior.

Email decision: retain email in v_customers for documented exact lookup. The tool role can read that column/all view rows; suppressing email in answers/logs is application policy, not an enforced database restriction.

Important pending decision: target ACLs cannot remove PUBLIC CONNECT/TEMP inherited in untouched databases. This is a nexus_ai object/DDL boundary, not cluster-wide connection/DDL isolation. Before enabling runtime LOGIN, the owner must explicitly accept that limitation or separately approve an HBA/other-database isolation plan. No protected database ACL or HBA change is silently introduced here.

Deployment source will be additive administrator SQL/bootstrap orchestration, outside ordinary restricted Alembic migrations. Preserve the frozen initial revision, existing single head and M1.3 target guard. Prepare a separate explicit initial-only application of exactly 0001_initial_schema to empty nexus_ai, followed by roles/ownership/defaults/views/grants, catalog verification and separately approved credentials/login/tests. Existing-role/object conflicts must stop, not be reused or overwritten. Recovery is fail-closed, retaining committed schema and disabled roles with forward repair; no automatic reset/drop/downgrade or REASSIGN OWNED.

## Sequential specialist work

1. architect: trust-boundary/options analysis (read-only), completed.
2. data-engineer: role/grant/view SQL and policy source, completed.
3. backend: safe deployment integration and inspection commands, completed.
4. QA: static/security test design and non-mutating validation, completed.
5. reviewer: independent read-only preparation assessment, completed (PASS for preparation).

## Evidence and approval boundaries

Role/view creation, real initial migration, grants/ownership/default-privilege changes, credential generation/rotation/LOGIN activation and runtime privilege test writes are all unexecuted and require separate approval. Existing M1.3 test schema must not be downgraded or altered by this preparation. Static code/assertion and read-only evidence will be recorded below; no runtime privilege test will be marked PASS unless executed under a later authorization.

## Prepared deployment assets

- `backend/security/apply_security.sql`: administrator transaction with fresh-state guards, three NOLOGIN roles, ownership/default ACL policy, exact views and runtime grants.
- `backend/security/verify_security.sql`: read-only effective table/column/database/schema/sequence rights, memberships, ownership, view projections/options and default ACL assertions.
- `backend/src/nexus/persistence/security_admin.py`: offline plan/render; read-only deployment check; separately guarded future initial-only schema application and security transaction.
- `backend/security/migrations/env.py`: isolated initial-only Alembic environment reusing frozen 0001; original M1.3 environment remains unchanged.
- `backend/src/nexus/persistence/runtime_credentials.py`: unexecuted provisioning source with explicit execution/scope gates, fixed exclusive ignored mode0600 runtime file, two generated runtime passwords and atomic password/LOGIN transaction. No owner password.
- `backend/security/README.md`: exact proposed commands, scope, permissions, ordering and recovery.
- Makefile: additive offline `security-plan` / `security-sql` targets. No deployment is implicit in normal checks.
- `.env.example`: removes obsolete owner-password placeholder because the owner stays NOLOGIN. No real credential is included.

The CLI freezes the initial migration SHA256 and accepts no downgrade or new revision. Initial application requires the observed fresh target and no extra user relations/functions/types/schemas/defaults/roles. A catalog fingerprint recorded after successful initial deployment must match before the security stage; it includes check bodies, FK/PK/index definitions, columns/types/nullability/defaults/identity. This supplements Alembic comparisons, which alone do not compare check semantics. A trusted concurrent administrator is outside these guard guarantees.

## Separate future execution proposal — DO NOT EXECUTE NOW

Exact command lines live in [the deployment runbook](../backend/security/README.md#prepared-backend-entry-points) and [credential procedure](../backend/security/README.md#future-credential-procedure--execution-approval-gate). All target `127.0.0.1:5432`, exact database `nexus_ai`, observed cluster `7705524319955709990`; bootstrap administration uses the existing private file without displaying it.

| Order / operation | Proposed command | Expected mutations / permission | Preconditions, stop and recovery |
| --- | --- | --- | --- |
| 1. Catalog/identity baseline | `backend/.venv/bin/python -m nexus.persistence.security_admin check --database nexus_ai --expected-cluster-id 7705524319955709990 --env-file infra/.env` | Read-only; bootstrap catalog access | Current NOT_DEPLOYED/exit 2 is expected. Unexpected partial state or identity mismatch stops; preserve M1.2/M1.3. |
| 2. Frozen initial schema | Same CLI `initial-apply --database nexus_ai --expected-cluster-id 7705524319955709990 --env-file infra/.env --execute` | Creates four domain/audit tables, tracking table, constraints/indexes/identity sequence; bootstrap DDL | Empty fresh target, frozen source, no roles. Transaction failure rolls back; lost acknowledgement requires inspection. Retain committed schema; record emitted fingerprint only after successful commit. No downgrade/reset. |
| 3. Roles, ownership, defaults, views and grants | Same CLI `apply --database nexus_ai --expected-cluster-id 7705524319955709990 --expected-schema-sha256 "$APPROVED_INITIAL_SCHEMA_SHA256" --env-file infra/.env --execute` | Three cluster roles NOLOGIN, target ownership/ACL/defaults, three views, login search-path settings; superuser administrator | Fingerprint from successful step 2; fresh role names, exact empty schema/ACLs. SQL owns one BEGIN/COMMIT. Conflict stops without reuse. Before commit rollback; after commit retain disabled roles and repair forward through reviewed SQL. |
| 4. Effective policy and ownership | Repeat exact step 1 command | Read-only assertions; no mutation | All assertions true required. Failure keeps activation blocked; inspect rather than rerun creation blindly. Includes owner, view contract, defaults, PUBLIC and column ACLs. |
| 5. Credentials and runtime LOGIN | `backend/.venv/bin/python -m nexus.persistence.runtime_credentials provision --database nexus_ai --expected-cluster-id 7705524319955709990 --env-file infra/.env --runtime-env-file infra/.env.runtime --acknowledge-target-scope --execute` | Exclusively creates ignored mode0600 file; sets two SCRAM passwords and enables both runtime LOGIN roles in one transaction; bootstrap superuser | Separate approval must explicitly accept target-scoped cross-database limitation or replace this step with reviewed isolation. Effective policy passes, both roles NOLOGIN/no sessions, file absent, Git ignores path, no unreviewed extensions/preload hooks. No owner password. Failure retains any file; commit-ack loss leaves unknown outcome requiring read-only inspection. Never overwrite/rotate/reset automatically. |
| 6. Real authenticated positive/negative tests | Exact opt-in pytest command recorded with test source below | Only separately approved rollback-scoped probes; audit identity advancement persists across rollback | Deployed policy, successful credentials/LOGIN, cluster/target guards and explicit test approval. All live tests are unexecuted here. Any unexpected permission succeeds -> stop; no automatic grants/reset to make tests pass. |

The credential transaction suppresses statement/duration/sampling/error/debug/parameter logs before password SQL; unknown extensions or preload hooks refuse execution. Values stay out of argv, stdout, driver error text and examples. Session controls do not protect against trusted administrators, external server/OS monitoring or process memory. No claim of absolute secret invisibility is made. NOLOGIN does not terminate established sessions; termination would need separate approval. A nontransactional file may remain after failed database changes; preserve it and inspect, never silently regenerate.

## Initial observed static/read-only results

- `make migration-heads migration-history migration-sql security-plan`: exit 0; single head `0001_initial_schema`; offline schema SQL rendered; plan explicitly excludes implicit deployment/credentials.
- Read-only `security_admin check` command in step 1: exit 2, `NOT_DEPLOYED: nexus_ai is empty and designated roles are absent.` This is expected baseline evidence, **not** a deployed security PASS.
- `make frontend-lint frontend-typecheck frontend-test frontend-build NEXT_BUILD_FLAGS=--webpack`: exit 0. ESLint, generated route types/TypeScript, one Vitest test and Next.js 16.4.5 production build passed; `/` and `/_not-found` generated. Build output is local ignored generated material.
- `runtime_credentials --help`: exit 0; help only, no credential generation or connection.
- Read-only preservation probe (two PostgreSQL transactions through existing Docker socket): exit 0; captured nexus_ai/database comments/ACLs/roles/defaults and M1.3 revision/relations/owners/ACLs/zero app row counts exactly equal pre-edit snapshots. M1.2 marker remains `nexus-m1.2-persistence-probe`.
- `git check-ignore infra/.env infra/.env.runtime backend/.venv frontend/node_modules frontend/.next frontend/tsconfig.tsbuildinfo`: exit 0; every listed path ignored. Runtime file is not created.

SQL files have been rendered/source-checked only. PostgreSQL has not parsed or executed their DDL/DCL; preparation cannot establish deployed grants or runtime behavior. Remaining backend/security checks and final review follow below.

## Backend and prepared-test evidence

`NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 make backend-lint backend-typecheck backend-test` exited 0: Ruff check/format passed (26 Python files), strict mypy passed (23 source files), pytest **61 passed, 82 skipped**, one existing Starlette deprecation warning. Separate `(cd backend && .venv/bin/mypy --strict security/migrations/env.py)` exited 0 (one file). Early local formatting findings were corrected before the successful checks; no failed iteration is represented as a pass.

New test modules: `test_security_admin.py`, `test_runtime_credentials.py`, `test_security_runtime.py`; pytest adds the `security_runtime` marker only. Pure tests use fake secrets/mocks, generate no real credentials and exercise no database state. Future tests are independently gated, exact-target/cluster authenticated checks and require actual effective policy before any probes.

Skipped counts: 36 existing M1.3 PostgreSQL tests and 46 new M1.4 runtime tests. All 46 live permission tests remain **BLOCKED / unexecuted** in this preparation phase. [Testing runbook](../backend/security/TESTING.md) records the exact future opt-in command and expected effects. Positive audit INSERT is rolled back but advances the identity sequence; an unexpectedly permitted nextval can also advance it. A direct setval test is deliberately omitted because rollback cannot undo a reset; effective sequence UPDATE denial is catalog-checked instead. No runtime probe or future-object default DDL was executed.

## Final preparation verdict

| Gate / M1.4 exit criterion | Status | Evidence / limitation |
| --- | --- | --- |
| Discovery, proposed design and sequential specialist preparation | PASS | Architect → data-engineer → backend → QA → independent reviewer, sequential. |
| Additive roles/views/security/deployment/test source | PASS for preparation | Guarded source and concrete execution proposal exist; frozen M1.3 revision unchanged. |
| Non-mutating lint, strict types, pure tests, offline migrations and frontend regressions | PASS | Executed commands above; no live test substituted for a skip. |
| Effective least-privilege grants enforced in PostgreSQL | BLOCKED | No roles/views/grants deployed; current read-only checker reports NOT_DEPLOYED. |
| Append-only audit insertion proven for application role | BLOCKED | Prepared authenticated tests unexecuted; no runtime role exists. |
| Owner limitations, email exposure and retention documented | PASS for documentation | Owner/superuser can alter audit; email/all rows visible to tool; retention/deletion policy remains M5. |
| Credential provisioning/login and positive/negative permission tests | BLOCKED | Source only. Separate execution approval and cross-database scope decision required. |
| Preservation of M1.2/M1.3 and protected development configuration | PASS for observed catalog baseline | Exact captured catalog/marker/revision/row counts unchanged; source hash review below. |
| Independent final review | PASS for preparation | No material source-level finding; independent narrow tests 34 passed / 46 skipped, exit 0. |

Overall **M1.4 PARTIAL: preparation completed and independently reviewed; runtime execution gates remain BLOCKED**. This does not mark roadmap runtime exit criteria complete. No M1.5 work is authorized or started.


## Independent reviewer findings and corrections

Reviewer verdict: **PASS for preparation; PARTIAL overall**, no unresolved material source-level findings. Reviewed role/view privileges, PUBLIC/default/column ACL handling, migration ordering and target guards, credential storage/logging/failure lifecycle, negative-test intent and actual-versus-unexecuted evidence. Independently ran narrow pytest: **34 passed, 46 skipped**, exit 0; live tests remain blocked. No runtime mutation or secret generation occurred during review.

Material issues resolved during preparation before final review:

- Initial empty-target checks now include functions/types/relations/custom schemas/defaults and expected baseline ACLs, repeated inside the initial transaction.
- Named checks alone were insufficient to detect changed semantics; the initial deployment now records a catalog fingerprint required before security application.
- A credential plan with only a nonexistent future interface was replaced by concrete guarded source. It remains entirely unexecuted and requires separate approval.
- Removed the obsolete owner-password placeholder; nexus_owner is NOLOGIN with no password.
- Kept direct setval probes out of live tests because a failed security boundary could reset state irreversibly; catalog UPDATE denial is prepared instead.

Reviewer comments retained as explicit limitations: cross-database PUBLIC access, visible customer email, absent row isolation, password/commit acknowledgement uncertainty, and SQL/runtime behavior awaiting real execution. No reviewer approval is presented as permission to deploy.

## File and state preservation

A Python SHA256 comparison against the pre-edit 81-file snapshot exited 0: all originals still exist; only six intended original files changed: Makefile, README.md, .env.example, backend/pyproject.toml (marker only), docs/ARCHITECTURE.md and docs/ROADMAP.md. Eleven new source/test/runbook/evidence files were added. All 22 protected configuration/skill files, frozen initial revision, original migration environment/settings, models, application scaffolds, both lockfiles, infrastructure configuration and M1.2/M1.3 reports are unchanged. Independent reviewer repeated the source/snapshot comparisons.

Existing infra/.env remains mode0600 and ignored; infra/.env.runtime does not exist. Git status exited 0 and reports the pre-existing untracked repository layout (there are no tracked/staged files); git ls-files remains empty. No commit or push was performed. Both ADR status checks show Proposed. A local Markdown file-link check exited 0 for 54 links (anchor fragments not checked by that script).

Additions:

```text
backend/
  security/
    README.md
    TESTING.md
    apply_security.sql
    verify_security.sql
    migrations/env.py
  src/nexus/persistence/
    security_admin.py
    runtime_credentials.py
  tests/
    test_security_admin.py
    test_runtime_credentials.py
    test_security_runtime.py
docs/M1_4_VERIFICATION.md
```

No schema, roles, views, credentials, application data, MCP/LangGraph/Ollama integration, dependency installation or Docker lifecycle change was introduced in PostgreSQL/runtime. Big Pickle and OpenCode configuration remain unchanged. This concludes **M1.4 preparation only**, with no M1.5 work. Separate approval must cover each future persistent operation and the credential activation scope decision before execution.


Final repeat limitation: after review, the final source-preservation check exited 0
(all 81 originals retained, only six intended originals changed, runtime credentials
absent, existing secret mode0600, empty index). A redundant repeat of the read-only
Docker/PostgreSQL comparison was **not executed**: automatic permission review
did not finish before its deadline. This is an approval-review timeout, not a
database test failure. The earlier executed comparison exited 0 with exact matching
before/after catalogs; the independent reviewer checked those saved snapshots. No
database-changing command ran afterward. No success is claimed for the timed-out
repeat, and no broader permission retry or additional execution is needed for this
preparation-only result.

## Controlled deployment #012 — BLOCKED before mutation (2026-11-08)

**Deployment-stage verdict: BLOCKED. Overall M1.4 remains PARTIAL.** Preparation
history above is retained; no initial schema or security transaction was executed
in this deployment attempt. The owner authorized the frozen schema, exactly three
NOLOGIN roles, policy/views and read-only verification, but no credentials/LOGIN,
runtime tests, infrastructure lifecycle changes, commits or M1.5.

### Authorization and source preflight

Confirmed root `/Users/ihebsayah/Documents/my portfolio/nexus-ai`; Git was clean
at `0e3536f` before this report update. The following source SHA256 values match
committed reviewed files (source preflight exit 0):

| Source | SHA256 |
| --- | --- |
| Frozen 0001 revision | `b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c` |
| apply_security.sql | `6e5f7b2db49a75588a729182013af65909d9bcb9b048a77ee4836e2bf20dd649` |
| verify_security.sql | `4dfb5906065e7febc98429a5f35d263a9a98baaa4f9be3c2adc72df4f905e4aa` |
| Dedicated security migration env | `ab78bdb7dd85cc2a516d0848d042c874806e5443eb904c5dd4ef39e80d323fdb` |
| security_admin.py | `449b8a0cee1c89f321b22d6f864dff3ea7ed896c363e658cde15dcc974b22b83` |

Initial restricted `docker inspect --format '{{.State.Health.Status}} {{json .NetworkSettings.Ports}}' nexus-ai-postgres-1`
exited 1: sandbox denied Docker socket access. The owner then explicitly approved
broader local Docker/database access for this deployment. The identical approved
inspection exited 0: `healthy`, sole published binding `127.0.0.1:5432`.

A read-only comparison (`python3 /tmp/nexus-m14-preserve.py`, exit 0) observed the
same saved baseline: PostgreSQL 16.15, cluster `7705524319955709990`, nexus_ai empty,
all three designated role names absent, no target custom defaults, unchanged
initial database/schema ACLs. M1.3 revision remains `0001_initial_schema`, marker
`nexus-ai:m1.3-disposable`, all 19 public relations/owners/ACLs unchanged and zero
application rows. M1.2 marker remains `nexus-m1.2-persistence-probe`. This temporary
probe performs only BEGIN READ ONLY / catalog SELECT / COMMIT via existing Docker
psql; it prints no credentials. Existing runtime credential file is absent.

### Blocking guard failure and stop

Before Phase B, a direct read-only invocation of the prepared guards used
`backend/.venv/bin/python -` to import `identity` and `empty_target`, read the
explicit existing bootstrap file, connect only to local nexus_ai, execute
`SET TRANSACTION READ ONLY`, then call:

```python
identity(connection, '7705524319955709990')
empty_target(connection)
```

Identity verification succeeded; **empty_target failed, process exit 1**, with:

```text
psycopg.ProgrammingError: only '%s', '%b', '%t' are allowed as placeholders, got '%''
```

The prepared raw-driver query contains `nspname NOT LIKE 'pg_%'`. SQLAlchemy's
empty parameter mapping causes psycopg to parse that literal `%` as a placeholder.
This is a client SQL transport defect, not evidence of a changed database baseline.
No credentials appeared in the reported failure. The failed read-only transaction
was rolled back on connection closure.

**STOPPED before initial-apply.** No schema fingerprint was produced; the
fingerprint variable was neither set nor invented. Phase B initial-apply, Phase C
apply and Phase D post-deployment checker were not executed. No role, view,
privilege, ownership, password or LOGIN change occurred. The reviewed SQL and
Python source have not been changed to bypass the stop.

A proposed correction for a separate reviewed continuation is to send literal
administrator SQL without an empty driver parameter mapping (for example the
SQLAlchemy `no_parameters` execution option), consistently covering the guard
and full security SQL script. The same literal-percent issue is present in the
prepared security script. Add regression coverage for the transport boundary;
preserve the SQL policy itself. No fix or retry is claimed in this stage.

### Executed regressions and boundaries

The following full command exited 0:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 make backend-lint backend-typecheck backend-test frontend-lint frontend-typecheck frontend-test frontend-build NEXT_BUILD_FLAGS=--webpack
```

Observed Ruff check/format PASS (27 Python files), strict mypy PASS (23 source
files), pytest **61 passed / 82 skipped / one existing Starlette deprecation
warning**. Frontend ESLint, route generation/TypeScript, one Vitest test and
Next.js 16.4.5 Webpack production build all PASS. All 36 M1.3 database and 46 M1.4
runtime tests were skipped; none of these skipped checks is reported PASS.
Separate `(cd backend && .venv/bin/mypy --strict security/migrations/env.py)`
exited 0 (one file).

`git check-ignore infra/.env infra/.env.runtime backend/.venv frontend/node_modules frontend/.next`
exited 0; every listed path remains excluded. Both ADR status checks returned
Proposed. No runtime secret file, new dependency, source/configuration modification,
Docker lifecycle operation, commit or push was introduced.

### Deployment exit criteria

| Criterion | Status | Actual evidence |
| --- | --- | --- |
| Root and approved source hashes | PASS | Clean committed baseline and hashes above. |
| Healthy PostgreSQL/version/localhost/cluster | PASS | Healthy localhost-only inspect; exact catalog baseline and identity guard. |
| Empty target, absent roles, M1.2/M1.3 preservation | PASS for catalog comparison | Exact captured baseline unchanged; executable empty-target guard is BLOCKED by transport defect. |
| Frozen initial schema application/fingerprint | BLOCKED / unexecuted | No Phase B command or resulting fingerprint. |
| Three NOLOGIN roles, object ownership and views | BLOCKED / unexecuted | Roles/views do not exist; no security transaction. |
| Effective audit/view/PUBLIC/default privileges | BLOCKED / unexecuted | No deployed policy exists to verify. |
| Static/backend/frontend regressions | PASS | Actual commands/results above. |
| Authenticated runtime privilege tests | NOT AUTHORIZED / unexecuted | Credentials and LOGIN forbidden in this stage. |
| Credential exclusion and Proposed ADRs | PASS | File absent/paths ignored/status checks. |
| Independent review | BLOCKED deployment confirmed | Reviewer independently confirmed the transport defect, unchanged approved source and saved catalog evidence; no deployed-security PASS claimed. |

Remaining gates: review and correct the literal-SQL transport defect before
resuming the frozen initial/schema security commands; preserve all original
preconditions and recheck them. Credential activation still requires its own
approval and target-scope decision, followed by separately approved authenticated
tests. Stop after this deployment attempt; no M1.5.


### Independent final review and final preservation

Reviewer verdict: **deployment BLOCKED, overall milestone PARTIAL**. High-priority
finding at security_admin.py raw driver guard/policy calls: a literal percent is
passed with an empty parameter mapping. The independent reviewer inspected the
installed SQLAlchemy execution branch: `no_parameters=True` selects parameterless
driver execution when the mapping is empty; nonempty bound queries retain normal
parameter handling. It independently confirmed the five approved source hashes,
HEAD 0e3536f, all 87 tracked files and saved database/M1.3 snapshots. It did not
claim independent execution of the recorded regression suite or live database
queries. The defect remains unresolved in approved source; no retry was performed.

The concrete proposed Python change, **not applied**, is to add this argument to
the existing `sa.create_engine` call in `run_online`:

```python
execution_options={"no_parameters": True},
```

This changes the Python hash and therefore needs a reviewed continuation under
the owner's approved-source preflight requirement. It must be accompanied by a
transport regression test proving literal percent SQL reaches psycopg without an
empty mapping and that real nonempty bound parameters remain bound. Neither the
frozen migration nor SQL policy text needs modification. No safety guard should
be removed, disabled or relaxed. The corrected source must be reviewed and hashed,
then all preconditions repeated before the original deployment commands resume.

Final `python3 /tmp/nexus-m14-preserve.py`: exit 0; exact saved target and M1.3
catalogs/markers/ACLs/row counts remain unchanged after the failed guard. Final
source/credential/status check: exit 0; all 87 tracked files retained and unchanged
except this verification report, infra/.env still mode0600, infra/.env.runtime
absent. Git status contains only ` M docs/M1_4_VERIFICATION.md`. No commit or push.
No Phase B schema fingerprint exists. Both ADRs remain Proposed. Stop here.

## Transport correction and continuation #013 — deployment PARTIAL (2026-11-08)

The owner explicitly authorized the narrow transport correction, focused tests,
reviewed new hash, renewed preflight and continuation of #012's schema/policy
scope. No passwords, LOGIN, authenticated runtime tests or M1.5 are authorized.
The broader local Docker/database access approved for #012 remains applicable to
this continuation; no additional system operations are introduced.

### Baseline, exact change and compatibility

Root and HEAD remain `/Users/ihebsayah/Documents/my portfolio/nexus-ai` and
`0e3536f`. At entry, only the retained #012 verification report was modified;
application/security SQL/configuration source matched the committed baseline.
Installed SQLAlchemy **2.0.57** and psycopg **3.3.8** were inspected and exercised;
no packages changed. The old Python source SHA256 was
`449b8a0cee1c89f321b22d6f864dff3ea7ed896c363e658cde15dcc974b22b83`.

The complete production-code diff is one create_engine argument in run_online:

```python
execution_options={"no_parameters": True},
```

Corrected security_admin.py SHA256:
`33767a621ed614869760bcbe0da7cd6bdcab889a2629f3da484201292287a6d5`.
This is a new reviewed-source candidate, not a claim that the old hash matches.
The option suppresses only empty parameter mappings for literal execution;
SQLAlchemy queries with actual bound parameters keep their bindings. No guard,
target identifier, role privilege, frozen migration or security SQL was changed.
Policy SQL SHA256 remains `6e5f7b2db49a75588a729182013af65909d9bcb9b048a77ee4836e2bf20dd649`;
verifier remains `4dfb5906065e7febc98429a5f35d263a9a98baaa4f9be3c2adc72df4f905e4aa`;
frozen revision remains `b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c`.

### Focused regression evidence before deployment

New `backend/tests/test_security_transport.py` exercises the actual installed
SQLAlchemy PostgreSQL dialect dispatch into the installed psycopg query converter,
using a replaced DBAPI cursor and no server. It proves literal percent SQL has no
empty mapping, named adversarial text is retained as a bound `$1` value rather
than interpolated SQL, the old empty mapping reproduces the original placeholder
failure, and the full security-script bytes reach conversion unchanged without
sending its DDL/DCL to PostgreSQL. It intentionally uses a private psycopg converter
under the existing exact dependency pin. Existing preflight tests additionally
assert that the production engine factory enables the option.

Before the fix, the new engine-wiring assertion failed in four cases (27 passed,
4 failed, exit 1). Formatting, typing and fake-connection error-state issues in the
new test were corrected during test development. Final pre-deployment command:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 make backend-lint backend-typecheck backend-test
```

Exit 0: Ruff check/format **28 files**, strict mypy **24 source files**, pytest
**65 passed / 82 skipped / one existing Starlette deprecation warning**. No failing
iteration is represented as a pass. The skipped 36 M1.3 and 46 M1.4 runtime tests
remain unexecuted.

A separate live bootstrap-admin **READ ONLY** Python probe exited 0. It constructed
the same fixed engine option, called identity for cluster 7705524319955709990 and
empty_target successfully, evaluated a literal-percent SELECT, round-tripped a
named-bound adversarial value unchanged, and verified an incorrect cluster raises
MigrationSafetyError. No schema/policy or credentials were created by this probe.
Independent fix review and fresh deployment preflight follow before any mutation.


### Independent fix review and repeated preflight

Before mutation, reviewer independently checked the exact one-line production
change, new hash and unchanged SQL/frozen revision/environment. It inspected the
installed SQLAlchemy empty-versus-nonempty dispatch and ran the two focused test
modules with database flags disabled: **32 passed, exit 0**. Verdict: fix PASS,
no material findings. The corrected hash above was documented before deployment.

Repeated selected Docker inspection exited 0: healthy, sole published binding
127.0.0.1:5432. `backend/.venv/bin/python /tmp/nexus-m14-stage-check.py preflight`
exited 0 using READ ONLY transactions: PostgreSQL exactly
`16.15 (Debian 16.15-1.pgdg12+2)`, cluster `7705524319955709990`, fresh empty target,
three role names absent, protected database marker/ACL/owner state unchanged,
exact M1.3 revision/relations/owners/ACLs/zero-row baseline unchanged, no runtime
credential file. The source/hash assertion also exited 0 before mutation. No
precondition was relaxed or bypassed.

### Actual committed deployment commands and fingerprint

**Phase F.1 — executed once, exit 0:**

```sh
backend/.venv/bin/python -m nexus.persistence.security_admin initial-apply --database nexus_ai --expected-cluster-id 7705524319955709990 --env-file infra/.env --execute
```

Observed output:

```text
Initial frozen schema SHA256: 8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6
Deployment command completed; run separate read-only check before activation.
```

The actual fingerprint is
**`8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6`**.
The command completed its transaction successfully; this value was not invented
or substituted. `backend/.venv/bin/python /tmp/nexus-m14-stage-check.py schema --fingerprint 8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6`
then exited 0 in READ ONLY mode, checking initial metadata, exact revision and
fingerprint plus M1.2/M1.3 preservation. Only after that success did security run.

**Phase F.4 — executed once, exit 0:**

```sh
APPROVED_INITIAL_SCHEMA_SHA256=8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6 backend/.venv/bin/python -m nexus.persistence.security_admin apply --database nexus_ai --expected-cluster-id 7705524319955709990 --expected-schema-sha256 8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6 --env-file infra/.env --execute
```

Observed `Deployment command completed; run separate read-only check before activation.`
The fingerprint argument is the literal captured output above; the environment
assignment is also recorded exactly as executed. Unchanged reviewed SQL ran as its
single administrator-owned transaction. No DDL command was repeated.

**Phase F.5 — executed once, exit 1:**

```sh
backend/.venv/bin/python -m nexus.persistence.security_admin check --database nexus_ai --expected-cluster-id 7705524319955709990 --env-file infra/.env
```

Observed `FAILED: sensitive database/file details suppressed; inspect state read-only.`
The subsequent parent final READ ONLY stage-check also exited 1 at the same
verifier query. **Deployment stopped at this verification failure after committed
changes.** No role/grant/ownership reset, DDL rerun, policy change or automatic undo
was attempted. The newly discovered issue is outside the authorized transport fix.

### Read-only diagnosis and actual committed state

A READ ONLY diagnostic invocation of the verifier captured SQLSTATE **22023**,
primary message **`ACL arrays must be one-dimensional`** (diagnostic command
exit 0). The prepared query uses `aclexplode(coalesce(..., '{}'::aclitem[]))` on
null relation/column ACLs. PostgreSQL's empty fallback array has no dimensions and
aclexplode rejects it. Index relations have null ACLs, and many columns do too.
This is a verifier defect; the prepared checker has **not passed**.

`backend/.venv/bin/python /tmp/nexus-m14-stage-check.py inspect` exited 0 after
the stop, capturing actual catalog observations without invoking the broken
verifier. Independent reviewer also ran this preservation inspection successfully.
These temporary inspection scripts use READ ONLY transactions and print only
selected non-secret catalogs; no role password or password hash was printed.

Observed database: nexus_ai, bootstrap/database owner postgres, PostgreSQL
16.15 on **aarch64**, cluster 7705524319955709990. Revision is exactly
0001_initial_schema. Four app tables plus alembic_version exist; 22 total public
relations include 13 indexes, one identity sequence and the three views. All four
application table row counts remain **zero**.

| Role | LOGIN / password | Elevated attributes / membership | Observed target capability |
| --- | --- | --- | --- |
| nexus_owner | NOLOGIN; password absent | SUPERUSER/CREATEDB/CREATEROLE/INHERIT/REPLICATION/BYPASSRLS all false; no memberships | Owns public schema, designated tables/version/sequence/views and their indexes; controlled owner only. |
| nexus_app | NOLOGIN; password absent | Same six attributes false; no memberships | CONNECT, schema USAGE, INSERT on 11 audit writer columns excluding id; no table-level INSERT/SELECT, no RETURNING read right, no sequence or DDL privileges. |
| nexus_tool | NOLOGIN; password absent | Same six attributes false; no memberships | CONNECT, schema USAGE, SELECT only on three approved views; no business/audit/version table access, sequence or DDL privileges. |

The password observation queried only `rolpassword IS NULL`, never the value or
hash. No runtime secret file exists. Public schema ACL is
`{nexus_owner=UC/nexus_owner,nexus_app=U/nexus_owner,nexus_tool=U/nexus_owner}`.
Target database ACL is
`{postgres=CTc/postgres,nexus_owner=c/postgres,nexus_app=c/postgres,nexus_tool=c/postgres}`.
PUBLIC has no target database/schema/object/column grant. Owner table ACLs grant
only the owner; the three view ACLs additionally grant nexus_tool SELECT. Audit
column ACLs grant nexus_app INSERT on request_id, event_type, actor_id, tool_name,
args_hash, decision, row_count, latency_ms, model, error_code, created_at. There is
no id column grant. Identity sequence ACL is owner-only.

Default ACL catalog has one explicit row: creator nexus_owner, namespace 0,
object type f, ACL `{nexus_owner=X/nexus_owner}`. This removes future PUBLIC
function EXECUTE for that creating role within this database. No future runtime
table/sequence grants exist; ordinary owner-only defaults apply. Runtime settings
both contain `search_path=pg_catalog, public`. Actual login behavior is untested.

Actual pg_get_viewdef output (whitespace normalized here, qualifiers are not
fabricated) with owner nexus_owner and `security_invoker=false` for each:

```sql
SELECT id, name, email FROM customers;
SELECT id, customer_id, status, created_at, expected_delivery_at FROM orders;
SELECT id, order_id, event_type, occurred_at FROM shipment_events;
```

These correspond respectively to v_customers, v_orders, v_shipment_events. The
creation SQL uses schema-qualified public source names, and the views remain
unfiltered projections. They expose customer email/all rows and provide no tenant
isolation. Owner/superuser can alter audit; runtime append-only behavior awaits
separately approved real authenticated tests. Retention remains an M5 gate.

### Independent final read-only review

Final reviewer verdict: **deployment PARTIAL, overall M1.4 PARTIAL**. Findings:

- **High**, verify_security.sql lines 72/77: empty ACL-array fallback raises
  SQLSTATE 22023 and prevents the prepared verifier from completing.
- **Medium**, verify_security.sql line 105: textual view comparison expects
  table-qualified columns, while PostgreSQL deparses valid single-table views
  with unqualified columns. This is a false-negative comparison, not a changed
  view projection.

For diagnosis only, the reviewer ran a READ ONLY, in-memory variant of the SELECT
without the two empty-array coalesces; no source was edited and no DDL/DCL/DML was
executed. It returned **21 true assertions and one false assertion**, the textual
view comparison. Effective table/column rights and grant options, sequence denial,
PUBLIC revokes, memberships, ownership, defaults and search-path settings were
independently observed as expected. It separately confirmed exactly three roles,
all NOLOGIN and password absent. **This diagnostic result is not a PASS of the
prepared checker and does not override the deployment stop.** No excess privilege
was identified by read-only inspection; authenticated runtime behavior is untested.

The reviewer independently verified preserved M1.2/M1.3 state, zero app rows,
absent runtime file and unchanged policy/frozen-source hashes. An initial restricted
TCP probe was sandbox-denied; read-only checks then ran successfully using the
previously approved broader local access. No new scope or system action occurred.

### Final regression evidence

The final full regression command exited 0:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 make backend-lint backend-typecheck backend-test frontend-lint frontend-typecheck frontend-test frontend-build NEXT_BUILD_FLAGS=--webpack
```

Ruff/format PASS (28 files), strict mypy PASS (24 source files), pytest
**65 passed / 82 skipped / one existing deprecation warning**. Frontend ESLint,
route generation/TypeScript, Vitest **one test**, and Next.js 16.4.5 Webpack
production build all PASS. Separate `(cd backend && .venv/bin/mypy --strict security/migrations/env.py)`
exited 0, one file. No new dependency was installed to suppress the warning.
`git check-ignore infra/.env infra/.env.runtime backend/.venv frontend/node_modules frontend/.next`
exited 0 for all listed paths. Both ADRs still show Proposed.

### #013 exit criteria and remaining gates

| Criterion | Verdict | Actual evidence |
| --- | --- | --- |
| Narrow transport correction / bound-parameter preservation | PASS | One production line, new recorded hash, installed-dialect/psycopg tests and live READ ONLY probes. |
| Independent fix review before mutation | PASS | 32 focused tests independently passed; no guard/policy changes. |
| Repeated exact #012 preflight | PASS | Corrected guard, version/cluster/binding, empty target/absent roles and preservation checks passed. |
| Frozen initial schema / actual fingerprint | PASS | One committed application and separate READ ONLY metadata/fingerprint verification. |
| Three disabled roles / ownership / views / ACL application | PASS for applied state | One committed reviewed transaction; observed objects/ACLs and all three NOLOGIN/password-absent. |
| Prepared read-only security-policy checker | FAIL | Exit 1; 22023 empty ACL-array error; subsequent diagnosis also identifies view-text false negative. |
| Independent final state review | PARTIAL | Expected effective catalog policy observed; two verifier defects unresolved; no prepared-check PASS. |
| Safe backend/frontend regressions | PASS | Executed commands above. |
| M1.2/M1.3 preservation | PASS | Marker/ACL/owner and exact M1.3 schema/revision/zero-row baseline unchanged after deployment. |
| Credentials / LOGIN / authenticated tests | NOT AUTHORIZED / unexecuted | Three NOLOGIN roles, password absence and runtime file absence verified. |

**Deployment-stage verdict: PARTIAL. Overall M1.4: PARTIAL.** A separately reviewed
read-only verifier correction and successful checker run are required for deployment
signoff. This stage does not authorize fixing that new issue or replaying committed
DDL. Credentials, scope acceptance/isolation, LOGIN activation and authenticated
permission tests remain separate owner gates. Do not use empty-target initial-apply
or role-creation apply again on deployed state. No resets, downgrades, seed data,
infrastructure lifecycle changes, MCP/LangGraph/Ollama work, commits or pushes
occurred. Stop after this stage; M1.5 has not started.

Final source/secret/Git comparison exited 0: all 87 original tracked files retained,
only seven intended tracked files modified (one production transport line, existing
test assertion, verification report and four status/runbook documents), plus new
backend/tests/test_security_transport.py. Frozen migration, both SQL assets,
original M1.3 guards/models, dependency manifests/locks, infrastructure, protected
OpenCode files and prior milestone reports remain byte-identical to the baseline.
The corrected production SHA256 is unchanged after review. No staged files or new
commit; HEAD remains 0e3536f. Existing infra/.env remains mode0600 and ignored;
infra/.env.runtime is absent. A local Markdown file-target check passed 54 links
(anchor fragments not checked). `git diff --check` passed. Status documentation
now distinguishes committed objects from failed verifier signoff and unexecuted
credential/runtime gates; no prepared-check or milestone-completion claim was added.

## Read-only verifier correction #014 — deployment verification PASS (2026-11-08)

Scope is verifier SQL/tests/documentation and SELECT-only database checks. The
initial schema and security policy already committed under #013 and were **not
replayed**. At entry, HEAD remained 0e3536f with the known seven tracked #013
changes and new transport test; the pre-edit snapshot covers 88 existing files.
No unexpected source changes were found. Production Python remains at corrected
hash 33767a621ed614869760bcbe0da7cd6bdcab889a2629f3da484201292287a6d5.

### Exact correction and hashes

Old verify_security.sql SHA256:
`4dfb5906065e7febc98429a5f35d263a9a98baaa4f9be3c2adc72df4f905e4aa`.
New verifier candidate SHA256:
`65bf9986221d4350b43cb108fc87faf821f3c14e080e05a8df9beb0688695109`.

The ACL correction unnests each normalized ACL and calls aclexplode on a
one-element array. NULL object ACLs use the correct acldefault category: database,
schema, table/view, sequence or column. Explicit empty arrays stay empty rather
than becoming defaults. Indexes have no independent grantable ACL; table and
sequence ACLs are checked by their actual object kind. Column ACL expansion is
separate from effective table/column privilege checks. No missing/null ACL is used
as proof of denial: the original has_*_privilege matrices, PUBLIC checks, grant
options and memberships remain. Database/schema/default-function ACL expansion
also handles explicit empty arrays without exceptions. NULL column ACLs have no
separate entries, but whole-table privileges may still supply column rights;
read-only fixtures verify that distinction.

The view comparison now verifies a **closed SELECT-projection grammar** using
complete token arrays, together with catalog identities and types. It accepts the
approved plain column references (unqualified, table-qualified or public-qualified)
and one expected source, tolerating ordinary whitespace/case deparsing. It never
strips qualification or silently ignores punctuation. Unsupported aliases,
expressions, extra columns, joins, filters, DISTINCT, sorting/limits, comments and
extra statements fail. This is a narrow grammar whitelist, not a general-purpose
SQL semantic parser or regex substring match. Restricting accepted syntax is
intentional: arbitrary equivalent SQL is not part of the approved contract.

Catalog checks additionally require exactly three matching views, exact output
names/order/format_type results, public base-table source OIDs through pg_rewrite /
pg_depend, nexus_owner ownership and exactly security_invoker=false. Every per-view
result is coalesced false before bool_and, so missing/NULL metadata cannot be
ignored. A SELECT-only NULL-options fixture caught that aggregation case during
test development; it was corrected before review. Original assertion names and
privilege checks were retained; no assertion was suppressed.

apply_security.sql remains byte-identical (SHA256
6e5f7b2db49a75588a729182013af65909d9bcb9b048a77ee4836e2bf20dd649), as does frozen
0001 (b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c).
No Python deployment logic, role, view, ACL, sequence, row or credential changed.

### Focused tests before source review

New backend/tests/test_security_verifier.py contains pure failed-assertion
propagation tests and separately opted-in read-only catalog fixtures. The fixture
connection is fixed to local nexus_ai and the approved cluster; it executes SET
TRANSACTION READ ONLY before inspection. Catalog-shaped CTEs, jsonb_populate_record
and synthetic ACL array values simulate negatives through SELECT, without creating
objects or changing real ACLs. View definition strings are tokenized as data and
never executed. Real has_*_privilege calls remain administrator catalog questions,
not authenticated runtime permission tests.

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 backend/.venv/bin/python -m pytest backend/tests/test_security_verifier.py -q --tb=short -x
```

Final focused result: **62 passed, exit 0**. This includes 57 SELECT-only cases and
five pure failed-assertion cases. Coverage includes NULL/empty/default/explicit ACLs,
PUBLIC exposure, INSERT grant options, unexpected role capabilities, inherited
column rights, audit column INSERT, sequence denial, global function defaults,
valid deparsing and negative view order/type/name/source-OID/structure/owner/options.
Earlier formatting and NULL-options fixture failures were corrected; they are not
reported as passes. No coverage percentage was measured.

Read-only baseline inspection exited 0 and captured the same deployed catalog,
M1.2 marker/ACL/owner and exact M1.3 revision/relations/owners/ACLs/zero rows as #013.
Runtime credential file remained absent. Source review, live official verification
and final regression evidence follow; no official PASS is claimed at this point.


### Independent source review before official verification

Reviewer source verdict: **PASS, no material findings**. It independently checked
the exact SQL diff and unchanged deployment/frozen hashes, NULL/default/empty ACL
semantics, effective privilege matrices, grant options, memberships, closed view
grammar and catalog type/OID/owner/options checks. It independently executed the
focused suite: **62 passed, exit 0** with approved local read access. An initial
restricted run could not connect through the sandbox (57 fixture setup errors,
five pure cases passed); the authorized-access rerun passed. No failing restricted
attempt is represented as a successful database check. The reviewed verifier hash
remained 65bf9986221d4350b43cb108fc87faf821f3c14e080e05a8df9beb0688695109.

### Reconfirmed identity, state and official checker

Read-only selected Docker inspection exited 0: healthy, only 127.0.0.1:5432
published. `backend/.venv/bin/python /tmp/nexus-m14-014-readonly.py inspect` exited 0
in READ ONLY transactions, confirming:

- Exact target nexus_ai, PostgreSQL 16.15, cluster 7705524319955709990.
- Actual schema fingerprint still
  `8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6`.
- Three designated roles, all NOLOGIN with password absence checked only as a
  boolean; no membership edges or extra effective grants.
- Four empty app tables, revision 0001_initial_schema, three unchanged governed
  views, unchanged ownership/ACLs/defaults/settings.
- Exact captured deployed catalog equal to #014-before snapshot; no changes to
  M1.2 marker/ACL/owner or exact M1.3 schema/revision/owners/ACLs/zero-row baseline.
- No infra/.env.runtime file. No passwords or hashes were printed.

After source review and these preconditions passed, the exact official command:

```sh
backend/.venv/bin/python -m nexus.persistence.security_admin check --database nexus_ai --expected-cluster-id 7705524319955709990 --env-file infra/.env
```

**Exit 0**, actual output:

```text
database_owner_unchanged: PASS
designated_object_ownership: PASS
exact_effective_column_privileges: PASS
exact_effective_table_privileges: PASS
global_creator_function_default_revoked: PASS
no_memberships_in_either_direction: PASS
no_public_functions: PASS
no_row_isolation_claim: PASS
no_sequence_privileges: PASS
owner_cannot_login: PASS
owner_rights_exact_views: PASS
public_database_revoked: PASS
public_relation_and_column_revoked: PASS
public_relation_count: PASS
public_schema_revoked: PASS
runtime_database_scope: PASS
runtime_login_search_paths: PASS
runtime_schema_scope: PASS
schema_owner: PASS
server_major_16: PASS
target_database: PASS
three_safe_roles: PASS
```

All original **22 assertion names** passed; none was removed or suppressed. All
three roles' NOLOGIN/password absence were also verified by separate catalog
queries, rather than incorrectly attributing that phase-specific check solely to
the owner-only login assertion. Runtime authenticated behavior is still untested.

### Final safe regressions

Exact final command, using installed executables and only catalog-read opt-in:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=1 make backend-lint backend-typecheck backend-test frontend-lint frontend-typecheck frontend-test frontend-build NEXT_BUILD_FLAGS=--webpack
```

**Exit 0.** Ruff check/format PASS (29 files); strict mypy PASS (25 source files);
pytest **127 passed, 82 skipped**, one unchanged Starlette/httpx deprecation warning.
The executed tests include 57 read-only verifier cases and 70 pure/safe tests;
the skipped 36 M1.3 database and 46 M1.4 authenticated/runtime tests were not run.
Frontend ESLint, route generation/TypeScript, one Vitest test, and Next.js 16.4.5
Webpack production build all PASS. Separate
`(cd backend && .venv/bin/mypy --strict security/migrations/env.py)` exited 0.
No new dependency was installed or suggested as a completed warning fix.

Default discovery with NEXUS_M14_ALLOW_VERIFIER_READS=0 also passed: **70 passed,
139 skipped**, exit 0, demonstrating that the 57 read-only fixture cases skip
before credential loading unless explicitly enabled. This is distinct from the
final opted-in run and is not counted as extra runtime test execution.

### Independent final deployed-policy review

Final independent verdict: **M1.4 deployment verification PASS; M1.4 overall
PARTIAL**, no material findings. The reviewer independently reran the official
checker: exit 0, all 22 PASS. It also authored and executed a separate READ ONLY
inspection (SELECT-only, exit 0) covering every runtime role/table privilege and
grant option, every column privilege and grant option, sequence USAGE/SELECT/UPDATE
denial, exact actual view projections/output names/order/types, owner/options and
source OID dependencies. These were not merely checks of role names or copied
parent result claims.

Independent preservation inspection exited 0: same version/cluster/fingerprint,
unchanged deployed catalog compared with the before snapshot, exact M1.3 state,
M1.2 marker/owner/ACL, three NOLOGIN/password-absent roles, no memberships, four
empty app tables and absent runtime file. Deployment SQL/frozen migration remained
unchanged. No database write, role switch, runtime login or source edit occurred
in either review phase.

### #014 final verdict and remaining boundaries

| Gate | Result | Evidence |
| --- | --- | --- |
| NULL/default/empty ACL interpretation and PUBLIC/role/column/grant-option checks | PASS | Production SELECT logic, negative fixtures and effective privilege matrices. |
| Exact view projection/order/types/source/owner/options/structure | PASS | Closed grammar, dependency OIDs/catalog types and positive/negative fixtures. |
| Independent source review / new verifier hash | PASS | Reviewed 65bf9986221d4350b43cb108fc87faf821f3c14e080e05a8df9beb0688695109. |
| Corrected official security checker | PASS | Exit 0, all 22 named assertions. |
| Independent read-only deployed-policy review | PASS | Separate effective privilege/view/catalog inspection and official rerun. |
| Full safe backend/frontend regressions | PASS | 127 passed, 82 intentional skips; lint/types/frontend build passed. |
| Database/fingerprint/M1.2/M1.3 preservation | PASS | Exact captured state comparisons, zero app rows, no membership or grant changes. |
| Runtime credentials, LOGIN and authenticated permission tests | NOT AUTHORIZED / unexecuted | No password generation or runtime file; all three roles NOLOGIN. |

**M1.4 deployment verification PASS. M1.4 overall PARTIAL.** Overall completion
still requires separate owner approval for secure runtime credentials, the explicit
cross-database PUBLIC-access scope decision or isolation plan, LOGIN activation,
and actual authenticated positive/negative permission tests. Views still expose
all rows/customer email; they are not tenant isolation. Owner/superuser limitations
and the M5 retention policy gate remain. Catalog PASS does not substitute for runtime
behavior tests.

The already-committed initial/schema policy transactions must never be replayed.
No initial-apply/security apply, DDL/DCL/DML, role/ACL/credential changes, reset,
downgrade, synthetic data, dependency installation, infrastructure lifecycle action,
MCP/LangGraph/Ollama implementation, OpenCode configuration edit, Git commit/push or
M1.5 work occurred in #014. Both ADRs remain Proposed. Stop after this correction
and read-only verification.

Final source/Git/secret verification exited 0: all 88 pre-existing files retained;
only the verifier SQL and six intended status/runbook/evidence documents changed
relative to #014 entry, plus the new focused verifier test. Prior #013 Python/test
changes and transport test were preserved without further edits. Deployment SQL,
frozen migration, production Python, locks, infrastructure and protected OpenCode
configuration remain unchanged. New verifier hash still matches independent review.
HEAD remains 0e3536f; no staged files, commit or push. Git credential-exclusion
checks passed; infra/.env remains mode0600 and infra/.env.runtime absent. Both ADRs
remain Proposed. `git diff --check` passed; 54 local Markdown file targets exist
(anchor fragments not validated by that check). No unintended source/Git changes
were found. Final database preservation is independently verified above.

## Runtime activation #015 — M1.4 PASS (2026-11-08)

**Pre-approval historical state:** M1.4 was PARTIAL; read-only precheck PASS, with
activation/tests blocked until distinct approvals. Both approvals and completed
execution are recorded below. The attached #015 text
is a proposed plan, not authorization to generate passwords, create the runtime
file, enable LOGIN or execute authenticated permission probes. Nothing in earlier
#012/#013 deployment or #014 read-only approval grants those actions.

### Read-only preparation and observed baseline

Reviewed AGENTS, Architecture/Roadmap, this report, security runbooks, credential
provisioner and runtime-test source. A fresh source snapshot covers 89 existing
files; HEAD remains 0e3536f with the previously documented uncommitted #013/#014
work. No application, provisioning, test or protected configuration source was
changed in this preparation stage.

Executed read-only checks:

| Command / inspection | Exit / observed result |
| --- | --- |
| Selected Docker health and port inspect | 0; healthy, only 127.0.0.1:5432 published. No lifecycle action. |
| `backend/.venv/bin/python /tmp/nexus-m14-014-readonly.py inspect` | 0; PostgreSQL16.15, approved cluster/fingerprint, exact deployed catalog unchanged, three NOLOGIN/password-absent roles, four empty app tables and preserved M1.2/M1.3 state. |
| `backend/.venv/bin/python -m nexus.persistence.security_admin check --database nexus_ai --expected-cluster-id 7705524319955709990 --env-file infra/.env` | 0; all 22 official assertions PASS again. |
| Git/file metadata precheck | 0; infra/.env mode0600, both credential paths ignored and untracked, infra/.env.runtime absent. No file content printed. |
| READ ONLY HBA/settings/extensions/session/sequence SELECT inspection | 0; details below. |

Target remains nexus_ai on cluster 7705524319955709990, schema fingerprint
8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6.
All three designated roles have no passwords; no runtime role sessions exist.
M1.2 marker/ACL/owner and exact M1.3 schema/revision/owners/ACLs/zero-row baseline
remain unchanged. No new grants or membership edges were observed.

Selected authentication/logging suitability facts: current password_encryption is
scram-sha-256; all TCP host rules shown by pg_hba_file_rules use scram-sha-256,
including the rule covering the observed Docker-bridge client. Unix-socket local
rules retain trust. No HBA parse errors were returned. Only plpgsql is installed;
shared/session/local preload library settings are empty. All 13 logging/encryption
controls used by the future provisioner exist with user/superuser contexts. The
provisioner would suppress statement/duration/sampling/error/debug/parameter logging
before password SQL, but this suppression/provisioning was **not executed**. Default
settings alone are not claimed to prevent secret logging. No password or verifier
value was selected or printed; role password checks returned only absence booleans.

Audit identity sequence baseline: **last_value=1, is_called=false**. These are
non-secret observations; no nextval or setval was invoked. A successful future
identity INSERT may change is_called to true while last_value remains 1. Therefore
future reporting must compare both fields, not infer zero consumption from an
unchanged numeric value. Sequence effects survive transaction rollback; no reset
or guessed advancement count is permitted.

### Scope decision presented before explicit acceptance

- **Within nexus_ai:** explicit CONNECT/schema USAGE, tool SELECT on the three
  governed views, app INSERT on documented audit writer columns; no runtime DDL,
  direct sequence access, base-table reads or audit mutation. These grants do not
  determine whether another database permits a connection.
- **Other cluster databases:** roles are cluster-wide and untouched databases may
  retain PUBLIC CONNECT **and TEMP**. Target database ACLs cannot negate those
  PUBLIC grants elsewhere. This is not cluster-wide connection/DDL isolation.
  No other-database ACL or pg_hba.conf modification is proposed under #015.
- **Host authentication:** HBA determines authentication after the chosen route;
  published TCP is localhost-only and inspected TCP rules use SCRAM. Existing
  container-local Unix-socket trust is a separate trusted-local-administrator
  boundary. A password does not itself restrict which databases may be reached.
- **Application data exposure:** views expose all their rows and include customer
  email. They do not enforce tenant isolation or natural-language/log masking.
  Owner/superuser privileges are outside runtime append-only guarantees.

At the pre-approval boundary, acceptance was pending; it was subsequently given
in the explicit scope A reply below. Silence, a checked
CLI flag, passing catalog assertions or approval of only test execution does not
constitute owner acceptance.

### Independent pre-approval source assessment

A read-only reviewer inspected provisioning, failure recovery and runtime probes.
This is a preparation assessment, **not Phase E runtime acceptance**; no actual
runtime authentication or permission test was performed.

Material items to correct/review before activation:

1. **High — runtime_credentials.py disabled_policy:** it checks disabled login
   and existing sessions, but does not itself reject pre-existing passwords.
   Present read-only state is safe, yet later drift could cause forbidden
   credential rotation. Proposed narrow guard: require exactly three designated
   roles and boolean-only password absence for all three, retaining NOLOGIN checks,
   before any generation/file creation. Never print values or password hashes.
2. **High — TESTING.md runtime command:** it lacks fail-fast execution. Future
   invocation must use `-x` (stop on first failure/error) so an unexpectedly allowed
   operation cannot be followed by more probes.
3. **Medium — test_security_runtime.py tool cases:** explicit tool TRUNCATE denial
   is missing. Add a rollback-scoped `TRUNCATE public.shipment_events` denial case
   requiring SQLSTATE42501; do not accept a different constraint/syntax failure.
4. **Coverage clarification:** current authenticated app business-write coverage
   includes customer INSERT, while UPDATE/DELETE are only catalog-checked. Include
   representative rollback-scoped business UPDATE/DELETE denial probes to meet
   #015 explicitly, retaining the complete catalog privilege matrix.

No fixes were applied because this stage is read-only preparation. The proposed
approval package includes these bounded source/test/runbook hardening changes,
pure tests and independent review before credential generation; a fresh live
precheck must still pass. No schema/role/grant changes are needed for the fixes.

Existing positive controls were reviewed: independent cryptographic generation,
exclusive O_CREAT|O_EXCL|O_NOFOLLOW mode0600 storage and Git-ignore check, fixed
runtime file/target, generic secret-free errors, no owner credential, SCRAM
password setting and one transaction for both runtime PASSWORD/LOGIN changes.
The file is outside that transaction. Failure must retain any created file and
inspect roles read-only. A lost commit acknowledgement is uncertain: never
assume rollback, regenerate/overwrite, rotate or blindly retry. NOLOGIN does not
terminate established sessions. Any termination or repair needs separate approval.
Trusted administrators, external monitoring and process memory remain residual
secret-access boundaries; no absolute invisibility claim is made.

### Approval package presented before execution — historical proposal

**Approval A — hardening plus credentials/activation and scope acceptance:**
review the four bounded preparation corrections above, repeat all prechecks,
exclusively create ignored mode0600 infra/.env.runtime, generate two independent
runtime passwords with SCRAM storage, enable LOGIN for exactly nexus_app and
nexus_tool, keep nexus_owner NOLOGIN/passwordless, and explicitly accept the
nexus_ai-only security boundary including untouched PUBLIC CONNECT/TEMP elsewhere.
No rotation, grants, memberships, HBA or other-database ACL changes are included.
After hardening/review and only if all fresh preconditions pass:

```sh
backend/.venv/bin/python -m nexus.persistence.runtime_credentials provision --database nexus_ai --expected-cluster-id 7705524319955709990 --env-file infra/.env --runtime-env-file infra/.env.runtime --acknowledge-target-scope --execute
```

**Separate approval B — authenticated permission tests:** only after approved,
successful activation, run real app/tool positive and negative probes under
rollback-scoped transactions. Explicit approval must include nontransactional
identity/nextval advancement if a probe is unexpectedly authorized. No destructive
setval, sequence reset or automatic policy alteration is included. Proposed exact
fail-fast invocation after the documented test coverage is corrected:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 \
NEXUS_M14_ALLOW_DB_TESTS=1 NEXUS_M14_ACK_TARGET_SCOPE=1 \
NEXUS_M14_DATABASE=nexus_ai \
NEXUS_M14_EXPECTED_CLUSTER_ID=7705524319955709990 \
NEXUS_M14_ADMIN_ENV_FILE="$PWD/infra/.env" \
NEXUS_M14_RUNTIME_ENV_FILE="$PWD/infra/.env.runtime" \
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 backend/.venv/bin/python -m pytest backend/tests/test_security_runtime.py -q -x
```

Future sequence baseline must be recaptured immediately before execution and
compared afterward. An unexpected success/failure stops the fail-fast run; inspect
and report, never GRANT/REVOKE, reset or replay deployment to make tests pass.
Only after actual approved tests, preservation/regression checks and independent
runtime review pass may M1.4 be reported PASS.

### Pre-approval #015 outcome — historical

Read-only database precheck PASS. Pre-approval source findings remain documented,
not fixed or bypassed. Credential activation and authenticated runtime tests are
**BLOCKED awaiting separate explicit approvals A and B**. No credentials, runtime
file, LOGIN, runtime test, data/sequence mutation, deployment replay, dependency,
service lifecycle action, protected configuration edit, Git commit/push or M1.5
work occurred. Overall M1.4 remains PARTIAL. Stop after preparation and request
approval; earlier source/deployment verification PASS remains valid.


### Explicit owner approval and hardening continuation

After the read-only preparation above, the owner separately answered:

- Scope A: **Approve A: hardening and activation**. This authorizes the documented
  bounded guard/test fixes and review, fresh prechecks, exclusive ignored mode0600
  runtime file, two independent SCRAM credentials, LOGIN for only app/tool and
  acceptance of target-scoped security including untouched PUBLIC CONNECT/TEMP.
- Scope B: **Approve B: tests and sequence side effects**. This separately authorizes
  the fail-fast authenticated rollback-scoped probes after successful activation,
  acknowledging identity advancement that survives rollback.

These are explicit approvals, not inferred from the proposal or CLI flags. Owner
remains NOLOGIN/passwordless. No extra grants, roles, HBA/other-database ACL changes,
rotation, deployment replay, commits or M1.5 are authorized. Earlier approval-pending
paragraphs record the pre-approval boundary; the continuation is governed by these
answers and conditional source review/fresh precheck.

Applied narrow source hardening: disabled_policy now requires exactly three designated
roles and boolean-only password absence with NOLOGIN for all three before generation;
False/NULL fails closed and refuses rotation. Added tool TRUNCATE and app business
UPDATE/DELETE denial cases; login checks compare both session_user and current_user.
The documented command uses -x. Added pure tests for drift/NULL refusal before random
generation or file access, fresh-state acceptance and refusal of unreviewed logging
hooks. No real secret was generated by these tests. Source review and activation
results follow; no credential activation or runtime-test PASS is claimed yet.


### Pre-activation hardening checks and independent review

The hardening command with all database/runtime gates disabled exited 0: Ruff
check/format (29 files), strict mypy (25 files), pytest **74 passed / 142 skipped**,
one existing Starlette warning. An initial test-import typing issue was corrected
before this clean run; no secret generation or real connection occurred in the
pure guard tests. Independent source review then returned **PASS**, resolving all
three material preparation findings plus the business-write coverage clarification.
The reviewer independently executed the pure credential tests: **10 passed**, exit 0.
A stale runtime-case count in TESTING.md was corrected from 46 to 49.

Fresh selected Docker health/binding inspection and the preserved-state READ ONLY
probe both exited 0. An actual READ ONLY invocation of disabled_policy and the
transaction-local suppress_secret_logging controls exited 0, verifying the new
password-absence guard and SCRAM/logging settings before any credential generation.
These session-local settings were not cluster or role configuration changes.
No precondition differed and no guard was bypassed.

### Actual credential activation — executed once

After the above checks and independent review, exact command:

```sh
backend/.venv/bin/python -m nexus.persistence.runtime_credentials provision --database nexus_ai --expected-cluster-id 7705524319955709990 --env-file infra/.env --runtime-env-file infra/.env.runtime --acknowledge-target-scope --execute
```

**Exit 0**, observed:

```text
Runtime credentials provisioned; run separately approved authenticated tests.
```

The file was exclusively created, mode0600, non-symlink and Git-ignored. Only
nexus_app/nexus_tool received independent generated passwords and LOGIN, in one
transaction. SCRAM storage was verified by boolean-only catalog checks, never by
printing a password, salt, verifier or secret hash. nexus_owner remains NOLOGIN
and passwordless. No grants, memberships, search-path settings, schema, views,
HBA or other-database ACLs changed. Existing bootstrap credentials were not rewritten.
Provisioning was not repeated and no credential was overwritten or rotated.

Post-activation `backend/.venv/bin/python /tmp/nexus-m14-015-active-check.py inspect`
exited 0. It compared the previous verified catalog with exactly two allowed
changes per runtime role: LOGIN true and password absence false. All other role
attributes, schema fingerprint, object ownership, ACLs, defaults, views/settings,
M1.2/M1.3 state and zero row counts were identical. Three boolean password-state
checks confirmed SCRAM for app/tool and password absence for owner.

### Actual authenticated permission tests — executed once

Immediately before tests, read-only sequence state was **last_value=1,
is_called=false**. The non-secret catalog and sequence snapshots were retained.
The separately approved scope B exact invocation was:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=1 NEXUS_M14_ACK_TARGET_SCOPE=1 NEXUS_M14_DATABASE=nexus_ai NEXUS_M14_EXPECTED_CLUSTER_ID=7705524319955709990 NEXUS_M14_ADMIN_ENV_FILE="$PWD/infra/.env" NEXUS_M14_RUNTIME_ENV_FILE="$PWD/infra/.env.runtime" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 backend/.venv/bin/python -m pytest backend/tests/test_security_runtime.py -q -x
```

**Exit 0: 49 passed** (observed pytest duration 1.11s; this is not a performance
benchmark). There were **six positive cases**: three approved view reads, two real
login identity/search_path checks, and one approved audit INSERT with generated
identity and no RETURNING. **43 negative cases** returned SQLSTATE42501, covering
base/audit/version reads, view/business writes including tool TRUNCATE and app
UPDATE/DELETE, audit mutation/RETURNING/forced id, schema/TEMP/ownership operations,
role switching, membership/grant escalation and sequence reads/nextval.

The engines used the actual private runtime passwords and fixed runtime usernames
on local TCP. Both session_user and current_user matched the intended login;
there was no successful bootstrap SET ROLE impersonation. Correct login search_path
was observed. All elevated role attributes and unintended database/schema/sequence
rights remained denied in effective catalog checks. No unauthorized operation
succeeded; no assertion was suppressed, grant repaired, test rerun or DDL replayed.
The fail-fast option was active throughout the one mutating test run.

All test transactions rolled back. Read-only post-test catalog comparison exited
0: all four app tables remain **empty**, and roles/ACLs/memberships/views/defaults
and protected databases are identical to the immediate pre-test catalog.
Persistent audit sequence effect was exactly:

```text
Before: last_value=1, is_called=false
After:  last_value=1, is_called=true
```

The successful identity insert consumed value 1 even though its row rolled back;
looking only at last_value would hide that effect. It was explicitly approved and
recorded. No setval, sequence reset or additional advancement was performed.
Independent read-only review observed the same final state.

### Final official verification and safe regressions

Official checker rerun after the authenticated tests:

```sh
backend/.venv/bin/python -m nexus.persistence.security_admin check --database nexus_ai --expected-cluster-id 7705524319955709990 --env-file infra/.env
```

**Exit 0; all 22 assertions PASS**, with the same names/output listed in #014.
All three role attributes/ownership/default ACLs/view contracts and effective
runtime table/column/grant-option/sequence/database/schema boundaries are intact.

The final safe regression command intentionally disabled the mutating runtime
suite so it would not consume another identity value:

```sh
NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=1 make backend-lint backend-typecheck backend-test frontend-lint frontend-typecheck frontend-test frontend-build NEXT_BUILD_FLAGS=--webpack
```

**Exit 0.** Ruff check/format PASS (29 files), strict mypy PASS (25 source files),
pytest **131 passed / 85 skipped**, one existing Starlette/httpx warning. Those
85 skips comprise 36 protected M1.3 database cases and the 49 runtime cases already
executed separately once. The read-only verifier fixtures ran successfully; skips
are not claimed as fresh runtime passes. Frontend ESLint, route types/TypeScript,
Vitest one test and Next.js16.4.5 Webpack production build all PASS. Separate
`(cd backend && .venv/bin/mypy --strict security/migrations/env.py)` exited 0.
No dependencies were installed to suppress the warning.

### Independent final runtime/security review

Final reviewer verdict: **PASS, no material security findings**. With approved
local access the reviewer personally authenticated real app/tool passwords over
TCP, verified both login identities/search paths, read all three approved views
and observed eight independent base/audit SELECT denials with SQLSTATE42501. It
also verified all 22 official assertions, the frozen schema fingerprint, zero app
rows, owner NOLOGIN/password absence, two SCRAM-backed runtime LOGIN roles,
unchanged ownership/grants/memberships/views and matching TCP SCRAM HBA rules.

The reviewer compared exact before/after test catalogs and independently executed
preservation inspection for M1.2/M1.3. It reviewed the parent-observed once-only
49-case runtime execution and source; it did **not** repeat audit INSERT, DML/DDL,
nextval/setval or provisioning. The observed sequence stayed (1,true). An initial
restricted read-only connection was sandbox-denied before authentication; approved
local access resolved that transport restriction. It was not a security-test failure.

Credential privacy was checked in process: exact runtime password bytes were absent
from 89 tracked/unignored candidate source files. Recent PostgreSQL Docker logs
(last 20 minutes captured in memory) contained neither those passwords nor full
SCRAM verifier patterns. Raw logs, secrets and secret hashes were never printed.
This is a bounded review of candidate files/recent PostgreSQL logs, not a claim
about every OS log, memory image or trusted administrator. The runtime file is
ignored, untracked, non-symlink and mode0600. No credential leakage was found.

### #015 final verdict — M1.4 PASS

| Required gate | Result | Actual evidence |
| --- | --- | --- |
| Explicit activation/scope and separate test approvals | PASS | Owner's separate A and B replies recorded above; target-scoped PUBLIC CONNECT/TEMP limitation accepted. |
| Hardened source and pre-activation review | PASS | Password-drift refusal, fail-fast/coverage corrections, pure tests and independent review. |
| Secure two-role activation | PASS | One successful transaction; private exclusive file; two SCRAM LOGIN roles; owner unchanged. |
| Genuine runtime authentication and permission tests | PASS | 49 cases: six positive, 43 expected42501 denials; identities/search_paths verified. |
| Official security checker | PASS | Exit0, all22 assertions after actual tests. |
| Database/fingerprint/ACL/view/M1.2/M1.3 preservation | PASS | Exact comparisons; zero app rows; only approved role state and identity-sequence effect changed. |
| Full safe backend/frontend regressions | PASS | 131 passed / 85 intentional skips, lint/types/frontend production build passed. |
| Independent final review / bounded secret-leak checks | PASS | Real read-only auth/catalog checks and recent-log/source scan, no material findings. |

**M1.4 PASS.** The accepted scope remains a localhost, nexus_ai object/privilege
boundary, not cluster-wide isolation. Other databases may retain PUBLIC CONNECT/TEMP;
local Unix-socket trust, owner/superuser authority and all-row/email exposure remain
explicit boundaries. No HBA or cross-database ACL changes were made. Retention
policy remains an M5 responsibility; no full-product/MVP completion is claimed.

Credentials were created once and must not be printed, committed, overwritten or
rotated without new approval. Future state-changing test runs or broader isolation
changes need explicit approval. No initial/security apply replay, schema migration,
downgrade/reset/drop, seed data, extra roles/grants, dependency installation,
infrastructure lifecycle action, MCP/LangGraph/Ollama implementation, protected
OpenCode configuration change or Git commit/push occurred in #015. Both ADRs remain
Proposed. **Stop at the end of M1.4; M1.5 has not started.**

Final source/Git/secret verification exited 0: all 89 pre-existing files retained;
10 intended guard/test/documentation/example-comment files changed relative to
#015 preparation. No unexpected source was discarded. The example comment now
points to the private runtime file without copying credentials. All 22 protected
OpenCode/configuration files, deployment SQL, corrected verifier, frozen revision,
M1.3 guards/models, infrastructure and both locks remain unchanged. Both credential
files are owner-private mode0600, non-symlink, Git-ignored and untracked. No files
are staged; HEAD remains 0e3536f and no commit/push occurred. Both ADRs remain
Proposed. `git diff --check` passed; 54 local Markdown file targets exist (anchor
fragments not checked by that script). Source/status runbooks now report actual
activation and M1.4 PASS rather than pending credentials. No M1.5 work followed.
