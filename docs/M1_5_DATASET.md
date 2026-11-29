# M1.5 deterministic fictional dataset design

Status: preparation contract for backend implementation; no seed has been executed.
Sources: ARCHITECTURE sections 8, 10 and 11; REQUIREMENTS FR-003–FR-007 and FR-014; ROADMAP M1.5; frozen persistence models. The local system-design and testing skills guide this note.

## Scope and fixed identity

Use exactly **4 customers, 9 orders, 10 shipment events**. No schema additions, audit fixtures, tracking table, sequence operations or runtime-agent behavior are included. Keys below are documentation aliases, never new database columns or human-readable order numbers.

Anchor A is `2026-11-08T12:00:00Z`. All test calculations below explicitly evaluate at A. Production tools must use the database clock: these fixed records will age, so their overdue classification is not promised to remain the same at live execution time.

Every ID is UUIDv5 with namespace `ed8eaa4d-2d5c-5b1b-9c70-fcc36035f081` and exact ASCII name `customer:C1` through `customer:C4`, `order:O1` through `order:O9`, or `event:E1` through `event:E10` (case-sensitive; no whitespace). All timestamp values below are explicit UTC instants. UUIDs serialize lowercase with hyphens. No random values, current timestamps, server defaults, environment-derived values or generated credentials enter fixture rows.

## Customers

All customers have `created_at = 2026-10-01T00:00:00Z`.

| Key | id | name | email | Orders |
| --- | --- | --- | --- | --- |
| C1 | bcfdbbe8-f722-523e-964d-16e745c5be78 | Fictional Comet Freight | comet.one@example.invalid | O1,O2,O3,O4,O5 |
| C2 | 0612c2e6-3daf-5e97-afb8-26e318a8dfa1 | fictional comet freight | comet.two@example.invalid | O6,O7 |
| C3 | afac8bbc-3cb5-51bb-b8d2-cf3df9df2b13 | Fictional Paper Moon Supply | paper.moon@example.invalid | O8,O9 |
| C4 | 33a370da-8c12-5c9a-aa73-16f6aa2bd6b2 | Fictional Quiet Depot | quiet.depot@example.invalid | none |

C1 and C2 deliberately share a case-insensitive name but have distinct case-insensitive emails. These are invented organizations and reserved `.invalid` addresses; no real personal data, addresses, shipment destinations or free-text narratives are needed.

## Orders and relationship matrix

Columns map exactly to `id`, `customer_id`, `status`, `created_at`, `expected_delivery_at`; customer aliases resolve to the table above. All dates are 2026, and every time includes UTC `Z`.

| Key | id | Customer | status | created_at | expected_delivery_at | Events |
| --- | --- | --- | --- | --- | --- | --- |
| O1 | d0534de1-ede3-5be1-98a0-1b39a19a1602 | C1 | pending | 2026-11-01T09:00:00Z | 2026-11-07T12:00:00Z | none |
| O2 | 4861c531-784c-5a04-b190-0d24d837355e | C1 | pending | 2026-11-01T09:00:00Z | 2026-11-08T12:00:00Z | none |
| O3 | 05107096-c183-5ca4-8816-e7760784c0df | C1 | confirmed | 2026-11-02T09:00:00Z | 2026-11-08T11:59:59Z | E1 |
| O4 | c6acf29f-de43-5a5b-9448-86223ff8e7d7 | C1 | in_transit | 2026-11-03T09:00:00Z | 2026-11-08T11:30:00Z | E2,E3,E4,E5,E6 |
| O5 | f330803f-2f37-54cc-95e2-7498b071ef0b | C1 | delivered | 2026-11-04T09:00:00Z | 2026-11-07T12:00:00Z | E7,E8,E9 |
| O6 | b0d42eaa-3057-5d9d-b591-1b8e24eec3d5 | C2 | cancelled | 2026-11-04T10:00:00Z | 2026-11-07T12:00:00Z | none |
| O7 | ec10e2b6-3887-594b-97e2-d9d2900a2d16 | C2 | pending | 2026-11-05T09:00:00Z | 2026-11-08T12:00:01Z | none |
| O8 | aec856ed-dda2-5017-b118-91ab5765bdc8 | C3 | confirmed | 2026-11-06T09:00:00Z | 2026-11-07T12:00:00Z | E10 |
| O9 | 55ceabe7-35ad-582e-8264-920394168ab2 | C3 | in_transit | 2026-11-06T09:00:00Z | 2026-11-09T12:00:00Z | none |

