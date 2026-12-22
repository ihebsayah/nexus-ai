"""Offline tests for the M2.1-R1 database-clock contract amendment."""

from datetime import UTC, datetime, timedelta
from inspect import signature
from typing import get_type_hints

import pytest

from nexus.domain.order_rules import Page, TimedPage, overdue_orders, overdue_seconds
from nexus.domain.seed_data import ANCHOR, OrderRecord, manifest
from nexus.domain.tool_contracts import OverdueOrderProjection, ToolMetadata
from nexus.ports.contracts import BusinessReadPort


def test_timed_page_requires_aware_time_and_normalizes_to_utc() -> None:
    offset_time = datetime.fromisoformat("2026-11-08T15:00:00+03:00")
    result: TimedPage[OrderRecord] = TimedPage(Page((), False), offset_time)

    assert result.page == Page((), False)
    assert result.evaluated_at == ANCHOR
    assert result.evaluated_at.tzinfo is UTC
    with pytest.raises(ValueError, match="timezone-aware"):
        TimedPage(Page((), False), datetime(2026, 11, 8, 12))
    with pytest.raises(TypeError):
        TimedPage(Page((), False))  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("rows", "truncated"),
    [
        ((), False),
        ((manifest().orders[0],), False),
        ((manifest().orders[0],), True),
    ],
)
def test_timed_page_preserves_empty_rows_and_truncation(
    rows: tuple[OrderRecord, ...], truncated: bool
) -> None:
    page = Page(rows, truncated)
    result = TimedPage(page, ANCHOR)

    assert result.page is page
    assert result.page.rows == rows
    assert result.page.truncated is truncated
    assert result.evaluated_at == ANCHOR


def test_overdue_port_requires_database_timestamp_in_result_not_caller() -> None:
    parameters = signature(BusinessReadPort.overdue_orders).parameters
    hints = get_type_hints(BusinessReadPort.overdue_orders)

    assert set(parameters) == {"self", "customer_id", "limit"}
    assert "clock" not in parameters
    assert hints["return"] == TimedPage[OverdueOrderProjection]


def test_one_evaluation_timestamp_drives_filter_duration_and_metadata() -> None:
    orders = manifest().orders
    evaluation = ANCHOR

    filtered = overdue_orders(orders, clock=evaluation, limit=1)
    timed = TimedPage(filtered, evaluation)
    assert timed.page.truncated is True
    assert len(timed.page.rows) == 1

    order = timed.page.rows[0]
    duration = overdue_seconds(order, clock=timed.evaluated_at)
    assert duration is not None
    assert order.expected_delivery_at < timed.evaluated_at
    assert duration == int((timed.evaluated_at - order.expected_delivery_at).total_seconds())

    metadata = ToolMetadata(
        row_count=len(timed.page.rows),
        truncated=timed.page.truncated,
        evaluated_at=timed.evaluated_at,
    )
    assert metadata.evaluated_at == timed.evaluated_at
    assert metadata.truncated is timed.page.truncated


def test_database_clock_boundary_and_terminal_status_rules_are_unchanged() -> None:
    orders = manifest().orders
    exactly_due = next(order for order in orders if order.expected_delivery_at == ANCHOR)
    one_second_overdue = next(
        order for order in orders if order.expected_delivery_at == ANCHOR - timedelta(seconds=1)
    )
    page = overdue_orders(orders, clock=ANCHOR)
    timed = TimedPage(page, ANCHOR)

    assert exactly_due not in timed.page.rows
    assert one_second_overdue in timed.page.rows
    assert overdue_seconds(one_second_overdue, clock=timed.evaluated_at) == 1
    assert all(order.status not in {"delivered", "cancelled"} for order in timed.page.rows)


def test_empty_overdue_result_retains_its_evaluation_timestamp() -> None:
    before_all_orders = datetime(2026, 10, 1, tzinfo=UTC)
    result = TimedPage(
        overdue_orders(manifest().orders, clock=before_all_orders), before_all_orders
    )

    assert result.page.rows == ()
    assert result.page.truncated is False
    assert result.evaluated_at == before_all_orders


def test_existing_read_port_operations_and_error_contract_remain() -> None:
    assert {
        "pending_orders",
        "order",
        "customer",
        "shipment_events",
        "resolve_customer",
        "customer_orders",
    }.issubset(vars(BusinessReadPort))
