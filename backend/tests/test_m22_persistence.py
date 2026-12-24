"""Offline tests exercise the real PostgreSQL adapter through injected fakes."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

import psycopg
import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine import URL, Engine
from sqlalchemy.pool import NullPool

from nexus.domain.tool_contracts import (
    CUSTOMER_CANDIDATE_FETCH_LIMIT,
    CustomerResolutionKind,
    CustomerSelector,
    CustomerSelectorKind,
    OrderStatus,
)
from nexus.persistence import business_reads as reads
from nexus.persistence.business_reads import (
    PersistenceProgrammingError,
    PostgresBusinessReadAdapter,
    create_read_engine,
)
from nexus.ports.errors import RepositoryExecutionError, RepositoryTimeoutError

NOW = datetime(2026, 12, 15, 10, tzinfo=UTC)
CUSTOMER_ID = UUID("00000000-0000-4000-8000-000000000001")
OTHER_CUSTOMER_ID = UUID("00000000-0000-4000-8000-000000000002")
ORDER_ID = UUID("00000000-0000-4000-8000-000000000101")
EVENT_ID = UUID("00000000-0000-4000-8000-000000000201")
READ_URL = URL.create(
    "postgresql+psycopg",
    username="nexus_tool",
    host="127.0.0.1",
    port=5432,
    database="nexus_ai",
)


def _order_row(
    order_id: UUID = ORDER_ID,
    customer_id: UUID = CUSTOMER_ID,
    *,
    status: str = "pending",
    created_at: datetime = NOW,
    expected_delivery_at: datetime = NOW,
) -> dict[str, object]:
    return {
        "id": order_id,
        "customer_id": customer_id,
        "status": status,
        "created_at": created_at,
        "expected_delivery_at": expected_delivery_at,
    }


def _overdue_row(
    order_id: UUID | None = ORDER_ID,
    customer_id: UUID = CUSTOMER_ID,
    *,
    event_id: UUID | None = EVENT_ID,
    evaluated_at: datetime = NOW,
) -> dict[str, object]:
    if order_id is None:
        return {
            "evaluated_at": evaluated_at,
            "id": None,
            "customer_id": None,
            "status": None,
            "created_at": None,
            "expected_delivery_at": None,
            "projected_customer_id": None,
            "customer_name": None,
            "event_id": None,
            "event_order_id": None,
            "event_type": None,
            "event_occurred_at": None,
        }
    return {
        "evaluated_at": evaluated_at,
        **_order_row(
            order_id,
            customer_id,
            status="in_transit",
            created_at=datetime(2026, 12, 1, tzinfo=UTC),
            expected_delivery_at=datetime(2026, 12, 10, tzinfo=UTC),
        ),
        "projected_customer_id": customer_id,
        "customer_name": "Fictional Carrier",
        "event_id": event_id,
        "event_order_id": order_id if event_id is not None else None,
        "event_type": "in_transit" if event_id is not None else None,
        "event_occurred_at": datetime(2026, 12, 12, tzinfo=UTC) if event_id else None,
    }


class _FakeResult:
    def __init__(self, rows: Sequence[Mapping[str, Any]] | None = None) -> None:
        self._rows = rows or []

    def mappings(self) -> _FakeResult:
        return self

    def all(self) -> list[Mapping[str, Any]]:
        return list(self._rows)


class _FakeTransaction:
    def __init__(self, connection: _FakeConnection) -> None:
        self.connection = connection

    def __enter__(self) -> _FakeTransaction:
        self.connection.transaction_started = True
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.connection.transaction_result = "rollback" if exc_type is not None else "commit"


class _FakeConnection:
    def __init__(
        self,
        rows: list[Mapping[str, Any]] | None = None,
        failure: BaseException | None = None,
    ) -> None:
        self.rows = rows or []
        self.failure = failure
        self.commands: list[str] = []
        self.statement: object | None = None
        self.parameters: Mapping[str, object] = {}
        self.transaction_started = False
        self.transaction_result: str | None = None
        self.closed = False

    def __enter__(self) -> _FakeConnection:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.closed = True

    def begin(self) -> _FakeTransaction:
        return _FakeTransaction(self)

    def exec_driver_sql(self, statement: str) -> _FakeResult:
        self.commands.append(statement)
        return _FakeResult()

    def execute(self, statement: object, parameters: Mapping[str, object]) -> _FakeResult:
        self.parameters = parameters
        self.statement = statement
        sql_text = str(statement)
        if "set_config('statement_timeout'" in sql_text:
            return _FakeResult()
        if self.failure is not None:
            raise self.failure
        return _FakeResult(self.rows)


class _FakeEngine:
    def __init__(
        self,
        rows: Sequence[Mapping[str, object]] | None = None,
        failure: BaseException | None = None,
    ) -> None:
        self.url = READ_URL
        self.rows = cast(list[Mapping[str, Any]], list(rows or []))
        self.failure = failure
        self.connections: list[_FakeConnection] = []

    def connect(self) -> _FakeConnection:
        connection = _FakeConnection(self.rows, self.failure)
        self.connections.append(connection)
        return connection


def _adapter(
    rows: Sequence[Mapping[str, object]] | None = None,
    failure: BaseException | None = None,
) -> tuple[PostgresBusinessReadAdapter, _FakeEngine]:
    engine = _FakeEngine(rows, failure)
    return PostgresBusinessReadAdapter(cast(Engine, engine)), engine


def _query_statements(engine: _FakeEngine) -> list[object]:
    return [
        statement
        for connection in engine.connections
        if (statement := connection.statement) is not None
    ]


def test_import_and_adapter_construction_do_not_connect() -> None:
    engine = _FakeEngine()
    adapter = PostgresBusinessReadAdapter(cast(Engine, engine))

    assert adapter is not None
    assert engine.connections == []


def test_read_engine_is_local_tool_only_and_does_not_connect() -> None:
    engine = create_read_engine(READ_URL)
    try:
        assert isinstance(engine.pool, NullPool)
        assert engine.echo is False
        assert engine.hide_parameters is True
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "url",
    [
        URL.create(
            "postgresql+psycopg",
            username="postgres",
            host="127.0.0.1",
            port=5432,
            database="nexus_ai",
        ),
        URL.create(
            "postgresql+psycopg",
            username="nexus_tool",
            host="example.invalid",
            port=5432,
            database="nexus_ai",
        ),
        URL.create(
            "postgresql+psycopg",
            username="nexus_tool",
            host="127.0.0.1",
            port=5432,
            database="other",
        ),
        URL.create("sqlite", database="nexus_ai"),
    ],
)
def test_read_engine_rejects_wrong_identity_or_target(url: URL) -> None:
    with pytest.raises(ValueError, match="nexus_tool/nexus_ai"):
        create_read_engine(url)


def test_read_transaction_uses_repeatable_read_read_only_and_local_timeout() -> None:
    adapter, engine = _adapter([_order_row()])
    adapter.order(ORDER_ID)
    connection = engine.connections[0]

    assert connection.commands == [reads.TRANSACTION_SETUP_SQL]
    assert connection.transaction_started is True
    assert connection.transaction_result == "commit"
    assert connection.parameters == {"order_id": ORDER_ID}
    assert connection.closed is True
    timeout_commands = [str(statement) for statement in _query_statements(engine)]
    assert len(timeout_commands) == 1


@pytest.mark.parametrize(
    "statement",
    [
        reads._PENDING_SQL,
        reads._ORDER_SQL,
        reads._CUSTOMER_SQL,
        reads._EVENTS_SQL,
        reads._RESOLVE_ID_SQL,
        reads._RESOLVE_EMAIL_SQL,
        reads._RESOLVE_NAME_SQL,
        reads._OVERDUE_SQL,
        reads._CUSTOMER_ORDERS_SQL,
    ],
)
def test_business_queries_compile_to_approved_views_with_explicit_projections(
    statement: sa.sql.elements.TextClause,
) -> None:
    dialect_factory = cast(Any, postgresql).dialect
    compiled = cast(Any, statement).compile(dialect=dialect_factory())
    sql_text = compiled.string.lower()

    assert any(
        view in sql_text
        for view in ("public.v_customers", "public.v_orders", "public.v_shipment_events")
    )
    assert "select *" not in sql_text
    assert "public.customers " not in sql_text
    assert "public.orders " not in sql_text
    assert "public.shipment_events " not in sql_text
    assert "public.audit_events" not in sql_text
    assert re.search(r"(?<![a-z_])select\s+[a-z]", sql_text)


def test_pending_query_is_bounded_ordered_and_binds_selector_and_limit() -> None:
    rows = [_order_row(ORDER_ID), _order_row(UUID(int=102)), _order_row(UUID(int=103))]
    adapter, engine = _adapter(rows)

    page = adapter.pending_orders(customer_id=CUSTOMER_ID, limit=2)
    query = cast(sa.sql.elements.TextClause, _query_statements(engine)[0])
    sql_text = query.text.lower()
    params = engine.connections[0].parameters

    assert len(page.rows) == 2
    assert page.truncated is True
    assert params == {"pending_status": "pending", "customer_id": CUSTOMER_ID, "fetch_limit": 3}
    assert "o.status = :pending_status" in sql_text
    assert "o.customer_id = :customer_id" in sql_text
    assert "order by o.created_at asc, o.id asc" in sql_text
    assert "limit :fetch_limit" in sql_text


@pytest.mark.parametrize(
    "count,expected_truncated", [(0, False), (1, False), (2, False), (3, True)]
)
def test_pending_exact_limit_and_sentinel(count: int, expected_truncated: bool) -> None:
    adapter, _ = _adapter([_order_row(UUID(int=100 + index)) for index in range(count)])

    result = adapter.pending_orders(customer_id=None, limit=2)

    assert len(result.rows) == min(count, 2)
    assert result.truncated is expected_truncated


def test_order_and_customer_absence_return_none_and_mapping_is_typed() -> None:
    absent, absent_engine = _adapter()
    assert absent.order(ORDER_ID) is None
    assert absent.customer(CUSTOMER_ID) is None
    assert len(absent_engine.connections) == 2

    adapter, _ = _adapter([_order_row()])
    record = adapter.order(ORDER_ID)
    assert record is not None
    assert record.id == ORDER_ID
    assert record.created_at.tzinfo is UTC


def test_shipment_events_are_ordered_and_truncated_at_limit_plus_one() -> None:
    rows = [
        {"id": UUID(int=210 + i), "order_id": ORDER_ID, "event_type": "created", "occurred_at": NOW}
        for i in range(3)
    ]
    adapter, engine = _adapter(rows)

    page = adapter.shipment_events(ORDER_ID, limit=2)
    query = cast(sa.sql.elements.TextClause, _query_statements(engine)[0])

    assert len(page.rows) == 2
    assert page.truncated is True
    assert "order by e.occurred_at desc, e.id desc" in query.text.lower()
    assert engine.connections[0].parameters == {"order_id": ORDER_ID, "fetch_limit": 3}


@pytest.mark.parametrize(
    ("selector", "sql_fragment"),
    [
        (CustomerSelector(CustomerSelectorKind.CUSTOMER_ID, CUSTOMER_ID), "c.id = :customer_id"),
        (
            CustomerSelector(CustomerSelectorKind.CUSTOMER_EMAIL, "unsafe' OR true --"),
            "lower(c.email) = lower(:selector)",
        ),
        (
            CustomerSelector(CustomerSelectorKind.CUSTOMER_NAME, "Fictional Carrier"),
            "lower(c.name) = lower(:selector)",
        ),
    ],
)
def test_customer_resolution_uses_bound_exact_matching(
    selector: CustomerSelector, sql_fragment: str
) -> None:
    row = {"id": CUSTOMER_ID, "name": "Fictional Carrier"}
    adapter, engine = _adapter([row])

    result = adapter.resolve_customer(selector)
    query = cast(sa.sql.elements.TextClause, _query_statements(engine)[0])

    assert result.kind is CustomerResolutionKind.UNIQUE
    assert result.customer is not None and result.customer.name == "Fictional Carrier"
    assert sql_fragment in query.text.lower()
    assert "unsafe' or true --" not in query.text.lower()
    if selector.kind is not CustomerSelectorKind.CUSTOMER_ID:
        assert engine.connections[0].parameters["selector"] == selector.value
        assert engine.connections[0].parameters["fetch_limit"] == CUSTOMER_CANDIDATE_FETCH_LIMIT
    assert "email" not in result.customer.__dataclass_fields__


@pytest.mark.parametrize(
    "count,kind,truncated",
    [
        (0, "not_found", False),
        (1, "unique", False),
        (2, "ambiguous_customer", False),
        (9, "ambiguous_customer", False),
        (10, "ambiguous_customer", False),
        (11, "ambiguous_customer", True),
    ],
)
def test_name_resolution_candidate_boundaries(count: int, kind: str, truncated: bool) -> None:
    rows = [{"id": UUID(int=index + 1), "name": "Fictional Match"} for index in range(count)]
    adapter, engine = _adapter(rows)
    selector = CustomerSelector(CustomerSelectorKind.CUSTOMER_NAME, "Fictional Match")

    result = adapter.resolve_customer(selector)

    assert result.kind.value == kind
    assert len(result.candidates) == min(count, 10)
    assert result.truncated is truncated
    assert engine.connections[0].parameters["fetch_limit"] == 11
    assert tuple(item.customer_id for item in result.candidates) == tuple(
        sorted((item.customer_id for item in result.candidates), key=str)
    )


@pytest.mark.parametrize("status", [None, OrderStatus("pending")])
def test_customer_orders_binds_resolved_customer_optional_status_and_sentinel(
    status: OrderStatus | None,
) -> None:
    rows = [_order_row(UUID(int=100 + index)) for index in range(3)]
    adapter, engine = _adapter(rows)

    page = adapter.customer_orders(CUSTOMER_ID, status=status, limit=2)
    query = cast(sa.sql.elements.TextClause, _query_statements(engine)[0])

    assert len(page.rows) == 2
    assert page.truncated is True
    assert engine.connections[0].parameters == {
        "customer_id": CUSTOMER_ID,
        "status": status,
        "fetch_limit": 3,
    }
    assert "order by o.created_at desc, o.id desc" in query.text.lower()


def test_overdue_empty_page_keeps_database_statement_timestamp() -> None:
    adapter, engine = _adapter([_overdue_row(None)])

    page = adapter.overdue_orders(customer_id=None, limit=5)
    query = cast(sa.sql.elements.TextClause, _query_statements(engine)[0])

    assert page.page.rows == ()
    assert page.page.truncated is False
    assert page.evaluated_at == NOW
    assert "statement_timestamp()" in query.text.lower()
    assert "o.expected_delivery_at < t.evaluated_at" in query.text.lower()
    assert "o.status not in (:delivered_status, :cancelled_status)" in query.text.lower()
    assert "order by o.expected_delivery_at asc, o.id asc" in query.text.lower()
    assert "left join lateral" in query.text.lower()
    assert engine.connections[0].parameters["fetch_limit"] == 6


def test_overdue_projection_maps_latest_event_and_identity() -> None:
    adapter, _ = _adapter([_overdue_row()])

    page = adapter.overdue_orders(customer_id=CUSTOMER_ID, limit=3)
    projection = page.page.rows[0]

    assert page.evaluated_at == NOW
    assert projection.order.id == ORDER_ID
    assert projection.customer.customer_id == CUSTOMER_ID
    assert projection.latest_shipment_event is not None
    assert projection.latest_shipment_event.id == EVENT_ID
    assert projection.latest_shipment_event.order_id == ORDER_ID


def test_overdue_projection_allows_no_event_and_truncates_primary_orders() -> None:
    rows = [
        _overdue_row(ORDER_ID, event_id=None),
        _overdue_row(UUID(int=102), event_id=UUID(int=202)),
    ]
    adapter, engine = _adapter(rows)

    page = adapter.overdue_orders(customer_id=None, limit=1)
    query = cast(sa.sql.elements.TextClause, _query_statements(engine)[0])

    assert len(page.page.rows) == 1
    assert page.page.truncated is True
    assert page.page.rows[0].latest_shipment_event is None
    assert engine.connections[0].parameters["fetch_limit"] == 2
    assert "limit :fetch_limit" in query.text.lower()
    assert query.text.lower().index("limit :fetch_limit") < query.text.lower().index(
        "left join lateral"
    )


def test_invalid_overdue_related_data_fails_without_partial_result() -> None:
    row = _overdue_row()
    row["projected_customer_id"] = OTHER_CUSTOMER_ID
    adapter, engine = _adapter([row])

    with pytest.raises(RepositoryExecutionError, match="Repository operation failed"):
        adapter.overdue_orders(customer_id=None, limit=1)
    assert engine.connections[0].closed is True


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("projected_customer_id", OTHER_CUSTOMER_ID),
        ("event_order_id", UUID(int=999)),
    ],
)
def test_overdue_related_identity_mismatch_fails_closed(field: str, value: UUID) -> None:
    row = _overdue_row()
    row[field] = value
    adapter, _ = _adapter([row])

    with pytest.raises(RepositoryExecutionError):
        adapter.overdue_orders(customer_id=None, limit=1)


def test_invalid_database_rows_fail_closed_and_release_connection() -> None:
    malformed = _order_row()
    malformed["status"] = "not-a-status"
    adapter, engine = _adapter([malformed])

    with pytest.raises(RepositoryExecutionError):
        adapter.order(ORDER_ID)
    assert engine.connections[0].closed is True
    assert engine.connections[0].transaction_result == "commit"


def test_execution_failure_rolls_back_and_has_safe_message() -> None:
    adapter, engine = _adapter(failure=psycopg.OperationalError("secret params and SQL"))

    with pytest.raises(RepositoryExecutionError) as raised:
        adapter.order(ORDER_ID)

    assert str(raised.value) == "Repository operation failed"
    assert engine.connections[0].transaction_result == "rollback"
    assert engine.connections[0].closed is True


def test_connection_deadline_and_pool_timeout_map_to_repository_timeout() -> None:
    adapter, _ = _adapter(failure=psycopg.errors.ConnectionTimeout("private detail"))
    with pytest.raises(RepositoryTimeoutError, match="timed out"):
        adapter.order(ORDER_ID)

    adapter, _ = _adapter(failure=sa.exc.TimeoutError("private pool detail"))
    with pytest.raises(RepositoryTimeoutError, match="timed out"):
        adapter.order(ORDER_ID)


def test_ambiguous_postgres_query_cancellation_is_not_assumed_to_be_timeout() -> None:
    adapter, _ = _adapter(failure=psycopg.errors.QueryCanceled("statement canceled"))

    with pytest.raises(RepositoryExecutionError):
        adapter.order(ORDER_ID)


def test_programming_errors_propagate_and_cancellation_is_preserved() -> None:
    programming_error = sa.exc.ProgrammingError("fixed query", {}, Exception("syntax"))
    adapter, engine = _adapter(failure=programming_error)
    with pytest.raises(PersistenceProgrammingError, match="Repository statement is invalid"):
        adapter.order(ORDER_ID)
    assert engine.connections[0].closed is True

    cancellation = asyncio.CancelledError()
    adapter, engine = _adapter(failure=cancellation)
    with pytest.raises(asyncio.CancelledError):
        adapter.order(ORDER_ID)
    assert engine.connections[0].transaction_result == "rollback"
    assert engine.connections[0].closed is True


@pytest.mark.parametrize("limit", [0, 51, True])
def test_invalid_limits_fail_before_connecting(limit: int) -> None:
    adapter, engine = _adapter()

    with pytest.raises(ValueError, match="limit"):
        adapter.pending_orders(customer_id=None, limit=limit)
    assert engine.connections == []
