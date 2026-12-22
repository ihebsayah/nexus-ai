# M2.1 — Contracts and Ports Verification

**Historical status:** PASS at initial M2.1 contract delivery. M2 as a whole
remains planned and is not verified.
This step adds pure contracts and offline tests; it does not implement database,
MCP, or FastAPI adapters.

**Follow-up:** #024 added `TimedPage`; #025 added the related overdue projection.
See [M2.1-R1](M2_1_R1_VERIFICATION.md) and
[M2.1-R2 verification](M2_1_R2_VERIFICATION.md). Both overdue contract gaps are
resolved and offline checks pass. The three R2 findings were authorized and
addressed in #026; see [M2.1-R3 verification](M2_1_R3_VERIFICATION.md) for
current full revalidation status. Historical status and evidence below remain
unchanged.

## Baseline and preservation

- Repository root: `/Users/ihebsayah/Documents/my portfolio/nexus-ai`.
- Starting `HEAD`: `9f9ea8ce740a8a4af886e5ef2d05a08e040c38a3`; it remained unchanged.
- The initial worktree was clean. `0e3536f` is an ancestor of the starting HEAD;
  the one intervening commit was `9f9ea8c Refactor code structure for improved
  readability and maintainability` (24 files, 4,221 insertions, 75 deletions).
- The frozen migration SHA-256 remains
  `b40e0c557e23f3484b817f44c7ea686bbf5d455e0a654ffee89a44ec0622124c`.
- Source-based diff review found the intervening commit added M1.5 seed/domain
  fixtures and verification, and hardened the security verifier. It left the
  frozen migration, security apply policy, Compose configuration, dependencies,
  ADR-0001/0002, and OpenCode configuration unchanged. No author attribution is
  inferred.
- `infra/.env` and `infra/.env.runtime` are Git-ignored and untracked. Their
  contents were not read. No database connection was made; database values in
  earlier M1 verification remain historical evidence only.

## Requirements traceability

