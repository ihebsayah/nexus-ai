# ADR-0003 — M2 tool execution and audit orchestration

- **Status**: Accepted
- **Date**: 2026-11-30
- **Deciders**: Project owner (accepted for M2); architect; backend; reviewer

## Context

M2 introduces four governed read-only business tools and an API shell without a
language model. The MCP server is the only component that executes business-data
queries. FastAPI owns request handling and audit persistence. The existing
PostgreSQL roles intentionally divide those database capabilities: `nexus_tool`
reads only approved views, while `nexus_app` inserts approved audit columns only.

The system must audit requests and tool decisions, reject unknown tools and invalid
arguments before repository execution, and withhold successful results until the
required audit transaction is confirmed committed. Stdio is a transport, not an
authentication mechanism. The product remains single-user and local; hostile code
running as that same operating-system user is outside this design's protection.

## Requirements and constraints

- Implement the four M2 tools: `list_pending_orders`, `get_order_details`,
  `get_overdue_orders`, and `get_customer_orders`.
- Use strict server-side validation, a deny-by-default registry, bounded
  parameterized reads, and only the three approved views.
- Reject non-allowlisted tools and invalid arguments before business queries and
  audit denials.
- Record request and tool-decision metadata with a shared request identifier;
  keep raw arguments, customer PII, credentials, SQL, and exception text out of
  audit and logs.
- Fail closed when required audit persistence fails. Do not release a successful
  business result before the outcome transaction's commit acknowledgement.
- Preserve the frozen schema and existing roles/grants. Audit inserts omit the
  generated `id`, use no `RETURNING`, and receive no sequence privileges.
- The MCP child receives only the required `nexus_tool` connection settings. It
  never receives `nexus_app` or bootstrap credentials.
- FastAPI owns the only supported MCP client and the managed stdio child. There is
  no new public tool-call endpoint and no separate IPC broker in M2.
- Direct standalone MCP invocation is unsupported and fails closed when managed
  settings are absent. Stdio itself does not authenticate callers.

## Alternatives considered

### A1 — API-owned MCP client and audited gateway

FastAPI validates, authorizes, invokes its managed stdio child, persists audit
events, and controls whether results are returned. This follows the documented
runtime topology and provides one request/response owner. It would not be adequate
if other clients could invoke the MCP server around the gateway; M2 therefore
supports only the API-owned path.

### A2 — Shared application orchestration with separated adapters

An application gateway coordinates policy and execution through independent
read-only repository and audit ports. This preserves module boundaries and makes
offline tests practical. Shared Python code alone does not establish process
security, so the gateway still owns the child process and all supported calls.

### A3 — Separate local IPC audit broker

A private pipe or local socket could make an independent MCP process request
authorization and audit acknowledgements. It adds another protocol, lifecycle,
failure mode, and capability boundary. It is unnecessary while FastAPI is the sole
supported client and would be reconsidered only if independently attached clients
become a requirement.

### A4 — Only support invocation through the audited application path

This is a policy, not a transport guarantee. Combined with A1 and A2, no public MCP
listener and no standalone credentials prevent supported callers from bypassing
the gateway. It does not protect against a hostile process running as the trusted
local OS user.

## Decision

Use **A1 + A2 + A4**. FastAPI owns one application gateway and one managed MCP
stdio child. The gateway validates tool identifiers and inputs before invocation;
the MCP child independently validates business-tool calls. The child alone runs
the parameterized business queries, through `nexus_tool`, against
`v_customers`, `v_orders`, and `v_shipment_events`. The API's separate audit adapter
uses `nexus_app`.

There is no public HTTP tool-call endpoint in M2. Future M3 orchestration calls the
same application gateway; it does not create a second raw MCP client path.

### Process topology and credential handling

```text
Future M3 application caller
            |
            v
FastAPI application gateway
  - request and invocation context
  - validation and policy
  - sole supported MCP client
  - audit adapter using nexus_app
            |
            | private stdio, no network listener
            v
Managed MCP child
  - strict business-tool registry
  - independent argument validation
  - nexus_tool settings only
  - parameterized SELECT on approved views
            |
            v
        PostgreSQL
```

