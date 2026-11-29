"""Exercise installed SQLAlchemy dispatch and psycopg conversion without a server.

The DBAPI cursor is replaced; the real, version-pinned psycopg query converter
validates the SQL/parameters it receives. No SQL, including the policy script,
is sent to PostgreSQL. This intentionally uses psycopg's internal converter.
"""

from collections.abc import Iterator
from typing import cast
from unittest.mock import MagicMock

import pytest
import sqlalchemy as sa
from psycopg._queries import PostgresQuery
from psycopg.adapt import Transformer
from sqlalchemy.engine import Connection
from sqlalchemy.pool import PoolProxiedConnection

from nexus.persistence import security_admin as admin


@pytest.fixture
def transport() -> Iterator[tuple[Connection, MagicMock, list[PostgresQuery]]]:
    engine = sa.create_engine("postgresql+psycopg://", execution_options={"no_parameters": True})
    queries: list[PostgresQuery] = []
    cursor = MagicMock()
    cursor.description = None
    cursor.rowcount = -1

    def convert(statement: str, parameters: object = None) -> None:
        query = PostgresQuery(Transformer())
        # SQLAlchemy's DBAPI payload is deliberately inspected at this boundary.
        query.convert(statement, parameters)  # type: ignore[arg-type]
        queries.append(query)

    cursor.execute.side_effect = convert
    pooled = MagicMock()
    pooled.cursor.return_value = cursor
    pooled.closed = False
    pooled.broken = False
    pooled.dbapi_connection.closed = False
    pooled.dbapi_connection.broken = False
    connection = Connection(engine, connection=cast(PoolProxiedConnection, pooled))
    try:
        yield connection, cursor, queries
    finally:
        connection.close()
        engine.dispose()


def test_literal_percent_uses_parameterless_psycopg_conversion(
    transport: tuple[Connection, MagicMock, list[PostgresQuery]],
) -> None:
    connection, cursor, queries = transport
    statement = "SELECT 'pg_%'"
    connection.exec_driver_sql(statement)
    cursor.execute.assert_called_once_with(statement)
    assert queries[0].query == statement.encode()
    assert queries[0].params is None


def test_named_values_remain_bound(
    transport: tuple[Connection, MagicMock, list[PostgresQuery]],
) -> None:
    connection, cursor, queries = transport
    value = "customer_%'; SELECT forbidden --"
    connection.execute(sa.text("SELECT :value"), {"value": value})
    cursor.execute.assert_called_once_with("SELECT %(value)s", {"value": value})
    assert queries[0].query == b"SELECT $1"
    assert value.encode() not in queries[0].query
    assert queries[0].params is not None
    bound = queries[0].params[0]
    assert bound is not None
    assert bytes(bound) == value.encode()


def test_empty_mapping_reproduces_original_percent_failure(
    transport: tuple[Connection, MagicMock, list[PostgresQuery]],
) -> None:
    connection, _, _ = transport
    connection.execution_options(no_parameters=False)
    with pytest.raises(sa.exc.ProgrammingError, match="allowed as placeholders"):
        connection.exec_driver_sql("SELECT 'pg_%'")


def test_security_script_transport_preserves_policy_bytes(
    transport: tuple[Connection, MagicMock, list[PostgresQuery]],
) -> None:
    connection, cursor, queries = transport
    policy = (admin.ROOT / "security/apply_security.sql").read_bytes()
    assert b"pg_%" in policy
    connection.exec_driver_sql(policy.decode())
    cursor.execute.assert_called_once_with(policy.decode())
    assert queries[0].query == policy
    assert queries[0].params is None
