"""Owner-opt-in, read-only PostgreSQL integration checks for M2.2B."""

from __future__ import annotations

import os
import stat
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.engine import URL, Engine

from nexus.application.error_mapping import tool_error_for_repository_failure
from nexus.domain import order_rules
from nexus.domain.seed_data import EventRecord, manifest
from nexus.domain.tool_contracts import (
    CustomerResolutionKind,
    CustomerSelector,
    CustomerSelectorKind,
    ErrorCode,
    OrderStatus,
)
from nexus.persistence.business_reads import PostgresBusinessReadAdapter, create_read_engine
from nexus.persistence.security_admin import schema_fingerprint
from nexus.ports.errors import RepositoryTimeoutError

ROOT = Path(__file__).resolve().parents[2]
RUNTIME_FILE = ROOT / "infra/.env.runtime"
EXPECTED_CLUSTER_ID = "7705524319955709990"
EXPECTED_SCHEMA_FINGERPRINT = "8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6"

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        os.environ.get("NEXUS_M22_ALLOW_DB_READS") != "1",
        reason="M2.2B live PostgreSQL reads require NEXUS_M22_ALLOW_DB_READS=1",
    ),
]


def _tool_engine() -> Engine:
    if RUNTIME_FILE.is_symlink() or not RUNTIME_FILE.is_file():
        pytest.fail("M2.2B runtime credential file is unavailable or unsafe")
    if stat.S_IMODE(RUNTIME_FILE.stat().st_mode) != 0o600:
        pytest.fail("M2.2B runtime credential file permissions are not 0600")
    ignored = subprocess.run(
        ["git", "check-ignore", "--quiet", "--", str(RUNTIME_FILE)],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", str(RUNTIME_FILE)],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    if ignored.returncode != 0 or tracked.returncode == 0:
        pytest.fail("M2.2B runtime credential file must be ignored and untracked")

    approved_keys = {
        "NEXUS_DB_HOST",
        "NEXUS_DB_PORT",
        "NEXUS_DB_NAME",
        "NEXUS_DB_TOOL",
        "NEXUS_DB_TOOL_PASSWORD",
    }
    values: dict[str, str] = {}
    for line in RUNTIME_FILE.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition("=")
        if separator and key in approved_keys:
            values[key] = value
    target = (
        values.get("NEXUS_DB_HOST"),
        values.get("NEXUS_DB_PORT"),
        values.get("NEXUS_DB_NAME"),
        values.get("NEXUS_DB_TOOL"),
    )
    if target != ("127.0.0.1", "5432", "nexus_ai", "nexus_tool"):
        pytest.fail("M2.2B runtime credential file does not name the approved target")
    password = values.get("NEXUS_DB_TOOL_PASSWORD")
    if not password or password == "replace-me":
        pytest.fail("M2.2B nexus_tool credential is absent or a placeholder")
    return create_read_engine(
        URL.create(
            "postgresql+psycopg",
            username="nexus_tool",
            password=password,
            host="127.0.0.1",
            port=5432,
            database="nexus_ai",
        )
    )


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    value = _tool_engine()
    try:
        yield value
    finally:
        value.dispose()


@pytest.fixture(scope="module")
def reads(engine: Engine) -> PostgresBusinessReadAdapter:
    return PostgresBusinessReadAdapter(engine)


@contextmanager
def _read_transaction(engine: Engine) -> Iterator[sa.Connection]:
    with engine.connect() as connection, connection.begin():
        connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        yield connection


def _check(condition: bool, label: str) -> None:
    if not condition:
        pytest.fail(f"M2.2B live verification failed: {label}")


def test_database_identity_schema_and_revision_visibility(engine: Engine) -> None:
    with _read_transaction(engine) as connection:
        identity = connection.exec_driver_sql(
            "SELECT current_database(), session_user, current_user, "
            "inet_server_addr()::text, inet_server_port(), "
            "current_setting('server_version_num')::int"
        ).one()
        _check(
            tuple(identity[:5]) == ("nexus_ai", "nexus_tool", "nexus_tool", "127.0.0.1", 5432)
            and identity[5] // 10000 == 16,
            "database, role, loopback binding, or PostgreSQL major version mismatch",
        )
        views = connection.exec_driver_sql(
            "SELECT c.relname, c.relkind, has_table_privilege(current_user, c.oid, 'SELECT') "
            "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relname IN "
            "('v_customers', 'v_orders', 'v_shipment_events') ORDER BY c.relname"
        ).all()
        _check(
            tuple((row[0], row[1], row[2]) for row in views)
            == (
                ("v_customers", "v", True),
                ("v_orders", "v", True),
                ("v_shipment_events", "v", True),
            ),
            "approved view inventory or SELECT access mismatch",
        )
        _check(
            schema_fingerprint(connection) == EXPECTED_SCHEMA_FINGERPRINT,
            "readable schema fingerprint mismatch",
        )


def test_alembic_revision_when_visible(engine: Engine) -> None:
    with _read_transaction(engine) as connection:
        migration_read = connection.exec_driver_sql(
            "SELECT has_table_privilege(current_user, 'public.alembic_version', 'SELECT')"
        ).scalar_one()
        if not migration_read:
            pytest.skip("nexus_tool cannot inspect public.alembic_version")
        revisions = (
            connection.exec_driver_sql("SELECT version_num FROM public.alembic_version")
            .scalars()
            .all()
        )
        _check(revisions == ["0001_initial_schema"], "Alembic revision mismatch")


def test_cluster_identifier_is_visible_when_authorized(engine: Engine) -> None:
    with _read_transaction(engine) as connection:
        can_read = connection.exec_driver_sql(
            "SELECT has_function_privilege(current_user, "
            "to_regprocedure('pg_catalog.pg_control_system()'), 'EXECUTE')"
        ).scalar_one()
        if not can_read:
            pytest.skip("nexus_tool cannot inspect PostgreSQL system_identifier")
        observed = connection.exec_driver_sql(
            "SELECT system_identifier::text FROM pg_catalog.pg_control_system()"
        ).scalar_one()
        _check(observed == EXPECTED_CLUSTER_ID, "PostgreSQL cluster identifier mismatch")


def test_customer_resolution_matches_seed_without_returning_email(
    reads: PostgresBusinessReadAdapter,
) -> None:
    data = manifest()
    for customer in data.customers:
        by_id = reads.resolve_customer(
            CustomerSelector(CustomerSelectorKind.CUSTOMER_ID, customer.id)
        )
        _check(
            by_id.kind is CustomerResolutionKind.UNIQUE
            and by_id.customer is not None
            and by_id.customer.customer_id == customer.id
            and by_id.customer.name == customer.name,
            "UUID customer resolution mismatch",
        )
        summary = by_id.customer
        if summary is None:
            pytest.fail("UUID customer resolution returned no summary")
        _check("email" not in summary.__dataclass_fields__, "email leaked in summary")
        by_email = reads.resolve_customer(
            CustomerSelector(CustomerSelectorKind.CUSTOMER_EMAIL, customer.email)
        )
        by_email_case = reads.resolve_customer(
            CustomerSelector(CustomerSelectorKind.CUSTOMER_EMAIL, customer.email.swapcase())
        )
        _check(
            by_email.kind is CustomerResolutionKind.UNIQUE
            and by_email.customer is not None
            and by_email.customer.customer_id == customer.id
            and by_email_case.kind is CustomerResolutionKind.UNIQUE
            and by_email_case.customer is not None
            and by_email_case.customer.customer_id == customer.id,
            "exact case-insensitive email resolution mismatch",
        )
    unknown = UUID(int=0)
    _check(
        reads.resolve_customer(CustomerSelector(CustomerSelectorKind.CUSTOMER_ID, unknown)).kind
        is CustomerResolutionKind.NOT_FOUND,
        "unknown UUID did not resolve to not-found",
    )
    _check(
        reads.resolve_customer(
            CustomerSelector(CustomerSelectorKind.CUSTOMER_EMAIL, "missing@example.invalid")
        ).kind
        is CustomerResolutionKind.NOT_FOUND,
        "unknown email did not resolve to not-found",
    )
    _check(
        reads.resolve_customer(
            CustomerSelector(CustomerSelectorKind.CUSTOMER_NAME, "missing fictional name")
        ).kind
        is CustomerResolutionKind.NOT_FOUND,
        "unknown name did not resolve to not-found",
    )
    matching = [
        customer
        for customer in data.customers
        if customer.name.casefold() == "fictional comet freight"
    ]
    _check(len(matching) == 2, "manifest no longer contains the reviewed name ambiguity")
    ambiguous = reads.resolve_customer(
        CustomerSelector(CustomerSelectorKind.CUSTOMER_NAME, matching[0].name.swapcase())
    )
    expected_ids = tuple(sorted((customer.id for customer in matching), key=str))
    _check(
        ambiguous.kind is CustomerResolutionKind.AMBIGUOUS
        and ambiguous.customer is None
        and tuple(item.customer_id for item in ambiguous.candidates) == expected_ids
        and ambiguous.truncated is False,
        "two-name ambiguity or UUID ordering mismatch",
    )
    for customer in data.customers:
        if customer.name.casefold() != "fictional comet freight":
            unique = reads.resolve_customer(
                CustomerSelector(CustomerSelectorKind.CUSTOMER_NAME, customer.name.upper())
            )
            _check(
                unique.kind is CustomerResolutionKind.UNIQUE
                and unique.customer is not None
                and unique.customer.customer_id == customer.id,
                "exact case-insensitive unique name resolution mismatch",
            )
    for selector in ("missing%", "missing_", "x' OR TRUE --"):
        result = reads.resolve_customer(
            CustomerSelector(CustomerSelectorKind.CUSTOMER_NAME, selector)
        )
        _check(result.kind is CustomerResolutionKind.NOT_FOUND, "special selector was not literal")


def test_case_insensitive_email_ambiguity_is_excluded_by_unique_index(engine: Engine) -> None:
    with _read_transaction(engine) as connection:
        definition = connection.exec_driver_sql(
            "SELECT i.indisunique, pg_get_indexdef(i.indexrelid) "
            "FROM pg_index i JOIN pg_class c ON c.oid = i.indrelid "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "JOIN pg_class ix ON ix.oid = i.indexrelid "
            "WHERE n.nspname = 'public' AND c.relname = 'customers' "
            "AND ix.relname = 'customers_email_lower_uidx'"
        ).one_or_none()
        _check(
            definition is not None
            and definition[0] is True
            and "lower(email)" in definition[1].lower(),
            "case-insensitive unique email index is absent or changed",
        )


def test_pending_orders_and_pagination_match_manifest(
    reads: PostgresBusinessReadAdapter,
) -> None:
    data = manifest()
    expected = order_rules.pending_orders(data.orders)
    actual = reads.pending_orders(customer_id=None, limit=50)
    _check(
        tuple(actual.rows) == expected.rows and actual.truncated is False, "pending result mismatch"
    )
    small = reads.pending_orders(customer_id=None, limit=2)
    _check(
        small.rows == expected.rows[:2] and small.truncated is (len(expected.rows) > 2),
        "pending pagination mismatch",
    )
    customer_id = expected.rows[0].customer_id
    scoped_expected = order_rules.pending_orders(data.orders, customer_id=customer_id)
    scoped = reads.pending_orders(customer_id=customer_id, limit=50)
    _check(tuple(scoped.rows) == scoped_expected.rows, "customer-scoped pending result mismatch")
    empty_customer = next(
        customer.id
        for customer in data.customers
        if customer.id not in {row.customer_id for row in data.orders}
    )
    _check(
        reads.pending_orders(customer_id=empty_customer, limit=2).rows == (),
        "empty pending result mismatch",
    )
    for row in actual.rows:
        _check(
            row.created_at.utcoffset() is not None and row.created_at.tzinfo is not None,
            "pending timestamp is naive",
        )


def test_order_customer_and_shipment_event_reads_match_manifest(
    reads: PostgresBusinessReadAdapter,
) -> None:
    data = manifest()
    customer_by_id = {customer.id: customer for customer in data.customers}
    order_by_id = {order.id: order for order in data.orders}
    _check(reads.order(UUID(int=0)) is None, "unknown order was not absent")
    _check(reads.customer(UUID(int=0)) is None, "unknown customer was not absent")
    events_by_order: dict[UUID, list[EventRecord]] = {}
    for row in data.shipment_events:
        events_by_order.setdefault(row.order_id, []).append(row)
    multi_order_id = next(
        order_id for order_id, events in events_by_order.items() if len(events) > 1
    )
    empty_order_id = next(order.id for order in data.orders if order.id not in events_by_order)
    for order_id, expected_order in order_by_id.items():
        actual_order = reads.order(order_id)
        _check(actual_order == expected_order, "order retrieval mismatch")
        expected_customer = customer_by_id[expected_order.customer_id]
        actual_customer = reads.customer(expected_order.customer_id)
        _check(
            actual_customer is not None
            and actual_customer.customer_id == expected_customer.id
            and actual_customer.name == expected_customer.name,
            "associated customer summary mismatch",
        )
        expected_events = order_rules.event_history(data.shipment_events, order_id)
        actual_events = reads.shipment_events(order_id, limit=50)
        _check(tuple(actual_events.rows) == expected_events.rows, "shipment history mismatch")
    small = reads.shipment_events(multi_order_id, limit=2)
    expected_small = order_rules.event_history(data.shipment_events, multi_order_id, limit=2)
    _check(
        small.rows == expected_small.rows and small.truncated == expected_small.truncated,
        "event pagination mismatch",
    )
    _check(
        reads.shipment_events(empty_order_id, limit=2).rows == (), "empty shipment history mismatch"
    )


def test_overdue_timestamp_projections_and_order_level_pagination(
    engine: Engine,
    reads: PostgresBusinessReadAdapter,
) -> None:
    data = manifest()
    before = sa.select(sa.func.statement_timestamp())
    _before: Any
    # Independent observations corroborate server ownership; they need not equal the adapter value.
    with engine.connect() as connection:
        _before = connection.execute(before).scalar_one()
    full = reads.overdue_orders(customer_id=None, limit=50)
    with engine.connect() as connection:
        after = connection.execute(before).scalar_one()
    _check(full.evaluated_at.tzinfo is not None, "database evaluation timestamp is naive")
    _check(
        _before <= full.evaluated_at <= after, "evaluation timestamp is outside server observations"
    )
    expected = order_rules.overdue_orders(data.orders, clock=full.evaluated_at)
    actual_ids = tuple(row.order.id for row in full.page.rows)
    _check(
        actual_ids == tuple(row.id for row in expected.rows),
        "overdue eligibility or ordering mismatch",
    )
    _check(full.page.truncated is False, "full overdue read unexpectedly truncated")
    events = data.shipment_events
    customer_by_id = {customer.id: customer for customer in data.customers}
    for projection in full.page.rows:
        order = next(row for row in data.orders if row.id == projection.order.id)
        _check(
            projection.order.expected_delivery_at < full.evaluated_at,
            "returned order is not strictly overdue",
        )
        _check(order.status not in {"delivered", "cancelled"}, "terminal order returned as overdue")
        customer = customer_by_id[order.customer_id]
        _check(
            projection.customer.customer_id == customer.id
            and projection.customer.name == customer.name
            and "email" not in projection.customer.__dataclass_fields__,
            "overdue customer projection mismatch or email exposed",
        )
        expected_latest = order_rules.event_history(events, order.id, limit=1).rows
        actual_latest = projection.latest_shipment_event
        _check(
            (actual_latest is None and not expected_latest)
            or (
                actual_latest is not None
                and bool(expected_latest)
                and actual_latest.id == expected_latest[0].id
                and actual_latest.order_id == order.id
            ),
            "latest shipment event mismatch",
        )
    small = reads.overdue_orders(customer_id=None, limit=2)
    _check(
        small.evaluated_at.tzinfo is not None, "truncated overdue page lost evaluation timestamp"
    )
    _check(small.page.rows == full.page.rows[:2], "overdue order-level page mismatch")
    _check(small.page.truncated is (len(full.page.rows) > 2), "overdue truncation mismatch")
    scoped_id = expected.rows[0].customer_id if expected.rows else data.customers[0].id
    scoped = reads.overdue_orders(customer_id=scoped_id, limit=50)
    scoped_expected = order_rules.overdue_orders(
        data.orders, clock=scoped.evaluated_at, customer_id=scoped_id
    )
    _check(
        tuple(row.order.id for row in scoped.page.rows)
        == tuple(row.id for row in scoped_expected.rows),
        "customer-scoped overdue mismatch",
    )


def test_exact_timestamp_boundary_uses_strict_comparison(engine: Engine) -> None:
    with _read_transaction(engine) as connection:
        result = connection.exec_driver_sql(
            "SELECT TIMESTAMPTZ '2026-12-01T00:00:00Z' < TIMESTAMPTZ '2026-12-01T00:00:00Z', "
            "TIMESTAMPTZ '2026-11-30T23:59:59.999999Z' < TIMESTAMPTZ '2026-12-01T00:00:00Z'"
        ).one()
        _check(result == (False, True), "PostgreSQL strict timestamp comparison mismatch")


def test_customer_history_matches_manifest_and_status_filters(
    reads: PostgresBusinessReadAdapter,
) -> None:
    data = manifest()
    for customer in data.customers:
        expected = order_rules.customer_history(data.orders, customer.id)
        actual = reads.customer_orders(customer.id, status=None, limit=50)
        _check(
            tuple(actual.rows) == expected.rows and actual.truncated is False,
            "customer history mismatch",
        )
        for status in {row.status for row in expected.rows}:
            filtered_expected = order_rules.customer_history(
                data.orders, customer.id, status=status
            )
            filtered = reads.customer_orders(customer.id, status=OrderStatus(status), limit=50)
            _check(
                tuple(filtered.rows) == filtered_expected.rows, "customer status history mismatch"
            )
    customer_id_for_page = next(
        row.customer_id
        for row in data.orders
        if len(order_rules.customer_history(data.orders, row.customer_id).rows) > 2
    )
    all_orders = order_rules.customer_history(data.orders, customer_id_for_page)
    page = reads.customer_orders(customer_id_for_page, status=None, limit=2)
    _check(
        page.rows == all_orders.rows[:2] and page.truncated is (len(all_orders.rows) > 2),
        "customer history pagination mismatch",
    )


def test_runtime_privileges_are_read_only_and_scoped(engine: Engine) -> None:
    with _read_transaction(engine) as connection:
        role = connection.exec_driver_sql(
            "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolinherit, rolreplication, "
            "rolbypassrls FROM pg_roles WHERE rolname = current_user"
        ).one()
        _check(
            tuple(role) == (True, False, False, False, False, False, False),
            "nexus_tool role attributes mismatch",
        )
        memberships = (
            connection.exec_driver_sql(
                "SELECT r.rolname FROM pg_auth_members m "
                "JOIN pg_roles r ON r.oid = m.roleid "
                "JOIN pg_roles member ON member.oid = m.member "
                "WHERE member.rolname = current_user AND r.rolname IN ('nexus_owner', 'nexus_app')"
            )
            .scalars()
            .all()
        )
        _check(not memberships, "nexus_tool has privileged role membership")
        _check(
            connection.exec_driver_sql(
                "SELECT has_schema_privilege(current_user, 'public', 'CREATE')"
            ).scalar_one()
            is False,
            "nexus_tool can create objects in public",
        )
        base_relations = (
            "public.customers",
            "public.orders",
            "public.shipment_events",
            "public.audit_events",
        )
        for relation in base_relations:
            for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES"):
                effective = connection.exec_driver_sql(
                    "SELECT has_table_privilege(current_user, :relation, :privilege)",
                    {"relation": relation, "privilege": privilege},
                ).scalar_one()
                _check(effective is False, "prohibited table privilege is present")
            for privilege in ("INSERT", "UPDATE", "REFERENCES"):
                effective = connection.exec_driver_sql(
                    "SELECT has_any_column_privilege(current_user, :relation, :privilege)",
                    {"relation": relation, "privilege": privilege},
                ).scalar_one()
                _check(effective is False, "prohibited column privilege is present")
            can_select_base = connection.exec_driver_sql(
                "SELECT has_table_privilege(current_user, :relation, 'SELECT') "
                "OR has_any_column_privilege(current_user, :relation, 'SELECT')",
                {"relation": relation},
            ).scalar_one()
            _check(can_select_base is False, "base-table read privilege is present")
        view_relations = ("public.v_customers", "public.v_orders", "public.v_shipment_events")
        for relation in view_relations:
            for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                effective = connection.exec_driver_sql(
                    "SELECT has_table_privilege(current_user, :relation, :privilege)",
                    {"relation": relation, "privilege": privilege},
                ).scalar_one()
                _check(effective is False, "write privilege exists on an approved view")
            for privilege in ("INSERT", "UPDATE"):
                effective = connection.exec_driver_sql(
                    "SELECT has_any_column_privilege(current_user, :relation, :privilege)",
                    {"relation": relation, "privilege": privilege},
                ).scalar_one()
                _check(effective is False, "column write privilege exists on an approved view")
        for privilege in ("USAGE", "SELECT", "UPDATE"):
            effective = connection.exec_driver_sql(
                "SELECT has_sequence_privilege(current_user, "
                "'public.audit_events_id_seq', :privilege)",
                {"privilege": privilege},
            ).scalar_one()
            _check(effective is False, "audit identity sequence privilege is present")
        _check(
            connection.exec_driver_sql(
                "SELECT has_database_privilege(current_user, current_database(), 'CREATE')"
            ).scalar_one()
            is False,
            "nexus_tool can create databases",
        )
        _check(
            connection.exec_driver_sql(
                "SELECT has_database_privilege(current_user, current_database(), 'TEMP')"
            ).scalar_one()
            is False,
            "nexus_tool can create temporary tables",
        )


def test_adapter_transaction_settings_and_nullpool_cleanup(engine: Engine) -> None:
    observations: list[tuple[str, str, str]] = []
    opened: list[int] = []
    closed: list[int] = []

    def on_connect(_dbapi_connection: object, _record: object) -> None:
        opened.append(1)

    def on_close(_dbapi_connection: object, _record: object) -> None:
        closed.append(1)

    def inspect_before_business_select(
        connection: sa.Connection,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: bool,
    ) -> None:
        if "FROM public.v_orders AS o" not in statement:
            return
        driver = connection.connection.driver_connection
        if driver is None:
            pytest.fail("Adapter transaction did not expose its active driver connection")
        with driver.cursor() as cursor:
            cursor.execute(
                "SELECT current_setting('transaction_isolation'), "
                "current_setting('transaction_read_only'), current_setting('statement_timeout')"
            )
            observations.append(tuple(cursor.fetchone()))

    event.listen(engine.pool, "connect", on_connect)
    event.listen(engine.pool, "close", on_close)
    event.listen(engine, "before_cursor_execute", inspect_before_business_select)
    try:
        result = PostgresBusinessReadAdapter(engine).order(manifest().orders[0].id)
        _check(result is not None, "instrumented ordinary adapter read failed")
    finally:
        event.remove(engine, "before_cursor_execute", inspect_before_business_select)
        event.remove(engine.pool, "connect", on_connect)
        event.remove(engine.pool, "close", on_close)
    _check(
        observations == [("repeatable read", "on", "1500ms")],
        "actual adapter transaction settings mismatch",
    )
    _check(len(opened) == len(closed) == 1, "NullPool connection was not released exactly once")


def test_controlled_statement_timeout_classifies_as_db_timeout_and_releases_connection(
    engine: Engine,
) -> None:
    observed_driver: list[tuple[str, str | None]] = []
    opened: list[int] = []
    closed: list[int] = []

    def on_connect(_dbapi_connection: object, _record: object) -> None:
        opened.append(1)

    def on_close(_dbapi_connection: object, _record: object) -> None:
        closed.append(1)

    def replace_order_select(
        _connection: sa.Connection,
        _cursor: object,
        statement: str,
        parameters: Any,
        _context: object,
        _executemany: bool,
    ) -> tuple[str, Any]:
        if "FROM public.v_orders AS o" in statement:
            return "SELECT pg_sleep(2)", ()
        return statement, parameters

    def capture_failure(exception_context: Any) -> None:
        error = exception_context.original_exception
        observed_driver.append((type(error).__name__, getattr(error, "sqlstate", None)))

    event.listen(engine, "before_cursor_execute", replace_order_select, retval=True)
    event.listen(engine, "handle_error", capture_failure)
    event.listen(engine.pool, "connect", on_connect)
    event.listen(engine.pool, "close", on_close)
    try:
        with pytest.raises(RepositoryTimeoutError) as raised:
            PostgresBusinessReadAdapter(engine).order(manifest().orders[0].id)
        mapped = tool_error_for_repository_failure(raised.value)
        _check(
            mapped.code is ErrorCode.DB_TIMEOUT, "repository timeout mapped to the wrong tool error"
        )
    finally:
        event.remove(engine, "handle_error", capture_failure)
        event.remove(engine, "before_cursor_execute", replace_order_select)
        event.remove(engine.pool, "connect", on_connect)
        event.remove(engine.pool, "close", on_close)
    _check(
        observed_driver == [("QueryCanceled", "57014")],
        "PostgreSQL did not report the bounded statement timeout",
    )
    _check(
        len(opened) == len(closed) == 1,
        "timed-out adapter connection was not released exactly once",
    )
    followup = PostgresBusinessReadAdapter(engine).order(manifest().orders[0].id)
    _check(followup is not None, "ordinary read failed after timed-out transaction")