The API starts and supervises the child, launches it without a shell, and supplies
only the child-required `nexus_tool` settings rather than inheriting the complete
application environment. The API must not pass `nexus_app` or bootstrap settings.
The child does not load credentials itself. Do not put credentials in arguments,
tool schemas, SQL, protocol errors, or logs. MCP protocol messages use stdout;
diagnostic logs use stderr. The API owns bounded startup, shutdown, timeout,
cancellation, and child cleanup.

Direct standalone invocation is unsupported. A child without its managed
`nexus_tool` settings cannot query the database and fails closed. This is not
strong isolation from the local account owner: a hostile process with the same OS
user's file or process access is outside the accepted trust boundary.

### Request and invocation correlation

The trusted application generates one UUID `request_id` for an overall request.
Each tool invocation also has an internal UUID and a per-request ordinal used in
application context and structured logs; neither is a caller-controlled business
argument. The future MCP client mapping carries request context outside tool
arguments, using a mechanism supported by the selected MCP SDK. SDK-specific
metadata is verified in M2.3.

The frozen audit schema has no `invocation_id` column. Audit rows use the common
`request_id`, the invocation's `tool_name` and normalized `args_hash`, and the
generated audit row identity for ordering. A privileged audit reader can group by
request and reconstruct sequential invocation groups by generated `id`; the
runtime writer does not read back the identity. Structured logs include the
invocation ordinal. This is sufficient only for the documented sequential tool
calls. Parallel invocations within one request would require a new schema decision
and are not part of this ADR.

### Audit event lifecycle

Use only existing event types (`request`, `tool_decision`, `error`) and decisions
(`allowed`, `denied`, `completed`, `error`). A request event is written once per
overall request. A tool-decision event is written once for each decision. Each
allowed invocation that reaches a terminal state also gets a completed or error
outcome. A denied invocation has no outcome event because it never executes.

For one allowed, successful invocation, the expected audit count is three:

1. `request` event;
2. `tool_decision` with `decision=allowed`;
3. `tool_decision` with `decision=completed` after execution.

For one denied invocation, the expected count is two:

1. `request` event;
2. `tool_decision` with `decision=denied`.

For a future request with multiple sequential invocations, persist one request
event, one decision event for each invocation, and one outcome event for each
allowed invocation that reaches an auditable terminal state. A completed empty
result records `row_count=0`; it is still successful tool execution. The `model`
field remains null in M2. A completed outcome uses `event_type=tool_decision` and
`decision=completed`; an error outcome uses `event_type=error` and
`decision=error`. No raw selector, email, SQL, or result row is stored.

For every completed invocation, `row_count` is the number of top-level business
results returned: list and history tools count returned orders, overdue counts
returned overdue projections, and order details count one order regardless of
its customer or shipment-event children. A successful empty result records zero.
Nested records, metadata, truncation sentinels, internal candidate matches, and
database rows not returned as business results are excluded. Error, denied,
ambiguous, not-found, request, and pre-execution decision events store SQL NULL
for `row_count`. This matches the nullable integer column and its non-negative
check in the frozen initial schema; no schema change is required. The pure
contract layer computes and validates successful counts before the future audit
writer persists them. Ambiguity is a completed tool-decision outcome with NULL;
not-found is an error outcome with `error_code=NOT_FOUND` and NULL. The typed
tool result distinguishes both from a successful empty result whose count is
zero.

The request and allow/deny decision records are committed before business
execution in one transaction for that phase. The outcome is committed in a
separate transaction before any successful result is released.
“Persisted” means the transaction commit was acknowledged, not just that INSERT
returned. The writer uses explicit permitted columns, omits `id`, and requests no
`RETURNING` value.

If a commit acknowledgement is lost, its outcome is uncertain. Do not retry the
audit insert automatically or treat it as success. Return a sanitized failure and
withhold any business result. The current schema has no per-invocation idempotency
key or audit read-back capability for `nexus_app`; exactly-once audit is not
claimed. A later caller retry may create duplicate rows.

