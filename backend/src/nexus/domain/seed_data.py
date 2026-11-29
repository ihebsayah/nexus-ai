"""Fixed fictional M1.5 manifest. No I/O, clock, randomness or environment access."""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

STATUSES = frozenset({"pending", "confirmed", "in_transit", "delivered", "cancelled"})
EVENT_TYPES = frozenset(
    {"created", "picked_up", "in_transit", "out_for_delivery", "delivered", "exception"}
)
ANCHOR = datetime(2026, 11, 8, 12, tzinfo=UTC)


def instant(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError("UTC-aware timestamp required")
    return result.astimezone(UTC)


@dataclass(frozen=True)
class CustomerRecord:
    id: UUID
    name: str
    email: str
    created_at: datetime


@dataclass(frozen=True)
class OrderRecord:
    id: UUID
    customer_id: UUID
    status: str
    created_at: datetime
    expected_delivery_at: datetime


@dataclass(frozen=True)
class EventRecord:
    id: UUID
    order_id: UUID
    event_type: str
    occurred_at: datetime


@dataclass(frozen=True)
class Dataset:
    customers: tuple[CustomerRecord, ...]
    orders: tuple[OrderRecord, ...]
    shipment_events: tuple[EventRecord, ...]


def manifest() -> Dataset:
    return Dataset(
        customers=(
            CustomerRecord(
                UUID("bcfdbbe8-f722-523e-964d-16e745c5be78"),
                "Fictional Comet Freight",
                "comet.one@example.invalid",
                instant("2026-10-01T00:00:00Z"),
            ),
            CustomerRecord(
                UUID("0612c2e6-3daf-5e97-afb8-26e318a8dfa1"),
                "fictional comet freight",
                "comet.two@example.invalid",
                instant("2026-10-01T00:00:00Z"),
            ),
            CustomerRecord(
                UUID("afac8bbc-3cb5-51bb-b8d2-cf3df9df2b13"),
                "Fictional Paper Moon Supply",
                "paper.moon@example.invalid",
                instant("2026-10-01T00:00:00Z"),
            ),
            CustomerRecord(
                UUID("33a370da-8c12-5c9a-aa73-16f6aa2bd6b2"),
                "Fictional Quiet Depot",
                "quiet.depot@example.invalid",
                instant("2026-10-01T00:00:00Z"),
            ),
        ),
        orders=(
            OrderRecord(
                UUID("d0534de1-ede3-5be1-98a0-1b39a19a1602"),
                UUID("bcfdbbe8-f722-523e-964d-16e745c5be78"),
                "pending",
                instant("2026-11-01T09:00:00Z"),
                instant("2026-11-07T12:00:00Z"),
            ),
            OrderRecord(
                UUID("4861c531-784c-5a04-b190-0d24d837355e"),
                UUID("bcfdbbe8-f722-523e-964d-16e745c5be78"),
                "pending",
                instant("2026-11-01T09:00:00Z"),
                instant("2026-11-08T12:00:00Z"),
            ),
            OrderRecord(
                UUID("05107096-c183-5ca4-8816-e7760784c0df"),
                UUID("bcfdbbe8-f722-523e-964d-16e745c5be78"),
                "confirmed",
                instant("2026-11-02T09:00:00Z"),
                instant("2026-11-08T11:59:59Z"),
            ),
            OrderRecord(
                UUID("c6acf29f-de43-5a5b-9448-86223ff8e7d7"),
                UUID("bcfdbbe8-f722-523e-964d-16e745c5be78"),
                "in_transit",
                instant("2026-11-03T09:00:00Z"),
                instant("2026-11-08T11:30:00Z"),
            ),
            OrderRecord(
                UUID("f330803f-2f37-54cc-95e2-7498b071ef0b"),
                UUID("bcfdbbe8-f722-523e-964d-16e745c5be78"),
                "delivered",
                instant("2026-11-04T09:00:00Z"),
                instant("2026-11-07T12:00:00Z"),
            ),
            OrderRecord(
                UUID("b0d42eaa-3057-5d9d-b591-1b8e24eec3d5"),
                UUID("0612c2e6-3daf-5e97-afb8-26e318a8dfa1"),
                "cancelled",
                instant("2026-11-04T10:00:00Z"),
                instant("2026-11-07T12:00:00Z"),
            ),
            OrderRecord(
                UUID("ec10e2b6-3887-594b-97e2-d9d2900a2d16"),
                UUID("0612c2e6-3daf-5e97-afb8-26e318a8dfa1"),
                "pending",
                instant("2026-11-05T09:00:00Z"),
                instant("2026-11-08T12:00:01Z"),
            ),
            OrderRecord(
                UUID("aec856ed-dda2-5017-b118-91ab5765bdc8"),
                UUID("afac8bbc-3cb5-51bb-b8d2-cf3df9df2b13"),
                "confirmed",
                instant("2026-11-06T09:00:00Z"),
                instant("2026-11-07T12:00:00Z"),
            ),
            OrderRecord(
                UUID("55ceabe7-35ad-582e-8264-920394168ab2"),
                UUID("afac8bbc-3cb5-51bb-b8d2-cf3df9df2b13"),
                "in_transit",
                instant("2026-11-06T09:00:00Z"),
                instant("2026-11-09T12:00:00Z"),
            ),
        ),
        shipment_events=(
            EventRecord(
                UUID("4868ad20-d95d-51ed-bdc0-bc253a1d281a"),
                UUID("05107096-c183-5ca4-8816-e7760784c0df"),
                "created",
                instant("2026-11-02T09:00:00Z"),
            ),
            EventRecord(
                UUID("4a546456-c3a6-5627-823a-fc305fa2d4bd"),
                UUID("c6acf29f-de43-5a5b-9448-86223ff8e7d7"),
                "created",
                instant("2026-11-03T09:00:00Z"),
            ),
            EventRecord(
                UUID("5f87ef86-c162-5a6b-bc07-cf0d5498b992"),
                UUID("c6acf29f-de43-5a5b-9448-86223ff8e7d7"),
                "picked_up",
                instant("2026-11-04T10:00:00Z"),
            ),
            EventRecord(
                UUID("09a4ee2b-a3a8-5762-80a1-56c9dff28084"),
                UUID("c6acf29f-de43-5a5b-9448-86223ff8e7d7"),
                "in_transit",
                instant("2026-11-06T10:00:00Z"),
            ),
            EventRecord(
                UUID("37a600bc-8bc4-53a1-aed6-23cf429493ed"),
                UUID("c6acf29f-de43-5a5b-9448-86223ff8e7d7"),
                "out_for_delivery",
                instant("2026-11-08T11:00:00Z"),
            ),
            EventRecord(
                UUID("51fd9492-2689-58ad-9447-1c2acb9655f0"),
                UUID("c6acf29f-de43-5a5b-9448-86223ff8e7d7"),
                "exception",
                instant("2026-11-08T11:00:00Z"),
            ),
            EventRecord(
                UUID("8787a8ef-5d1c-54b3-a57f-c0554058125d"),
                UUID("f330803f-2f37-54cc-95e2-7498b071ef0b"),
                "created",
                instant("2026-11-04T09:00:00Z"),
            ),
            EventRecord(
                UUID("2df1387a-da51-57ea-bc80-8195662ff943"),
                UUID("f330803f-2f37-54cc-95e2-7498b071ef0b"),
                "picked_up",
                instant("2026-11-05T10:00:00Z"),
            ),
            EventRecord(
                UUID("647f93d7-5e63-5f40-a847-d55ee87ba347"),
                UUID("f330803f-2f37-54cc-95e2-7498b071ef0b"),
                "delivered",
                instant("2026-11-07T11:00:00Z"),
            ),
            EventRecord(
                UUID("d98c1943-355b-505e-8d0b-35acf990d3ce"),
                UUID("aec856ed-dda2-5017-b118-91ab5765bdc8"),
                "created",
                instant("2026-11-06T09:00:00Z"),
            ),
        ),
    )


def canonical_bytes(dataset: Dataset) -> bytes:
    tables: dict[str, list[dict[str, str]]] = {}
    for name in ("customers", "orders", "shipment_events"):
        records = getattr(dataset, name)
        tables[name] = []
        for record in sorted(records, key=lambda row: row.id):
            values: dict[str, str] = {}
            for key, value in asdict(record).items():
                if isinstance(value, datetime):
                    if value.tzinfo is None or value.utcoffset() is None:
                        raise ValueError("UTC-aware timestamp required")
                    values[key] = value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
                else:
                    values[key] = str(value)
            tables[name].append(values)
    return json.dumps(tables, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def checksum(dataset: Dataset) -> str:
    return hashlib.sha256(canonical_bytes(dataset)).hexdigest()


def classify(dataset: Dataset) -> Literal["EMPTY", "EXACT", "REFUSE"]:
    if not (dataset.customers or dataset.orders or dataset.shipment_events):
        return "EMPTY"
    expected = canonical_bytes(manifest())
    if canonical_bytes(dataset) == expected and checksum(dataset) == EXPECTED_SHA256:
        return "EXACT"
    return "REFUSE"


def validate(dataset: Dataset) -> None:
    """Validate types, relationships and fictional fixture constraints offline."""
    customers = {row.id: row for row in dataset.customers}
    orders = {row.id: row for row in dataset.orders}
    for rows in (dataset.customers, dataset.orders, dataset.shipment_events):
        if len({row.id for row in rows}) != len(rows):
            raise ValueError("Duplicate identifier")
        for row in rows:
            if not isinstance(row.id, UUID):
                raise ValueError("UUID required")
            for key, value in asdict(row).items():
                if key.endswith("_at"):
                    if not isinstance(value, datetime) or (
                        value.tzinfo is None or value.utcoffset() is None
                    ):
                        raise ValueError("Invalid fixture timestamp")
                elif key == "id" or key.endswith("_id"):
                    if not isinstance(value, UUID):
                        raise ValueError("UUID required")
                elif not isinstance(value, str):
                    raise ValueError("Text field required")
    if len({row.email.lower() for row in dataset.customers}) != len(dataset.customers):
        raise ValueError("Duplicate case-insensitive email")
    for customer in dataset.customers:
        if customer.created_at > ANCHOR:
            raise ValueError("Customer creation after fixture anchor")
        if (
            not customer.name.lower().startswith("fictional ")
            or not (1 <= len(customer.name.strip()) <= 200)
            or not customer.email.endswith("@example.invalid")
            or customer.email.find("@") <= 0
        ):
            raise ValueError("Only fictional customer names and emails allowed")
    for order in dataset.orders:
        if order.created_at > ANCHOR:
            raise ValueError("Order creation after fixture anchor")
        if order.customer_id not in customers or order.status not in STATUSES:
            raise ValueError("Invalid order relationship or status")
        if (
            not customers[order.customer_id].created_at
            <= order.created_at
            <= order.expected_delivery_at
        ):
            raise ValueError("Invalid order timestamps")
    for event in dataset.shipment_events:
        if event.order_id not in orders or event.event_type not in EVENT_TYPES:
            raise ValueError("Invalid event relationship or type")
        if not orders[event.order_id].created_at <= event.occurred_at <= ANCHOR:
            raise ValueError("Invalid event timestamp")
    canonical_bytes(dataset)


EXPECTED_SHA256 = "4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf"
