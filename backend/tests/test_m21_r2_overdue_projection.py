"""Offline contracts for the bounded overdue-order repository projection."""

from dataclasses import fields
from datetime import UTC, datetime
from inspect import signature
from typing import get_type_hints
from uuid import UUID

import pytest

from nexus.domain.order_rules import Page, TimedPage, overdue_seconds
from nexus.domain.seed_data import OrderRecord, manifest
from nexus.domain.tool_contracts import (
    CustomerSummary,
    OrderStatus,
    OrderSummary,
    OverdueOrder,
    OverdueOrderProjection,
    ShipmentEventSummary,
    ShipmentEventType,
)
from nexus.ports.contracts import BusinessReadPort

EVALUATED_AT = datetime(2026, 11, 30, 12, tzinfo=UTC)


def _projection_with_event() -> tuple[OverdueOrderProjection, OrderRecord]:
    data = manifest()
    event_record = data.shipment_events[0]
    order_record = next(order for order in data.orders if order.id == event_record.order_id)
    customer_record = next(
        customer for customer in data.customers if customer.id == order_record.customer_id
    )
    order = OrderSummary(
        order_record.id,
        order_record.customer_id,
        OrderStatus(order_record.status),
        order_record.created_at,
        order_record.expected_delivery_at,
    )
    customer = CustomerSummary(customer_record.id, customer_record.name)
    event = ShipmentEventSummary(
        event_record.id,
        event_record.order_id,
        ShipmentEventType(event_record.event_type),
        event_record.occurred_at,
    )
    return OverdueOrderProjection(order, customer, event), order_record


def _projection_without_event() -> OverdueOrderProjection:
    data = manifest()
    order_record = next(
        order
        for order in data.orders
        if not any(event.order_id == order.id for event in data.shipment_events)
    )
    customer_record = next(
        customer for customer in data.customers if customer.id == order_record.customer_id
    )
    order = OrderSummary(
        order_record.id,
        order_record.customer_id,
        OrderStatus(order_record.status),
        order_record.created_at,
        order_record.expected_delivery_at,
    )
    return OverdueOrderProjection(
        order,
        CustomerSummary(customer_record.id, customer_record.name),
        None,
    )


def test_overdue_projection_reuses_typed_order_customer_and_latest_event_summaries() -> None:
    projection, order_record = _projection_with_event()

    assert projection.order.id == order_record.id
    assert projection.customer.customer_id == order_record.customer_id
    assert projection.latest_shipment_event is not None
    assert projection.latest_shipment_event.order_id == projection.order.id
    assert {field.name for field in fields(projection.customer)} == {"customer_id", "name"}
    assert not hasattr(projection.customer, "email")


def test_overdue_projection_allows_order_without_a_shipment_event() -> None:
    projection = _projection_without_event()

    assert projection.latest_shipment_event is None


def test_overdue_projection_rejects_mismatched_customer_or_event_identity() -> None:
    projection, _ = _projection_with_event()
    wrong_id = UUID("00000000-0000-4000-8000-000000000099")

    with pytest.raises(ValueError, match="customer must belong"):
        OverdueOrderProjection(
            projection.order,
            CustomerSummary(wrong_id, "Fictional Unrelated Customer"),
            projection.latest_shipment_event,
        )
    with pytest.raises(ValueError, match="event must belong"):
        OverdueOrderProjection(
            projection.order,
            projection.customer,
            ShipmentEventSummary(
                wrong_id,
                wrong_id,
                ShipmentEventType("created"),
                EVALUATED_AT,
            ),
        )


@pytest.mark.parametrize("truncated", [False, True])
def test_timed_projection_page_preserves_evaluation_timestamp_and_page_state(
    truncated: bool,
) -> None:
    projection, _ = _projection_with_event()
    page = Page((projection,), truncated)
    timed: TimedPage[OverdueOrderProjection] = TimedPage(page, EVALUATED_AT)

    assert timed.page is page
    assert timed.page.rows == (projection,)
    assert timed.page.truncated is truncated
    assert timed.evaluated_at == EVALUATED_AT


def test_empty_timed_projection_page_retains_evaluated_at() -> None:
    timed: TimedPage[OverdueOrderProjection] = TimedPage(Page((), False), EVALUATED_AT)

    assert timed.page.rows == ()
    assert timed.page.truncated is False
    assert timed.evaluated_at == EVALUATED_AT


def test_overdue_port_returns_projection_and_has_no_caller_clock() -> None:
    parameters = signature(BusinessReadPort.overdue_orders).parameters
    hints = get_type_hints(BusinessReadPort.overdue_orders)

    assert set(parameters) == {"self", "customer_id", "limit"}
    assert "clock" not in parameters
    assert hints["return"] == TimedPage[OverdueOrderProjection]


def test_projection_maps_to_existing_overdue_tool_output_with_timed_page_clock() -> None:
    data = manifest()
    order_record = next(
        order
        for order in data.orders
        if order.status not in {"delivered", "cancelled"}
        and order.expected_delivery_at < EVALUATED_AT
    )
    customer_record = next(
        customer for customer in data.customers if customer.id == order_record.customer_id
    )
    order_summary = OrderSummary(
        order_record.id,
        order_record.customer_id,
        OrderStatus(order_record.status),
        order_record.created_at,
        order_record.expected_delivery_at,
    )
    projection = OverdueOrderProjection(
        order_summary,
        CustomerSummary(customer_record.id, customer_record.name),
        None,
    )
    timed: TimedPage[OverdueOrderProjection] = TimedPage(Page((projection,), False), EVALUATED_AT)
    seconds = overdue_seconds(order_record, clock=timed.evaluated_at)
    assert seconds is not None

    result = OverdueOrder(
        projection.order,
        projection.customer,
        projection.latest_shipment_event,
        is_overdue=True,
        overdue_seconds=seconds,
        days_overdue=seconds // 86400,
    )

    assert result.order.id == order_record.id
    assert result.customer.customer_id == order_record.customer_id
    assert result.is_overdue is True
    assert result.overdue_seconds == seconds
    assert result.days_overdue == seconds // 86400
