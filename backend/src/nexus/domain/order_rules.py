"""Bounded pure business rules; no SQL, tools, API or implicit clock."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from nexus.domain.seed_data import STATUSES, CustomerRecord, EventRecord, OrderRecord


@dataclass(frozen=True)
class Page[T]:
    rows: tuple[T, ...]
    truncated: bool


@dataclass(frozen=True)
class TimedPage[T]:
    """A bounded page and the authoritative timestamp used to evaluate it."""

    page: Page[T]
    evaluated_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.page, Page):
            raise ValueError("page must be a Page")
        if (
            not isinstance(self.evaluated_at, datetime)
            or self.evaluated_at.tzinfo is None
            or self.evaluated_at.utcoffset() is None
        ):
            raise ValueError("evaluated_at must be a timezone-aware datetime")
        object.__setattr__(self, "evaluated_at", self.evaluated_at.astimezone(UTC))


def page[T](rows: Sequence[T], limit: int = 20) -> Page[T]:
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("Limit must be an integer from 1 to 50")
    return Page(tuple(rows[:limit]), len(rows) > limit)


def resolve_customer(
    customers: Sequence[CustomerRecord],
    *,
    customer_id: UUID | None = None,
    customer_email: str | None = None,
    customer_name: str | None = None,
) -> tuple[CustomerRecord, ...]:
    """Zero/one/multiple matches mean not found/resolved/ambiguous; never guess."""
    if sum(value is not None for value in (customer_id, customer_email, customer_name)) != 1:
        raise ValueError("Exactly one customer selector required")
    if customer_id is not None and not isinstance(customer_id, UUID):
        raise ValueError("Customer ID must be UUID")
    for text in (customer_email, customer_name):
        if text is not None and (not isinstance(text, str) or not text.strip()):
            raise ValueError("Nonempty exact selector required")
    return tuple(
        row
        for row in customers
        if (
            (customer_id is not None and row.id == customer_id)
            or (customer_email is not None and row.email.lower() == customer_email.lower())
            or (customer_name is not None and row.name.lower() == customer_name.lower())
        )
    )


def pending_orders(
    orders: Sequence[OrderRecord],
    *,
    customer_id: UUID | None = None,
    limit: int = 20,
) -> Page[OrderRecord]:
    return page(
        sorted(
            (
                row
                for row in orders
                if row.status == "pending"
                and (customer_id is None or row.customer_id == customer_id)
            ),
            key=lambda row: (row.created_at, row.id),
        ),
        limit,
    )


def overdue_seconds(order: OrderRecord, *, clock: datetime) -> int | None:
    """Caller supplies database clock in future runtime code; strict equality is not overdue."""
    if clock.tzinfo is None or clock.utcoffset() is None:
        raise ValueError("Aware clock required")
    if order.status in {"delivered", "cancelled"} or order.expected_delivery_at >= clock:
        return None
    return int((clock - order.expected_delivery_at).total_seconds())


def overdue_orders(
    orders: Sequence[OrderRecord],
    *,
    clock: datetime,
    customer_id: UUID | None = None,
    limit: int = 20,
) -> Page[OrderRecord]:
    if clock.tzinfo is None or clock.utcoffset() is None:
        raise ValueError("Aware clock required")
    return page(
        sorted(
            (
                row
                for row in orders
                if (
                    (customer_id is None or row.customer_id == customer_id)
                    and overdue_seconds(row, clock=clock) is not None
                )
            ),
            key=lambda row: (row.expected_delivery_at, row.id),
        ),
        limit,
    )


def customer_history(
    orders: Sequence[OrderRecord],
    customer_id: UUID,
    *,
    status: str | None = None,
    limit: int = 20,
) -> Page[OrderRecord]:
    if status is not None and status not in STATUSES:
        raise ValueError("Unknown order status")
    return page(
        sorted(
            (
                row
                for row in orders
                if row.customer_id == customer_id and (status is None or row.status == status)
            ),
            key=lambda row: (row.created_at, row.id),
            reverse=True,
        ),
        limit,
    )


def event_history(
    events: Sequence[EventRecord],
    order_id: UUID,
    *,
    limit: int = 20,
) -> Page[EventRecord]:
    return page(
        sorted(
            (row for row in events if row.order_id == order_id),
            key=lambda row: (row.occurred_at, row.id),
            reverse=True,
        ),
        limit,
    )