### Failure and cancellation behavior

| Condition | Execution rule | Audit/result rule |
| --- | --- | --- |
| Unknown tool or invalid arguments | Reject before repository execution | Persist request and denied decision before returning a safe denial. |
| Allowed query returns rows or no rows | Execute only after request and allowed decision commits | Persist completed outcome; release the result only after outcome commit acknowledgement. |
| Repository timeout or failure | Stop the bounded query; no partial result | Persist an `error` outcome if possible, then return documented `DB_TIMEOUT` or `DB_ERROR`. |
| Audit unavailable or insert/commit failure before query | Do not execute | Return `AUDIT_WRITE_FAILED`; no business result. |
| Outcome audit failure or uncertain acknowledgement | Query may already have run | Withhold result; do not retry the ambiguous insert. |
| MCP protocol failure or child termination | No usable result is accepted | Record an error if possible; clean up the child and return a sanitized failure. The requirements define no public MCP-transport error code, so M2 must not invent one. |
| Request cancellation | Cancel the child operation and close bounded resources | Attempt a bounded error audit; never release partial data. |

A crash after execution may leave a committed request/allow record without an
outcome. The gateway cannot make the append-only audit path crash-proof. The
committed pre-execution records remain evidence that the request passed through
the gateway; no result is released when outcome persistence is unconfirmed.

The audit requirement does not define whether malformed transport frames that fail
before the gateway accepts an application-level tool request require a business
audit event. M2.1 can define contracts for accepted requests; this boundary remains
open and must be decided before M2.3/M2.4 implementation. Do not claim a protocol
error was audited unless it reached the gateway's audit contract.

## Consequences

### Positive

- All supported tool calls pass through one validation, policy, audit, and release
  path without adding a public endpoint or service.
- PostgreSQL still enforces separate read and audit capabilities.
- The child cannot perform a business query using the application audit role.
- Pure gateway contracts can be tested without Ollama, LangGraph, or PostgreSQL.

### Negative and limitations

- FastAPI owns both the audit capability and the ability to supply the tool child
  settings, so a compromised API process is more powerful than either database
  role alone. The roles remain separate at each database connection, but this is
  not process-level isolation against a compromised API.
- The API and MCP child share a host and lifecycle; child failure affects tool
  availability.
- Stdio is private to the managed process topology, not an authentication
  protocol. The trusted local OS account remains outside the threat boundary.
- Audit commit ambiguity, duplicate retries, and missing outcomes after a crash
  cannot be eliminated with the frozen schema and grants.
- Audit treatment of malformed pre-gateway frames and the public mapping for MCP
  transport failures remain open; no public code is invented by this ADR.
- Audit row counts and the three-event allowed lifecycle must be checked against
  observed M2.1 contract tests; this ADR does not claim runtime verification.

## Verification criteria

- Offline tests prove unknown/invalid calls cannot reach a repository and audit
  failures prevent result release.
- Subprocess tests prove the child receives only `nexus_tool` settings, emits
  protocol on stdout and diagnostics on stderr, and is cleaned up on timeout and
  cancellation.
- Audit contract tests verify the 3-event allowed and 2-event denied lifecycles,
  future sequential-call grouping, valid frozen fields, and confirmed-commit
  semantics.
- Separately approved M2 live checks verify actual role permissions and
  authenticated reads/writes. No such runtime verification is claimed here.

## Follow-ups

- Implement the pure request, invocation, audit, error, and port contracts in M2.1.
- Verify MCP metadata and managed stdio behavior during M2.3 without exposing
  application credentials.
- Resolve the pre-gateway audit boundary and public MCP transport failure mapping
  before implementing M2.3/M2.4 error handling.
- Obtain separate owner approval before dependency installation, authenticated
  PostgreSQL checks, or any audit-writing test. Audit INSERTs may advance the
  identity sequence even if surrounding work rolls back.
