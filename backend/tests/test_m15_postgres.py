"""Future opt-in checks. Collection/default execution never loads credentials or connects."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import URL, Connection
from sqlalchemy.pool import NullPool

from nexus.domain.seed_data import checksum, classify, validate
from nexus.persistence import security_admin as admin
from nexus.persistence import seed
from nexus.persistence.migration_settings import bootstrap_environment


@pytest.fixture
def seeded_database() -> Iterator[Connection]:
    if os.environ.get("NEXUS_M15_ALLOW_DB_READS") != "1":
        pytest.skip("M1.5 seeded read-only integration requires separate approval and opt-in")
    path = os.environ.get("NEXUS_M15_BOOTSTRAP_FILE")
    if not path:
        pytest.fail("Explicit private bootstrap path required")
    environment = bootstrap_environment({}, Path(path))
    engine = sa.create_engine(
        URL.create(
            "postgresql+psycopg",
            username="postgres",
            password=environment["NEXUS_MIGRATION_PASSWORD"],
            host="127.0.0.1",
            port=5432,
            database="nexus_ai",
        ),
        poolclass=NullPool,
        hide_parameters=True,
        echo=False,
        connect_args={"connect_timeout": 3},
    )
    try:
        with engine.connect() as connection, connection.begin():
            connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            seed.target_guard(connection)
            assert connection.exec_driver_sql("SHOW transaction_read_only").scalar_one() == "on"
            assert classify(seed.read_dataset(connection)) == "EXACT", (
                "Approved seeded EXACT required"
            )
            yield connection
    finally:
        engine.dispose()


def test_seeded_full_rows_and_schema(seeded_database: Connection) -> None:
    data = seed.read_dataset(seeded_database)
    validate(data)
    assert checksum(data) == "4aa0b0627f50a0e18c0a5120e4235e58e7d8deb3616d766a2698478500379daf"
    assert (len(data.customers), len(data.orders), len(data.shipment_events)) == (4, 9, 10)
    # Fingerprint guard covers exact constraints/index definitions; security guard covers all 22.
    for table, view, columns in (
        ("customers", "v_customers", "id,name,email"),
        ("orders", "v_orders", "id,customer_id,status,created_at,expected_delivery_at"),
        ("shipment_events", "v_shipment_events", "id,order_id,event_type,occurred_at"),
    ):
        projected = seeded_database.exec_driver_sql(
            f"SELECT {columns} FROM public.{view} ORDER BY id LIMIT 24"
        ).all()
        base = seeded_database.exec_driver_sql(
            f"SELECT {columns} FROM public.{table} ORDER BY id LIMIT 24"
        ).all()
        assert projected == base


def test_seeded_bound_read_queries(seeded_database: Connection) -> None:
    pending = (
        seeded_database.execute(
            sa.text(
                "SELECT id FROM public.v_orders WHERE status=:status "
                "ORDER BY created_at,id LIMIT :limit"
            ),
            {"status": "pending", "limit": 2},
        )
        .scalars()
        .all()
    )
    assert [str(value) for value in pending] == [
        "4861c531-784c-5a04-b190-0d24d837355e",
        "d0534de1-ede3-5be1-98a0-1b39a19a1602",
    ]
    overdue = (
        seeded_database.execute(
            sa.text(
                "SELECT id FROM public.v_orders WHERE status NOT IN (:delivered,:cancelled) "
                "AND expected_delivery_at < CAST(:anchor AS timestamptz) "
                "ORDER BY expected_delivery_at,id LIMIT :limit"
            ),
            {
                "delivered": "delivered",
                "cancelled": "cancelled",
                "anchor": "2026-11-08T12:00:00Z",
                "limit": 20,
            },
        )
        .scalars()
        .all()
    )
    assert [str(value) for value in overdue] == [
        "aec856ed-dda2-5017-b118-91ab5765bdc8",
        "d0534de1-ede3-5be1-98a0-1b39a19a1602",
        "c6acf29f-de43-5a5b-9448-86223ff8e7d7",
        "05107096-c183-5ca4-8816-e7760784c0df",
    ]


def test_seeded_customer_and_shipment_ordering(seeded_database: Connection) -> None:
    history = (
        seeded_database.execute(
            sa.text(
                "SELECT id FROM public.v_orders WHERE customer_id=CAST(:customer AS uuid) "
                "ORDER BY created_at DESC,id DESC LIMIT :limit"
            ),
            {"customer": "bcfdbbe8-f722-523e-964d-16e745c5be78", "limit": 20},
        )
        .scalars()
        .all()
    )
    assert [str(value) for value in history] == [
        "f330803f-2f37-54cc-95e2-7498b071ef0b",
        "c6acf29f-de43-5a5b-9448-86223ff8e7d7",
        "05107096-c183-5ca4-8816-e7760784c0df",
        "d0534de1-ede3-5be1-98a0-1b39a19a1602",
        "4861c531-784c-5a04-b190-0d24d837355e",
    ]
    events = (
        seeded_database.execute(
            sa.text(
                "SELECT id FROM public.v_shipment_events WHERE order_id=CAST(:order AS uuid) "
                "ORDER BY occurred_at DESC,id DESC LIMIT :limit"
            ),
            {"order": "c6acf29f-de43-5a5b-9448-86223ff8e7d7", "limit": 20},
        )
        .scalars()
        .all()
    )
    assert [str(value) for value in events] == [
        "51fd9492-2689-58ad-9447-1c2acb9655f0",
        "37a600bc-8bc4-53a1-aed6-23cf429493ed",
        "09a4ee2b-a3a8-5762-80a1-56c9dff28084",
        "5f87ef86-c162-5a6b-bc07-cf0d5498b992",
        "4a546456-c3a6-5627-823a-fc305fa2d4bd",
    ]


@pytest.fixture
def constraint_clone() -> Iterator[Connection]:
    if os.environ.get("NEXUS_M15_ALLOW_CONSTRAINT_WRITES") != "1":
        pytest.skip("Disposable M1.5 constraint DML needs separate approval and opt-in")
    path = os.environ.get("NEXUS_M15_BOOTSTRAP_FILE")
    if not path:
        pytest.fail("Explicit private bootstrap path required")
    environment = bootstrap_environment({}, Path(path))
    engine = sa.create_engine(
        URL.create(
            "postgresql+psycopg",
            username="postgres",
            password=environment["NEXUS_MIGRATION_PASSWORD"],
            host="127.0.0.1",
            port=5432,
            database="nexus_m15_checks",
        ),
        poolclass=NullPool,
        hide_parameters=True,
        echo=False,
        connect_args={"connect_timeout": 3},
    )
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.exec_driver_sql("SET LOCAL statement_timeout = '10s'")
                connection.exec_driver_sql("SET LOCAL lock_timeout = '3s'")
                identity = connection.exec_driver_sql(
                    "SELECT current_database(),session_user,current_user,"
                    "(SELECT system_identifier::text FROM pg_control_system()),"
                    "current_setting('server_version_num')::integer / 10000,"
                    "(SELECT rolsuper FROM pg_roles WHERE rolname=current_user),"
                    "pg_get_userbyid(datdba),shobj_description(oid,'pg_database') "
                    "FROM pg_database WHERE datname=current_database()"
                ).one()
                assert tuple(identity) == (
                    "nexus_m15_checks",
                    "postgres",
                    "postgres",
                    seed.APPROVED_CLUSTER,
                    16,
                    True,
                    "postgres",
                    "nexus-ai:m1.5-constraints-disposable",
                ), "Unmarked/wrong clone refuses before DML"
                admin.frozen_config()
                assert connection.exec_driver_sql(
                    "SELECT version_num FROM public.alembic_version"
                ).scalars().all() == ["0001_initial_schema"]
                assert admin.schema_fingerprint(connection) == seed.APPROVED_SCHEMA
                assert classify(seed.read_dataset(connection)) == "EXACT"
                assert (
                    connection.exec_driver_sql(
                        "SELECT EXISTS (SELECT 1 FROM pg_trigger WHERE NOT tgisinternal "
                        "AND tgrelid IN ('public.customers'::regclass,'public.orders'::regclass,"
                        "'public.shipment_events'::regclass)) OR EXISTS (SELECT 1 FROM pg_rewrite "
                        "WHERE ev_class IN ('public.customers'::regclass,'public.orders'::regclass,"
                        "'public.shipment_events'::regclass))"
                    ).scalar_one()
                    is False
                )
                yield connection
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "statement,sqlstate",
    [
        (
            "UPDATE public.orders SET customer_id='00000000-0000-0000-0000-000000000000' "
            "WHERE id='d0534de1-ede3-5be1-98a0-1b39a19a1602'",
            "23503",
        ),
        (
            "UPDATE public.orders SET status='unknown' "
            "WHERE id='d0534de1-ede3-5be1-98a0-1b39a19a1602'",
            "23514",
        ),
        (
            "UPDATE public.shipment_events SET event_type='unknown' "
            "WHERE id='4868ad20-d95d-51ed-bdc0-bc253a1d281a'",
            "23514",
        ),
        (
            "UPDATE public.orders SET expected_delivery_at=created_at-interval '1 second' "
            "WHERE id='d0534de1-ede3-5be1-98a0-1b39a19a1602'",
            "23514",
        ),
        (
            "UPDATE public.customers SET email='COMET.TWO@EXAMPLE.INVALID' "
            "WHERE id='bcfdbbe8-f722-523e-964d-16e745c5be78'",
            "23505",
        ),
        ("DELETE FROM public.customers WHERE id='bcfdbbe8-f722-523e-964d-16e745c5be78'", "23503"),
    ],
)
def test_clone_constraints(constraint_clone: Connection, statement: str, sqlstate: str) -> None:
    # Only existing business UUID rows; no identity/default/sequence/audit operations.
    with pytest.raises(sa.exc.IntegrityError) as error, constraint_clone.begin_nested():
        constraint_clone.exec_driver_sql(statement)
    assert getattr(error.value.orig, "sqlstate", None) == sqlstate
    assert classify(seed.read_dataset(constraint_clone)) == "EXACT"
