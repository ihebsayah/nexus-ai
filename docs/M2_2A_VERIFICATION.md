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
