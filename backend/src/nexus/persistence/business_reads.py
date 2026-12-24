"""Bounded, read-only PostgreSQL implementation of ``BusinessReadPort``.

The caller supplies an explicit SQLAlchemy engine. This module never reads
credential files and importing or constructing an adapter never opens a
connection.
"""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

import psycopg
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.engine import URL, Engine
from sqlalchemy.pool import NullPool

from nexus.domain.order_rules import Page, TimedPage
from nexus.domain.seed_data import EVENT_TYPES, STATUSES, EventRecord, OrderRecord
from nexus.domain.tool_contracts import (
    CUSTOMER_CANDIDATE_FETCH_LIMIT,
    CustomerResolution,
    CustomerSelector,
    CustomerSelectorKind,
    CustomerSummary,
    OrderStatus,
    OrderSummary,
    OverdueOrderProjection,
    ShipmentEventSummary,
    ShipmentEventType,
    customer_resolution_from_candidates,
)
from nexus.ports.contracts import BusinessReadPort
from nexus.ports.errors import RepositoryExecutionError, RepositoryTimeoutError

CONNECT_TIMEOUT_SECONDS = 1
STATEMENT_TIMEOUT = "1500ms"
TRANSACTION_SETUP_SQL = "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
SET_STATEMENT_TIMEOUT = sa.text("SELECT set_config('statement_timeout', :statement_timeout, true)")

_UUID = PGUUID(as_uuid=True)
_TEXT = sa.Text()
_INTEGER = sa.Integer()

_PENDING_SQL = sa.text(
    """SELECT o.id, o.customer_id, o.status, o.created_at, o.expected_delivery_at
       FROM public.v_orders AS o
       WHERE o.status = :pending_status
         AND (:customer_id IS NULL OR o.customer_id = :customer_id)
       ORDER BY o.created_at ASC, o.id ASC
       LIMIT :fetch_limit"""
).bindparams(
    sa.bindparam("pending_status", type_=_TEXT),
    sa.bindparam("customer_id", type_=_UUID),
    sa.bindparam("fetch_limit", type_=_INTEGER),
)

_ORDER_SQL = sa.text(
    """SELECT o.id, o.customer_id, o.status, o.created_at, o.expected_delivery_at
       FROM public.v_orders AS o
       WHERE o.id = :order_id
       LIMIT 1"""
).bindparams(sa.bindparam("order_id", type_=_UUID))

_CUSTOMER_SQL = sa.text(
    """SELECT c.id, c.name
       FROM public.v_customers AS c
       WHERE c.id = :customer_id
       LIMIT 1"""
).bindparams(sa.bindparam("customer_id", type_=_UUID))

_EVENTS_SQL = sa.text(
    """SELECT e.id, e.order_id, e.event_type, e.occurred_at
       FROM public.v_shipment_events AS e
       WHERE e.order_id = :order_id
       ORDER BY e.occurred_at DESC, e.id DESC
       LIMIT :fetch_limit"""
).bindparams(
    sa.bindparam("order_id", type_=_UUID),
    sa.bindparam("fetch_limit", type_=_INTEGER),
)

_RESOLVE_ID_SQL = sa.text(
    """SELECT c.id, c.name
       FROM public.v_customers AS c
       WHERE c.id = :customer_id
       ORDER BY c.id ASC
       LIMIT 1"""
).bindparams(sa.bindparam("customer_id", type_=_UUID))

_RESOLVE_EMAIL_SQL = sa.text(
    """SELECT c.id, c.name
       FROM public.v_customers AS c
       WHERE lower(c.email) = lower(:selector)
       ORDER BY c.id ASC
       LIMIT :fetch_limit"""
).bindparams(
    sa.bindparam("selector", type_=_TEXT),
    sa.bindparam("fetch_limit", type_=_INTEGER),
)

