"""Explicit M1.5 administrative seed; offline by default, never application startup."""

import argparse
import stat
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import URL, Connection
from sqlalchemy.pool import NullPool

from nexus.domain.seed_data import (
    EXPECTED_SHA256,
    CustomerRecord,
    Dataset,
    EventRecord,
    OrderRecord,
    checksum,
    classify,
    manifest,
    validate,
)
from nexus.persistence.migration_settings import MigrationSafetyError, bootstrap_environment
from nexus.persistence.models import Customer, Order, ShipmentEvent
from nexus.persistence.security_admin import (
    ROLES,
    ROOT,
    TABLES,
    VIEWS,
    frozen_config,
    identity,
    inventory,
    schema_fingerprint,
)

APPROVED_CLUSTER = "7705524319955709990"
APPROVED_SCHEMA = "8ddd5ae2de0d6e40ebea6b993ad58a3b81de65f466a9fd4381b7943a1b9b6bc6"


def target_guard(connection: Connection) -> None:
    """Seed-specific guard: business/audit population is intentionally irrelevant."""
    frozen_config()
    identity(connection, APPROVED_CLUSTER)
    roles, relations = inventory(connection)
    if roles != ROLES or relations != TABLES | VIEWS:
        raise MigrationSafetyError("Seed relation/role inventory differs.")
    if connection.exec_driver_sql(
        "SELECT version_num FROM public.alembic_version"
    ).scalars().all() != ["0001_initial_schema"]:
        raise MigrationSafetyError("Seed requires exact frozen migration head.")
    if schema_fingerprint(connection) != APPROVED_SCHEMA:
        raise MigrationSafetyError("Seed schema fingerprint differs.")
    # The historical fingerprint does not encode custom triggers or table rules.
    # Reject write redirection before loading, including under the future write locks.
    if (
        connection.exec_driver_sql(
            "SELECT EXISTS (SELECT 1 FROM pg_trigger WHERE NOT tgisinternal AND tgrelid IN "
            "('public.customers'::regclass,'public.orders'::regclass,"
            "'public.shipment_events'::regclass)) OR EXISTS "
            "(SELECT 1 FROM pg_rewrite WHERE ev_class IN "
            "('public.customers'::regclass,'public.orders'::regclass,"
            "'public.shipment_events'::regclass))"
        ).scalar()
        is not False
    ):
        raise MigrationSafetyError(
            "Unexpected business-table trigger/rule; refuse write redirection."
        )
    checks = connection.exec_driver_sql((ROOT / "security/verify_security.sql").read_text()).all()
    if (
        len(checks) != 22
        or len({name for name, _ in checks}) != 22
        or any(ok is not True for _, ok in checks)
    ):
        raise MigrationSafetyError("Seed requires all 22 deployed security assertions.")


def read_dataset(connection: Connection) -> Dataset:
    """Read complete expected data or an extra-row refusal sentinel, with bounded memory."""
    expected = manifest()
    return Dataset(
        tuple(
            CustomerRecord(**dict(row))
            for row in connection.execute(
                sa.select(Customer.__table__).limit(len(expected.customers) + 1)
            ).mappings()
        ),
        tuple(
            OrderRecord(**dict(row))
            for row in connection.execute(
                sa.select(Order.__table__).limit(len(expected.orders) + 1)
            ).mappings()
        ),
        tuple(
            EventRecord(**dict(row))
            for row in connection.execute(
                sa.select(ShipmentEvent.__table__).limit(len(expected.shipment_events) + 1)
            ).mappings()
        ),
    )