| Source | M2.1 contract coverage |
| --- | --- |
| [ROADMAP.md](ROADMAP.md#6-m2--read-only-tools-and-fastapi-api) §§6, lines 265–315 | Four tools, deterministic policy, API/error shapes, audit, readiness and test coverage. M2.1 defines contracts only; roadmap runtime exit criteria remain unverified. |
| [REQUIREMENTS.md](REQUIREMENTS.md#3-mvp-functional-requirements) FR-003–007, lines 30–34; [tool errors](REQUIREMENTS.md#52-error-envelope) lines 123–139 | Strict arguments/defaults/bounds, UUIDs, matching/ambiguity, result types, documented error codes and retryability. |
| [REQUIREMENTS.md](REQUIREMENTS.md#3-mvp-functional-requirements) FR-010–013 and FR-015, lines 37–42; NFR-004–009 and NFR-013, lines 52–61 | Allowlisted tool names, fail-closed audit intent, request correlation, privacy, least privilege, deterministic behavior, tests, observability, and readiness/failure boundaries. |
| [ARCHITECTURE.md](ARCHITECTURE.md#8-tool-contracts) §8, lines 191–303; [business rules](ARCHITECTURE.md#11-business-rules) §11 | Envelope/status vocabulary, typed IDs, selectors, four tool input/output requirements, ordering, truncation, limits, PII boundary and approved-view policy. |
| [ADR-0003](adr/0003-m2-tool-execution-and-audit-orchestration.md) §§request correlation and audit lifecycle, lines 124–203 | Request versus invocation identity; initial/decision/outcome persistence boundaries; no successful result before confirmed commit; no automatic retry or exactly-once claim; unknown-tool denial without storing its raw name. |
| [ADR-0004](adr/0004-m2-non-mutating-readiness.md) §§decision and HTTP contract, lines 64–137 | Fixed readiness resource, status-only responses, 1s/1.5s/3s budgets, operational audit exemption and no mutation. |
| [backend/security/README.md](../backend/security/README.md) lines 22–39 | Frozen role capabilities and eleven permitted audit insert columns; no sequence/RETURNING access. |

## Decisions and prepared files

- ADR-0003 and ADR-0004 are **Accepted** under the owner's explicit architecture
  approval. ADR-0001 and ADR-0002 remain **Proposed** and unchanged.
- Added pure tool contracts in `backend/src/nexus/domain/tool_contracts.py` for
  the four names, strict input parsing, summaries, result envelopes, error codes,
  status/retryability mapping, and truncation/time metadata.
- Added request/invocation, audit event/batch/outcome, persistence-state, and
  opaque normalized-argument-hash contracts in
  `backend/src/nexus/application/contracts.py`. Unknown-tool denial can be
  represented with `tool_name=None` only with `TOOL_POLICY_DENIED`; it cannot
  carry an argument hash or raw attempted name.
- Added health/readiness and fixed private resource contracts in
  `backend/src/nexus/application/readiness.py`.
- Added framework-independent read, execution, policy, audit and readiness
  protocols in `backend/src/nexus/ports/contracts.py`. Customer resolution
  returns only ID/name projections; ordering and truncation preconditions are
  documented on the read port.
- Added 27 focused offline tests in `backend/tests/test_m21_contracts.py`.
- Added ADR-0003/0004 and updated `docs/adr/README.md`.

No MCP SDK, persistence adapter, SQL execution, FastAPI route, subprocess,
dependency declaration, lockfile, frontend file, or database object was added.

## Audit, error, and readiness boundaries

- One request can contain sequential invocations with separate invocation UUIDs
  and ordinals, linked by the same trusted `request_id`. Audit schema has no
  invocation ID; ordering remains through generated audit row identity. Parallel
  invocations are outside the accepted design.
- The audit port distinguishes confirmed persistence, definite failure, and
  uncertain outcome. It models atomic initial request+decision, later decisions,
  and terminal outcomes. It does not implement persistence or claim exactly-once
  delivery.
- Tool errors contain a documented code and retryability only. Public text must
  be selected later from fixed code-based messages; exception text is not part of
  the contract.
- Readiness is typed and fixed to `nexus://internal/readiness`; no arbitrary
  probe parameters or business data are modeled. These are contracts, not live
  probes or route implementations.

## Verification commands and results

All checks used the existing backend virtual environment. Database opt-ins were
explicitly set to `0`; the test process used `env -i` and did not inherit database
connection settings.

| Command | Result |
| --- | --- |
| `env -i PATH="$PATH" HOME="$HOME" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 NEXUS_M13_ALLOW_DB_TESTS=0 NEXUS_M13_ALLOW_TEST_DOWNGRADE=0 NEXUS_M14_ALLOW_DB_TESTS=0 NEXUS_M14_ALLOW_VERIFIER_READS=0 NEXUS_M15_ALLOW_DB_READS=0 NEXUS_M15_ALLOW_CONSTRAINT_WRITES=0 .venv/bin/python -m pytest -q tests/test_m21_contracts.py` | Exit 0; 27 passed. |
| Same isolated environment and opt-ins, `.venv/bin/python -m pytest -q` | Exit 0; 137 passed, 151 skipped. Skips were the existing PostgreSQL/security runtime checks requiring separate opt-ins. One existing Starlette/httpx deprecation warning was observed. |
| `.venv/bin/ruff check .` | Exit 0; all checks passed. |
| `.venv/bin/ruff format --check .` | Exit 0; 41 files already formatted. |
| `.venv/bin/mypy --no-incremental` | Exit 0; no issues in 36 source files. |
| `git diff --check` | Exit 0; no whitespace errors. |

The independent read-only reviewer rechecked the source and tests after the
corrections. Verdict: **PASS, no material findings**. The review confirmed strict
typing, the 27-test offline suite, safe unknown-tool denial representation, and
that no database or service access occurred.

## Remaining implementation gates

- The documentation does not define whether audit `row_count` for nested results
  (for example, one order plus shipment events) counts top-level business rows or
  all nested records. Keep this undecided; resolve it before M2.4 audit-writer
  semantics are implemented.
- The hash algorithm and canonical serialization for normalized arguments are
  unspecified. `NormalizedArgsHash` prevents accidental assignment of a plain
  string, but does not validate the digest itself. Choose and test the producer
  behavior before audit persistence is implemented; never store raw selectors or
  arguments.
- The public MCP transport-failure mapping and malformed pre-gateway frame audit
  boundary remain open per ADR-0003; resolve them before the affected M2.3/M2.4
  paths. SDK metadata mapping remains an M2.3 verification item.
- M2.2 read-only persistence, M2.3 MCP registry/runtime, M2.4 FastAPI/audit/
  readiness, and M2.5 integrated verification have not started. They require their
  separately authorized scope; no M2 overall PASS is claimed.

No live database preservation claim is made in this M2.1 verification.