_RESOLVE_NAME_SQL = sa.text(
    """SELECT c.id, c.name
       FROM public.v_customers AS c
       WHERE lower(c.name) = lower(:selector)
       ORDER BY c.id ASC
       LIMIT :fetch_limit"""
).bindparams(
    sa.bindparam("selector", type_=_TEXT),
    sa.bindparam("fetch_limit", type_=_INTEGER),
)

_OVERDUE_SQL = sa.text(
    """WITH evaluated AS (
           SELECT statement_timestamp() AS evaluated_at
       ), eligible_orders AS (
           SELECT o.id, o.customer_id, o.status, o.created_at, o.expected_delivery_at
           FROM public.v_orders AS o
           CROSS JOIN evaluated AS t
           WHERE o.status NOT IN (:delivered_status, :cancelled_status)
             AND o.expected_delivery_at < t.evaluated_at
             AND (:customer_id IS NULL OR o.customer_id = :customer_id)
           ORDER BY o.expected_delivery_at ASC, o.id ASC
           LIMIT :fetch_limit
       ), projected AS (
           SELECT o.id, o.customer_id, o.status, o.created_at, o.expected_delivery_at,
                  c.id AS projected_customer_id, c.name AS customer_name,
                  latest.id AS event_id, latest.order_id AS event_order_id,
                  latest.event_type, latest.occurred_at AS event_occurred_at
           FROM eligible_orders AS o
           LEFT JOIN public.v_customers AS c ON c.id = o.customer_id
           LEFT JOIN LATERAL (
               SELECT e.id, e.order_id, e.event_type, e.occurred_at
               FROM public.v_shipment_events AS e
               WHERE e.order_id = o.id
               ORDER BY e.occurred_at DESC, e.id DESC
               LIMIT 1
           ) AS latest ON TRUE
       )
       SELECT t.evaluated_at,
              p.id, p.customer_id, p.status, p.created_at, p.expected_delivery_at,
              p.projected_customer_id, p.customer_name,
              p.event_id, p.event_order_id, p.event_type, p.event_occurred_at
       FROM evaluated AS t
       LEFT JOIN projected AS p ON TRUE
       ORDER BY p.expected_delivery_at ASC NULLS LAST, p.id ASC NULLS LAST"""
).bindparams(
    sa.bindparam("delivered_status", type_=_TEXT),
    sa.bindparam("cancelled_status", type_=_TEXT),
    sa.bindparam("customer_id", type_=_UUID),
    sa.bindparam("fetch_limit", type_=_INTEGER),
)

_CUSTOMER_ORDERS_SQL = sa.text(
    """SELECT o.id, o.customer_id, o.status, o.created_at, o.expected_delivery_at
       FROM public.v_orders AS o
       WHERE o.customer_id = :customer_id
         AND (:status IS NULL OR o.status = :status)
       ORDER BY o.created_at DESC, o.id DESC
       LIMIT :fetch_limit"""
).bindparams(
    sa.bindparam("customer_id", type_=_UUID),
    sa.bindparam("status", type_=_TEXT),
    sa.bindparam("fetch_limit", type_=_INTEGER),
)


class PersistenceMappingError(ValueError):
    """A row returned by an approved view violates the frozen domain shape."""


class PersistenceProgrammingError(RuntimeError):
    """A fixed repository statement or SQLAlchemy call is invalid; not a DB failure."""


def create_read_engine(url: URL) -> Engine:
    """Create an explicitly configured nexus_tool engine without connecting.

    Credentials are supplied by the caller in a SQLAlchemy URL. This helper
    accepts only the local application database and read identity, hides bound
    values from SQLAlchemy diagnostics, and disables pooling. The caller owns
    and must dispose the returned engine.
    """
    _validate_read_url(url)
    return sa.create_engine(
        url,
        poolclass=NullPool,
        hide_parameters=True,
        echo=False,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
    )