def seed_transaction(connection: Connection, *, execute: bool) -> str:
    """Caller owns transaction. Any failure must roll back; never retry automatically."""
    target_guard(connection)
    if execute:
        # Static FK order. SHARE ROW EXCLUSIVE conflicts with concurrent writers and seeders.
        connection.exec_driver_sql("LOCK TABLE public.customers IN SHARE ROW EXCLUSIVE MODE")
        connection.exec_driver_sql("LOCK TABLE public.orders IN SHARE ROW EXCLUSIVE MODE")
        connection.exec_driver_sql("LOCK TABLE public.shipment_events IN SHARE ROW EXCLUSIVE MODE")
        target_guard(connection)
    state = classify(read_dataset(connection))
    if state == "REFUSE":
        raise MigrationSafetyError("Business rows are partial, foreign, extra or modified.")
    if state == "EMPTY" and execute:
        data = manifest()
        connection.execute(sa.insert(Customer), [asdict(row) for row in data.customers])
        connection.execute(sa.insert(Order), [asdict(row) for row in data.orders])
        connection.execute(sa.insert(ShipmentEvent), [asdict(row) for row in data.shipment_events])
        if classify(read_dataset(connection)) != "EXACT":
            raise MigrationSafetyError("Post-insert full-row/count/checksum verification failed.")
        return "INSERTED"
    return state


def run_online(args: argparse.Namespace) -> int:
    # Validate all flags before reading credentials or creating an engine.
    if (
        args.database != "nexus_ai"
        or args.expected_cluster_id != APPROVED_CLUSTER
        or (args.expected_schema_sha256 != APPROVED_SCHEMA)
    ):
        raise MigrationSafetyError("Explicit approved database/cluster/schema required.")
    if args.action == "apply" and not args.execute:
        raise MigrationSafetyError("Apply requires --execute and separate owner approval.")
    if args.action == "check" and args.execute:
        raise MigrationSafetyError("Read-only check does not accept --execute.")
    path: Path | None = args.env_file
    if (
        path is None
        or path.is_symlink()
        or not path.is_file()
        or (stat.S_IMODE(path.stat().st_mode) & 0o077)
    ):
        raise MigrationSafetyError("Explicit private regular bootstrap file required (mode 0600).")
    environment = bootstrap_environment({}, path)
    password = environment["NEXUS_MIGRATION_PASSWORD"]
    if password == "replace-me":
        raise MigrationSafetyError("Placeholder credentials forbidden.")
    engine = sa.create_engine(
        URL.create(
            "postgresql+psycopg",
            username="postgres",
            password=password,
            host="127.0.0.1",
            port=5432,
            database="nexus_ai",
        ),
        poolclass=NullPool,
        hide_parameters=True,
        echo=False,
        execution_options={"no_parameters": True},
        connect_args={"connect_timeout": 3},
    )
    try:
        with engine.connect() as connection, connection.begin():
            if args.action == "check":
                connection.exec_driver_sql(
                    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
                )
            result = seed_transaction(connection, execute=args.action == "apply")
        print(f"{result}; expected counts=4/9/10; expected SHA256={EXPECTED_SHA256}")
        print("Audit records/identity sequence untouched; no audit contents inspected.")
        return 0
    finally:
        engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "validate", "check", "apply"))
    parser.add_argument("--database")
    parser.add_argument("--expected-cluster-id")
    parser.add_argument("--expected-schema-sha256")
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    try:
        data = manifest()
        validate(data)
        if checksum(data) != EXPECTED_SHA256 or classify(data) != "EXACT":
            raise MigrationSafetyError("Frozen manifest checksum differs.")
        if args.action in {"plan", "validate"}:
            print(f"OFFLINE: 4 customers, 9 orders, 10 events; SHA256={EXPECTED_SHA256}")
            print("EMPTY -> insert; EXACT -> no-op; all other business contents -> REFUSE.")
            print("Future apply requires separate owner approval; audit remains untouched.")
            return 0
        return run_online(args)
    except (MigrationSafetyError, ValueError) as error:
        print(f"BLOCKED: {error}", file=sys.stderr)
        return 2
    except (sa.exc.SQLAlchemyError, OSError):
        print("FAILED: details suppressed; inspect read-only before any retry.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
