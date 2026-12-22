# ADR-0004 — M2 non-mutating readiness verification

- **Status**: Accepted
- **Date**: 2026-11-30
- **Deciders**: Project owner (accepted for M2); architect; backend; reviewer

## Context

M2 adds readiness reporting to an API that already has a process-only `/health`
route. Readiness must check the actual dependency paths needed by the application,
without returning business data, writing audit rows, advancing the audit identity
sequence, or requiring more database privileges. The model is not required for
M2 readiness.

The database grants are column-sensitive: `nexus_app` has INSERT on the eleven
approved audit writer columns but not the generated identity column; `nexus_tool`
has SELECT on the three exposed views. A table-level privilege check alone does
not describe the application's column-level INSERT capability.

## Requirements and constraints

- `/health` reports process liveness and does not depend on PostgreSQL, MCP, or a
  model.
- `/ready` returns ready only when required database/schema dependencies are
  usable. Model readiness does not affect liveness.
- Checks are bounded, non-mutating, and disclose no sensitive dependency details.
- No administrator credentials, new grants, roles, schema objects, audit inserts,
  business reads, or sequence operations may be used.
- The MCP readiness operation is operational and is not a fifth business tool.
- Health and readiness probes are exempt from business-request audit; no readiness
  path inserts an audit row.
- There is no readiness-specific service or background worker. Concurrent
  readiness requests are coalesced; caching begins disabled.

## Alternatives considered

### B1 — Database connectivity only

FastAPI connects as `nexus_app` and executes `SELECT 1`. This detects connection
failure for that role but not view/schema compatibility, `nexus_tool` permissions,
or the managed MCP process. It can report ready while tools cannot read data.

### B2 — Connectivity plus probes on approved views

The MCP child connects as `nexus_tool` and executes explicit-column `SELECT ...
LIMIT 0` probes on the approved views. This checks view existence, required
columns, and access without returning rows. Alone, it does not check API-to-MCP
transport or the audit role's connection/grants.

### B3 — Connectivity, view compatibility, and audit privilege introspection

The application checks database connectivity and `nexus_app`'s audit INSERT
privileges using `has_column_privilege` for each approved writer column. This
avoids DML and the identity sequence, but does not check the MCP transport or
reader-role view path. It cannot prove an INSERT or commit will succeed.

### B4 — API-to-MCP transport and role-specific database probes

FastAPI probes its audit connection and required privileges as `nexus_app`, then
uses its managed MCP client to request a private readiness resource. That resource
checks the three view projections as `nexus_tool` and returns status only. This
checks both dependency paths without a business-tool invocation or data result.

## Decision

Use **B4**. `GET /ready` checks API-to-database/audit-role connectivity and
expected audit-column privileges, then reads the fixed MCP readiness resource
over the API-owned stdio session. The child probes only the fixed documented view
projections. A successful probe returns no rows or internal database details.

The readiness resource identifier is `nexus://internal/readiness`. It is read
with the standard MCP `resources/read` operation. It accepts no arguments and
cannot select arbitrary view or column names. It returns only:

```json
{"status":"ready"}
```

The resource is internal to the API-managed child process and is not a business
tool or a public HTTP endpoint. The implementation must confirm that the selected
MCP SDK supports this resource contract without adding a custom network service.

### Role-specific checks

The API checks its own database connection as `nexus_app` with `SELECT 1`, then
checks effective column-level INSERT privileges for each permitted audit field:
`request_id`, `event_type`, `actor_id`, `tool_name`, `args_hash`, `decision`,
`row_count`, `latency_ms`, `model`, `error_code`, and `created_at`. It must not
check this with only `has_table_privilege(..., 'INSERT')`, which does not express
the deployed column-grant contract. It must not insert into `audit_events` or
touch `audit_events_id_seq`.

The MCP child checks these exact view projections as `nexus_tool`, with no rows:

```sql
SELECT id, name, email FROM public.v_customers LIMIT 0;
SELECT id, customer_id, status, created_at, expected_delivery_at FROM public.v_orders LIMIT 0;
SELECT id, order_id, event_type, occurred_at FROM public.v_shipment_events LIMIT 0;
```

No caller supplies SQL, view names, or column names. The child reports only
success/failure. Connections and result resources are closed after each probe.

### HTTP response contracts

```text
GET /health
200 {"status":"ok"}

GET /ready
200 {"status":"ready"}
503 {"status":"not_ready"}
```

The readiness response does not include dependency names, SQL, exception text,
credentials, or customer data. Internal logs may record request ID, probe category,
elapsed time, and a sanitized failure class; they must not contain exception text,
credentials, connection strings, SQL parameters, or business rows. Readiness
probes do not create business audit events.

The API may start while PostgreSQL or the MCP child is unavailable. `/health`
continues to report process liveness; `/ready` returns `503 not_ready` until the
bounded dependency probes succeed. A model is not an M2 readiness dependency.

### Timeouts and concurrency

Accepted provisional budgets are:

- connection timeout: 1 second;
- statement timeout: 1.5 seconds;
- total `/ready` deadline: 3 seconds.

The overall deadline is independent of individual connection and statement
timeouts; all work must be cancelled/closed when it expires. Concurrent readiness
requests are coalesced into a bounded in-flight probe, without spawning additional
workers or MCP children. Initial result caching is disabled, so readiness does
not intentionally serve a stale successful result.

## Consequences

### Positive

- Readiness exercises API connectivity and the managed MCP/database view path
  using the same least-privilege roles as runtime work.
- `LIMIT 0` validates the selected projections and role permissions without
  returning business records.
- Per-column introspection matches the frozen `nexus_app` grants without DML or
  identity-sequence effects.
- `/health` remains available when dependencies are down.
- No new role, grant, schema object, service, or worker is required.

### Known limitations

- Positive privilege introspection does not prove that a future INSERT satisfies
  constraints or commits. Readiness must not claim that audit writing was tested.
- These checks do not constitute the complete 22-assertion security verifier and
  do not prove that every excess privilege is absent.
- A dependency can fail immediately after a successful readiness result; readiness
  is an observation at probe time, not a guarantee.
- `resources/read` compatibility and cancellation behavior must be verified with
  the selected MCP SDK in M2.3. The resource is not a new network access-control
  boundary; the same-local-user trust limitation applies.
- Operational probe exemption is scoped to `/health`, `/ready`, and the internal
  readiness resource. Business requests and tool decisions remain auditable.

## Verification criteria

- Offline API tests prove the exact response bodies/statuses, no leaked details,
  database-independent liveness, timeout behavior, and coalescing of concurrent
  readiness requests.
- MCP contract tests prove that the resource has a fixed identifier, accepts no
  query parameters, returns no business rows, and is distinct from all four tools.
- Separately approved read-only tests use actual `nexus_app` and `nexus_tool`
  connections to verify the privilege and view probes. They must not write audit
  rows, modify business data, or access the identity sequence.
- Tests must not interpret these checks as proof of a successful audit INSERT or
  complete security verification.

## Follow-ups

- Define the readiness response and probe types in M2.1.
- Implement the fixed MCP readiness resource and its bounded view probes in M2.3.
- Wire role-specific checks and `/ready` in M2.4; keep `/health` independent.
- Obtain separate owner approval before authenticated live checks. No audit-write
  test is part of readiness verification.
