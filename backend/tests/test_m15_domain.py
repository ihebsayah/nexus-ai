"""Independent literal M1.5 oracles; offline only."""

import json
from dataclasses import replace
from datetime import timedelta
from typing import cast
from uuid import UUID, uuid5

import pytest

from nexus.domain import order_rules as rules
from nexus.domain.seed_data import (
    ANCHOR,
    CustomerRecord,
    Dataset,
    EventRecord,
    OrderRecord,
    canonical_bytes,
    checksum,
    classify,
    manifest,
    validate,
)

C1 = UUID("bcfdbbe8-f722-523e-964d-16e745c5be78")
C4 = UUID("33a370da-8c12-5c9a-aa73-16f6aa2bd6b2")
ORDERS = (
    "d0534de1-ede3-5be1-98a0-1b39a19a1602",
    "4861c531-784c-5a04-b190-0d24d837355e",
    "05107096-c183-5ca4-8816-e7760784c0df",
    "c6acf29f-de43-5a5b-9448-86223ff8e7d7",
    "f330803f-2f37-54cc-95e2-7498b071ef0b",
    "b0d42eaa-3057-5d9d-b591-1b8e24eec3d5",
    "ec10e2b6-3887-594b-97e2-d9d2900a2d16",
    "aec856ed-dda2-5017-b118-91ab5765bdc8",
    "55ceabe7-35ad-582e-8264-920394168ab2",
)


def test_literal_domain_oracles() -> None:
    data = manifest()
    assert [str(row.id) for row in data.orders] == list(ORDERS)
    assert [str(row.id) for row in rules.pending_orders(data.orders).rows] == [
        ORDERS[1],
        ORDERS[0],
        ORDERS[6],
    ]
    overdue = rules.overdue_orders(data.orders, clock=ANCHOR)
    assert [str(row.id) for row in overdue.rows] == [ORDERS[7], ORDERS[0], ORDERS[3], ORDERS[2]]
    assert [rules.overdue_seconds(row, clock=ANCHOR) for row in data.orders] == [
        86400,
        None,
        1,
        1800,
        None,
        None,
        None,
        86400,
        None,
    ]
    assert [str(row.id) for row in rules.customer_history(data.orders, C1).rows] == [
        ORDERS[4],
        ORDERS[3],
        ORDERS[2],
        ORDERS[0],
        ORDERS[1],
    ]
    assert rules.customer_history(data.orders, C4).rows == ()
    assert rules.pending_orders(data.orders, customer_id=C4).rows == ()
    assert rules.overdue_orders(data.orders, clock=ANCHOR, customer_id=C4).rows == ()
    assert [
        str(row.id) for row in rules.event_history(data.shipment_events, UUID(ORDERS[3])).rows
    ] == [
        "51fd9492-2689-58ad-9447-1c2acb9655f0",
        "37a600bc-8bc4-53a1-aed6-23cf429493ed",
        "09a4ee2b-a3a8-5762-80a1-56c9dff28084",
        "5f87ef86-c162-5a6b-bc07-cf0d5498b992",
        "4a546456-c3a6-5627-823a-fc305fa2d4bd",
    ]
    assert rules.event_history(data.shipment_events, UUID(ORDERS[0])).rows == ()
    assert rules.customer_history(data.orders, UUID(int=0)).rows == ()
    assert rules.event_history(data.shipment_events, UUID(int=0)).rows == ()
    assert [
        str(row.id) for row in rules.customer_history(data.orders, C1, status="pending").rows
    ] == [ORDERS[0], ORDERS[1]]


@pytest.mark.parametrize("limit", [1, 2])
def test_limits_and_truncation(limit: int) -> None:
    data = manifest()
    result = rules.pending_orders(data.orders, limit=limit)
    assert [str(row.id) for row in result.rows] == [ORDERS[1], ORDERS[0]][:limit]
    assert result.truncated
    assert not rules.pending_orders(data.orders, customer_id=C1, limit=2).truncated
    assert rules.overdue_orders(data.orders, clock=ANCHOR, limit=limit).truncated
    assert rules.customer_history(data.orders, C1, limit=limit).truncated
    assert rules.event_history(data.shipment_events, UUID(ORDERS[3]), limit=limit).truncated


@pytest.mark.parametrize("limit", [0, -1, 51, True, 1.5, "2"])
def test_invalid_limits(limit: int) -> None:
    with pytest.raises(ValueError):
        rules.pending_orders(manifest().orders, limit=limit)