def _validate_read_url(url: object) -> None:
    if (
        not isinstance(url, URL)
        or url.drivername != "postgresql+psycopg"
        or url.username != "nexus_tool"
        or url.database != "nexus_ai"
        or url.host != "127.0.0.1"
        or url.port != 5432
    ):
        raise ValueError("Read engine requires the explicit local nexus_tool/nexus_ai target")


def _value(row: Mapping[str, Any], field: str) -> object:
    try:
        return row[field]
    except KeyError:
        raise PersistenceMappingError(
            "Database row does not match the approved projection"
        ) from None


def _uuid(row: Mapping[str, Any], field: str) -> UUID:
    value = _value(row, field)
    if not isinstance(value, UUID):
        raise PersistenceMappingError("Database UUID column has an invalid type")
    return value


def _text(row: Mapping[str, Any], field: str) -> str:
    value = _value(row, field)
    if not isinstance(value, str):
        raise PersistenceMappingError("Database text column has an invalid type")
    return value


def _instant(row: Mapping[str, Any], field: str) -> datetime:
    value = _value(row, field)
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise PersistenceMappingError("Database timestamp column must be timezone-aware")
    return value.astimezone(UTC)


def _order(row: Mapping[str, Any]) -> OrderRecord:
    status = _text(row, "status")
    if status not in STATUSES:
        raise PersistenceMappingError("Database order status is unsupported")
    created_at = _instant(row, "created_at")
    expected_delivery_at = _instant(row, "expected_delivery_at")
    if expected_delivery_at < created_at:
        raise PersistenceMappingError("Database order delivery timestamp precedes creation")
    return OrderRecord(
        _uuid(row, "id"),
        _uuid(row, "customer_id"),
        status,
        created_at,
        expected_delivery_at,
    )


def _customer(row: Mapping[str, Any]) -> CustomerSummary:
    return CustomerSummary(_uuid(row, "id"), _text(row, "name"))


def _event(row: Mapping[str, Any]) -> EventRecord:
    event_type = _text(row, "event_type")
    if event_type not in EVENT_TYPES:
        raise PersistenceMappingError("Database shipment event type is unsupported")
    return EventRecord(
        _uuid(row, "id"),
        _uuid(row, "order_id"),
        event_type,
        _instant(row, "occurred_at"),
    )


def _summary(order: OrderRecord) -> OrderSummary:
    return OrderSummary(
        order.id,
        order.customer_id,
        OrderStatus(order.status),
        order.created_at,
        order.expected_delivery_at,
    )


def _is_connection_timeout(error: BaseException) -> bool:
    current: BaseException | None = error
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        if isinstance(current, psycopg.errors.ConnectionTimeout):
            return True
        original = getattr(current, "orig", None)
        if isinstance(original, psycopg.errors.ConnectionTimeout):
            return True
        current = current.__cause__ or current.__context__
    return False