## Shipment events

Columns map exactly to `id`, `order_id`, `event_type`, `occurred_at`. O4's exception represents an unresolved delivery attempt; its stored order remains in transit. Same-time E5/E6 are deliberately competing latest-event candidates.

| Key | id | Order | event_type | occurred_at |
| --- | --- | --- | --- | --- |
| E1 | 4868ad20-d95d-51ed-bdc0-bc253a1d281a | O3 | created | 2026-11-02T09:00:00Z |
| E2 | 4a546456-c3a6-5627-823a-fc305fa2d4bd | O4 | created | 2026-11-03T09:00:00Z |
| E3 | 5f87ef86-c162-5a6b-bc07-cf0d5498b992 | O4 | picked_up | 2026-11-04T10:00:00Z |
| E4 | 09a4ee2b-a3a8-5762-80a1-56c9dff28084 | O4 | in_transit | 2026-11-06T10:00:00Z |
| E5 | 37a600bc-8bc4-53a1-aed6-23cf429493ed | O4 | out_for_delivery | 2026-11-08T11:00:00Z |
| E6 | 51fd9492-2689-58ad-9447-1c2acb9655f0 | O4 | exception | 2026-11-08T11:00:00Z |
| E7 | 8787a8ef-5d1c-54b3-a57f-c0554058125d | O5 | created | 2026-11-04T09:00:00Z |
| E8 | 2df1387a-da51-57ea-bc80-8195662ff943 | O5 | picked_up | 2026-11-05T10:00:00Z |
| E9 | 647f93d7-5e63-5f40-a847-d55ee87ba347 | O5 | delivered | 2026-11-07T11:00:00Z |
| E10 | d98c1943-355b-505e-8d0b-35acf990d3ce | O8 | created | 2026-11-06T09:00:00Z |

All order creation times follow customer creation. Every expected delivery is at or after order creation. Every event is at or after order creation and at or before A. Missing events intentionally model incomplete tracking, including O9 with an in-transit status; no fabricated latest event is permitted.

## Independent expected results at A

These literal key sequences are the test oracle; do not compute expected results with the query or sorting code under test. UUID comparison means ordinary PostgreSQL UUID ordering, not alias ordering.

| Operation | Exact expected result |
| --- | --- |
| All pending, default limit | O2,O1,O7; truncated false |
| Pending, limit 1 | O2; truncated true |
| Pending, limit 2 | O2,O1; truncated true |
| Pending C1, limit 2 | O2,O1; truncated false |
| Pending C3 | empty; truncated false |
| All overdue, default limit | O8,O1,O4,O3; truncated false |
| Overdue, limit 2 | O8,O1; truncated true |
| Overdue C1 | O1,O4,O3; truncated false |
| Overdue C2 or C4 | empty; truncated false |
| Customer C1 history | O5,O4,O3,O1,O2; truncated false |
| Customer C1 history, limit 2 | O5,O4; truncated true |
| Customer C1 status pending | O1,O2; truncated false |
| Customer C2 history | O7,O6; truncated false |
| Customer C3 history | O8,O9; truncated false |
| Customer C4 history | resolved C4, empty; truncated false |
| O4 details, default event limit | customer C1; E6,E5,E4,E3,E2; truncated false |
| O4 details, event limit 1 | E6; truncated true |
| O4 details, event limit 2 | E6,E5; truncated true |
| O5 details | customer C1; E9,E8,E7; truncated false |
| O1 details | customer C1; empty events; truncated false |

Overdue facts: O8 and O1 each have `overdue_seconds=86400`, `days_overdue=1`, latest events E10 and null respectively; O4 has 1800 seconds, 0 days, latest E6; O3 has 1 second, 0 days, latest E1. Each returned overdue row has `is_overdue=true`. O2 equals A and is excluded; O7 is one second after A and excluded; O9 is future and excluded. O5 and O6 are terminal with past expected delivery and excluded. O1/O2 test ascending and descending creation UUID ties; O8/O9 test descending creation ties; O8/O1 test overdue expected-delivery UUID ties; E6/E5 test descending event UUID ties.