def test_selector_and_argument_validation() -> None:
    customers = manifest().customers
    assert rules.resolve_customer(customers, customer_email="COMET.ONE@EXAMPLE.INVALID")[0].id == C1
    assert len(rules.resolve_customer(customers, customer_name="FICTIONAL COMET FREIGHT")) == 2
    assert rules.resolve_customer(customers, customer_name="Comet") == ()
    assert rules.resolve_customer(customers, customer_id=UUID(int=0)) == ()
    assert rules.resolve_customer(customers, customer_email="missing@example.invalid") == ()
    with pytest.raises(ValueError):
        rules.resolve_customer(customers)
    with pytest.raises(ValueError):
        rules.resolve_customer(customers, customer_id=C1, customer_name="Comet")
    with pytest.raises(ValueError):
        rules.resolve_customer(customers, customer_name=" ")
    with pytest.raises(ValueError):
        rules.customer_history(manifest().orders, C1, status="unknown")
    with pytest.raises(ValueError):
        rules.overdue_orders(manifest().orders, clock=ANCHOR.replace(tzinfo=None))


def test_manifest_identity_serialization_and_checksum() -> None:
    data = manifest()
    validate(data)
    namespace = UUID("ed8eaa4d-2d5c-5b1b-9c70-fcc36035f081")
    for kind, prefix, rows in (
        ("customer", "C", data.customers),
        ("order", "O", data.orders),
        ("event", "E", data.shipment_events),
    ):
        for number, row in enumerate(rows, 1):
            assert cast(CustomerRecord | OrderRecord | EventRecord, row).id == uuid5(
                namespace, f"{kind}:{prefix}{number}"
            )
    assert checksum(data) == "4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf"
    raw = canonical_bytes(data)
    assert not raw.endswith(b"\n")
    parsed = json.loads(raw)
    assert list(parsed) == ["customers", "orders", "shipment_events"]
    assert parsed["customers"][0] == {
        "id": "0612c2e6-3daf-5e97-afb8-26e318a8dfa1",
        "name": "fictional comet freight",
        "email": "comet.two@example.invalid",
        "created_at": "2026-10-01T00:00:00.000000Z",
    }
    assert raw == canonical_bytes(replace(data, orders=tuple(reversed(data.orders))))
    assert classify(data) == "EXACT"
    empty = Dataset((), (), ())
    validate(empty)
    assert classify(empty) == "EMPTY"
    assert classify(replace(data, orders=data.orders[:-1])) == "REFUSE"
    assert (
        classify(
            replace(
                data,
                customers=data.customers
                + (replace(data.customers[0], id=UUID(int=0), email="extra@example.invalid"),),
            )
        )
        == "REFUSE"
    )
    for changed in (
        replace(data.customers[0], name="Fictional Changed"),
        replace(data.customers[0], created_at=data.customers[0].created_at + timedelta(seconds=1)),
    ):
        modified = replace(data, customers=(changed,) + data.customers[1:])
        validate(modified)
        assert classify(modified) == "REFUSE"


@pytest.mark.parametrize("case", ["status", "fk", "time", "naive", "email", "event", "event_time"])
def test_manifest_validation_rejects_bad_rows(case: str) -> None:
    data = manifest()
    order = data.orders[0]
    if case in {"status", "fk", "time", "naive"}:
        order = {
            "status": replace(order, status="invalid"),
            "fk": replace(order, customer_id=UUID(int=0)),
            "time": replace(order, expected_delivery_at=order.created_at - timedelta(seconds=1)),
            "naive": replace(order, created_at=order.created_at.replace(tzinfo=None)),
        }[case]
        data = replace(data, orders=(order,) + data.orders[1:])
    elif case == "email":
        data = replace(
            data,
            customers=(replace(data.customers[0], email=data.customers[1].email.upper()),)
            + data.customers[1:],
        )
    else:
        event = data.shipment_events[0]
        event = (
            replace(event, event_type="invalid")
            if case == "event"
            else replace(event, occurred_at=ANCHOR + timedelta(seconds=1))
        )
        data = replace(data, shipment_events=(event,) + data.shipment_events[1:])
    with pytest.raises(ValueError):
        validate(data)


def test_empty_email_local_part_refuses() -> None:
    data = manifest()
    data = replace(
        data, customers=(replace(data.customers[0], email="@example.invalid"),) + data.customers[1:]
    )
    with pytest.raises(ValueError):
        validate(data)