class PostgresBusinessReadAdapter:
    """One independent read-only transaction per repository operation.

    The engine supplies fresh SQLAlchemy ``Connection`` objects; this adapter
    owns and closes each connection. Multi-statement operations within one port call share a
    REPEATABLE READ snapshot; the overdue read is one statement so its timestamp,
    eligibility, order limit, and related rows share statement-level visibility.
    Separate port calls intentionally do not share a snapshot.
    """

    def __init__(self, engine: Engine) -> None:
        _validate_read_url(getattr(engine, "url", None))
        self._engine = engine

    def _read(
        self,
        statement: sa.sql.elements.TextClause,
        parameters: Mapping[str, object],
    ) -> list[Mapping[str, Any]]:
        try:
            connection = self._engine.connect()
            with connection as owned_connection, owned_connection.begin():
                owned_connection.exec_driver_sql(TRANSACTION_SETUP_SQL)
                owned_connection.execute(
                    SET_STATEMENT_TIMEOUT,
                    {"statement_timeout": STATEMENT_TIMEOUT},
                )
                rows = owned_connection.execute(statement, dict(parameters)).mappings().all()
                return [cast(Mapping[str, Any], row) for row in rows]
        except PersistenceMappingError:
            raise RepositoryExecutionError() from None
        except sa.exc.TimeoutError:
            raise RepositoryTimeoutError() from None
        except sa.exc.ProgrammingError:
            raise PersistenceProgrammingError("Repository statement is invalid") from None
        except sa.exc.DBAPIError as error:
            if _is_connection_timeout(error):
                raise RepositoryTimeoutError() from None
            raise RepositoryExecutionError() from None
        except sa.exc.StatementError:
            raise PersistenceProgrammingError("Repository execution call is invalid") from None
        except psycopg.errors.ConnectionTimeout:
            raise RepositoryTimeoutError() from None
        except psycopg.Error:
            raise RepositoryExecutionError() from None

    @staticmethod
    def _limit(limit: int) -> None:
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("Repository limit must be from 1 to 50")

    @staticmethod
    def _map_one[T](mapper: Callable[[Mapping[str, Any]], T], row: Mapping[str, Any]) -> T:
        try:
            return mapper(row)
        except PersistenceMappingError:
            raise RepositoryExecutionError() from None

    @staticmethod
    def _map_many[T](
        mapper: Callable[[Mapping[str, Any]], T], rows: list[Mapping[str, Any]]
    ) -> tuple[T, ...]:
        try:
            return tuple(mapper(row) for row in rows)
        except PersistenceMappingError:
            raise RepositoryExecutionError() from None

    def pending_orders(self, *, customer_id: UUID | None, limit: int) -> Page[OrderRecord]:
        self._limit(limit)
        if customer_id is not None and not isinstance(customer_id, UUID):
            raise ValueError("customer_id must be a UUID")
        rows = self._read(
            _PENDING_SQL,
            {"pending_status": "pending", "customer_id": customer_id, "fetch_limit": limit + 1},
        )
        records = self._map_many(_order, rows[:limit])
        if customer_id is not None and any(row.customer_id != customer_id for row in records):
            raise RepositoryExecutionError()
        return Page(records, len(rows) > limit)

    def order(self, order_id: UUID) -> OrderRecord | None:
        if not isinstance(order_id, UUID):
            raise ValueError("order_id must be a UUID")
        rows = self._read(_ORDER_SQL, {"order_id": order_id})
        if not rows:
            return None
        record = self._map_one(_order, rows[0])
        if record.id != order_id:
            raise RepositoryExecutionError()
        return record

    def customer(self, customer_id: UUID) -> CustomerSummary | None:
        if not isinstance(customer_id, UUID):
            raise ValueError("customer_id must be a UUID")
        rows = self._read(_CUSTOMER_SQL, {"customer_id": customer_id})
        if not rows:
            return None
        summary = self._map_one(_customer, rows[0])
        if summary.customer_id != customer_id:
            raise RepositoryExecutionError()
        return summary

    def shipment_events(self, order_id: UUID, *, limit: int) -> Page[EventRecord]:
        self._limit(limit)
        if not isinstance(order_id, UUID):
            raise ValueError("order_id must be a UUID")
        rows = self._read(_EVENTS_SQL, {"order_id": order_id, "fetch_limit": limit + 1})
        records = self._map_many(_event, rows[:limit])
        if any(event.order_id != order_id for event in records):
            raise RepositoryExecutionError()
        return Page(records, len(rows) > limit)

    def resolve_customer(self, selector: CustomerSelector) -> CustomerResolution:
        if not isinstance(selector, CustomerSelector):
            raise ValueError("selector must be a CustomerSelector")
        if selector.kind is CustomerSelectorKind.CUSTOMER_ID:
            rows = self._read(_RESOLVE_ID_SQL, {"customer_id": selector.value})
        elif selector.kind is CustomerSelectorKind.CUSTOMER_EMAIL:
            rows = self._read(
                _RESOLVE_EMAIL_SQL,
                {"selector": selector.value, "fetch_limit": CUSTOMER_CANDIDATE_FETCH_LIMIT},
            )
        elif selector.kind is CustomerSelectorKind.CUSTOMER_NAME:
            rows = self._read(
                _RESOLVE_NAME_SQL,
                {"selector": selector.value, "fetch_limit": CUSTOMER_CANDIDATE_FETCH_LIMIT},
            )
        else:
            raise ValueError("Unsupported customer selector kind")
        summaries = self._map_many(_customer, rows)
        try:
            return customer_resolution_from_candidates(summaries)
        except ValueError:
            raise RepositoryExecutionError() from None

    def overdue_orders(
        self, *, customer_id: UUID | None, limit: int
    ) -> TimedPage[OverdueOrderProjection]:
        self._limit(limit)
        if customer_id is not None and not isinstance(customer_id, UUID):
            raise ValueError("customer_id must be a UUID")
        rows = self._read(
            _OVERDUE_SQL,
            {
                "delivered_status": "delivered",
                "cancelled_status": "cancelled",
                "customer_id": customer_id,
                "fetch_limit": limit + 1,
            },
        )
        if not rows:
            raise RepositoryExecutionError()
        try:
            evaluated_at = _instant(rows[0], "evaluated_at")
            if any(_instant(row, "evaluated_at") != evaluated_at for row in rows[1:]):
                raise PersistenceMappingError("Overdue rows do not share one evaluation timestamp")
        except PersistenceMappingError:
            raise RepositoryExecutionError() from None
        projections: list[OverdueOrderProjection] = []
        for row in rows:
            try:
                row_id = _value(row, "id")
            except PersistenceMappingError:
                raise RepositoryExecutionError() from None
            if row_id is None:
                if len(rows) != 1:
                    raise RepositoryExecutionError()
                continue
            try:
                record = _order(row)
                customer = CustomerSummary(
                    _uuid(row, "projected_customer_id"),
                    _text(row, "customer_name"),
                )
                if customer.customer_id != record.customer_id:
                    raise PersistenceMappingError(
                        "Overdue projection customer identity does not match its order"
                    )
                event_value = _value(row, "event_id")
                event = None
                if event_value is not None:
                    event_row = {
                        "id": event_value,
                        "order_id": _value(row, "event_order_id"),
                        "event_type": _value(row, "event_type"),
                        "occurred_at": _value(row, "event_occurred_at"),
                    }
                    event_record = _event(event_row)
                    if event_record.order_id != record.id:
                        raise PersistenceMappingError(
                            "Overdue projection shipment identity does not match its order"
                        )
                    event = ShipmentEventSummary(
                        event_record.id,
                        event_record.order_id,
                        ShipmentEventType(event_record.event_type),
                        event_record.occurred_at,
                    )
                projections.append(OverdueOrderProjection(_summary(record), customer, event))
            except (PersistenceMappingError, ValueError):
                raise RepositoryExecutionError() from None
        page = Page(tuple(projections[:limit]), len(projections) > limit)
        return TimedPage(page, evaluated_at)

    def customer_orders(
        self, customer_id: UUID, *, status: OrderStatus | None, limit: int
    ) -> Page[OrderRecord]:
        self._limit(limit)
        if not isinstance(customer_id, UUID):
            raise ValueError("customer_id must be a UUID")
        if status is not None and status not in STATUSES:
            raise ValueError("Unsupported order status")
        rows = self._read(
            _CUSTOMER_ORDERS_SQL,
            {
                "customer_id": customer_id,
                "status": status,
                "fetch_limit": limit + 1,
            },
        )
        records = self._map_many(_order, rows[:limit])
        if any(row.customer_id != customer_id for row in records):
            raise RepositoryExecutionError()
        return Page(records, len(rows) > limit)


def create_business_read_adapter(engine: Engine) -> BusinessReadPort:
    """Return the concrete adapter behind the finalized repository protocol."""
    return PostgresBusinessReadAdapter(engine)