Selectors: `COMET.ONE@EXAMPLE.INVALID` resolves C1; `FICTIONAL PAPER MOON SUPPLY` resolves C3. Exact case-insensitive name `FICTIONAL COMET FREIGHT` is ambiguous with candidate set {C1,C2} and no orders (candidate ordering is not specified by the frozen contract). Partial name `Comet` is not found. `missing@example.invalid`, name `Fictional Missing Depot`, and UUIDv5 name `customer:unknown` (`586a16e4-28f9-5173-b4dd-66b41d3543e1`) are not found. Unknown order UUIDv5 name `order:unknown` (`82c0689a-d5c1-575f-82c0-0b65ccad620c`) is not found. Invalid selector shape, multiple selectors, status and limit validation require separate argument tests, not invalid persisted rows.

## Future seed safety and comparison contract

The existing admin-controlled target is database `nexus_ai`, endpoint `127.0.0.1:5432`, cluster system identifier `7705524319955709990`, fingerprint `8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6`, migration revision `0001_initial_schema`, with security configuration checked independently. These identifiers are guards, not credentials. Backend must verify target identity, migration and security before DML; mismatch fails closed. Do not weaken or reuse `initial_contract`, which requires empty business tables and cannot remain valid after seeding. Implement separate seed-specific guards later.

After those guards, classify the complete contents of the three business tables independently of audit state:

- EMPTY: all three contain zero rows. Insert exactly this dataset in FK order in one transaction; any failure rolls back the complete transaction.
- EXACT: all rows and every stored field equal this contract, with no extra rows. Return successful no-op, with no writes.
- Otherwise: partial data, foreign data, extra rows or field drift. Refuse before any write. No upserts, updates, deletes or repair mode.

Classification and insertion must be protected against concurrent seed/business writes; backend must choose a transaction/locking strategy that closes the check-to-insert race. Preserve every existing audit row and its identity sequence independently of business-table classification. Audit population does not make an EMPTY business dataset foreign; audit emptiness does not prove target identity. Neither seed nor seed checksum reads/writes audit records or manipulates its sequence.

Canonical checksum format: one UTF-8 JSON object with keys in this order: `customers`, `orders`, `shipment_events`. Each value is an array sorted by UUID `id` ascending. Object field order is exactly customers `[id,name,email,created_at]`, orders `[id,customer_id,status,created_at,expected_delivery_at]`, events `[id,order_id,event_type,occurred_at]`. Values are strings; timestamps normalize to UTC `YYYY-MM-DDTHH:MM:SS.ffffffZ` (six fractional digits), UUIDs use lowercase hyphenated form. JSON uses no optional spaces, no ASCII escaping (`ensure_ascii=False`), and no trailing newline. SHA-256 of those exact bytes is the business checksum. Preserve name/email case as stored. Compare full canonical rows as well as checksum/counts; counts alone never establish EXACT. Backend must calculate and freeze the expected checksum from this literal manifest before database execution, then compare actual database serialization after first seed and no-op rerun. This note intentionally claims no observed database checksum.

## Trade-offs and handoff checks

A small explicit manifest gives readable, independently reviewable expected answers and a negligible local footprint. A larger generated warehouse would exercise volume but hide relationships and consume more review effort; defer volume/performance data to M5. Limits 1 and 2 test truncation without creating 51 orders. This dataset is a behavior fixture, not a benchmark or a statistically realistic logistics population. ASCII names avoid relying on unspecified locale-sensitive Unicode matching; it does not prove full international customer resolution.

Backend follow-ups: implement manifest and seed-specific offline guards; test literal selections, constraints and canonical serialization without deriving expected answers from production logic; implement integration checks only within separately authorized database operations. Later role tests must cover allowed view reads, denied base-table reads/writes and append-only audit behavior independently of fixture status. Live database seed-twice/count/checksum evidence and tool execution are still pending; no implementation or verification pass is claimed here.
