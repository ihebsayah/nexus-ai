"""Verifier fixtures use only SELECT in an explicitly authorized READ ONLY session.

Opt-in never executes deployment SQL, view definitions, grants or runtime logins.
Catalog-shaped CTEs and ACL values simulate negatives without changing PostgreSQL.
"""

import argparse
import json
import os
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import URL, Connection
from sqlalchemy.pool import NullPool

from nexus.persistence import security_admin as admin
from nexus.persistence.migration_settings import bootstrap_environment

SQL = (admin.ROOT / "security/verify_security.sql").read_text()


@pytest.fixture(scope="module")
def catalog() -> Iterator[Connection]:
    if os.environ.get("NEXUS_M14_ALLOW_VERIFIER_READS") != "1":
        pytest.skip("Read-only verifier fixtures require explicit catalog-read opt-in")
    environment = bootstrap_environment({}, admin.ROOT.parent / "infra/.env")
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
        execution_options={"no_parameters": True},
        connect_args={"connect_timeout": 3},
    )
    try:
        with engine.connect() as connection, connection.begin():
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            admin.identity(connection, "7705524319955709990")
            assert connection.exec_driver_sql("SHOW transaction_read_only").scalar_one() == "on"
            yield connection
    finally:
        engine.dispose()


def view_assertion(
    connection: Connection,
    query: str,
    parameters: dict[str, str],
    check_name: str = "owner_rights_exact_views",
) -> bool:
    # Restrict the fixture to the actual production view assertion; no DDL is run.
    query = query.rsplit("ORDER BY check_name", 1)[0].rstrip()
    query += " WHERE check_name = :selected_check"
    row = connection.execute(sa.text(query), parameters | {"selected_check": check_name}).one()
    assert row[0] == check_name
    return row[1] is True


@pytest.mark.parametrize(
    "acl,column_acl,kind,expected",
    [
        (
            None,
            None,
            "r",
            {
                ("relation", "postgres", p, False)
                for p in (
                    "INSERT",
                    "SELECT",
                    "UPDATE",
                    "DELETE",
                    "TRUNCATE",
                    "REFERENCES",
                    "TRIGGER",
                )
            },
        ),
        ("{}", "{}", "r", set()),
        ("{=r/postgres}", None, "r", {("relation", "PUBLIC", "SELECT", False)}),
        ("{nexus_tool=a*/postgres}", "{}", "r", {("relation", "nexus_tool", "INSERT", True)}),
        ("{}", "{nexus_app=a/postgres}", "r", {("column", "nexus_app", "INSERT", False)}),
        ("{}", "{=r/postgres}", "r", {("column", "PUBLIC", "SELECT", False)}),
        ("{}", "{nexus_app=a*/postgres}", "r", {("column", "nexus_app", "INSERT", True)}),
        (
            None,
            None,
            "S",
            {("relation", "postgres", p, False) for p in ("SELECT", "UPDATE", "USAGE")},
        ),
        ("{nexus_tool=U/postgres}", None, "S", {("relation", "nexus_tool", "USAGE", False)}),
    ],
)
def test_acl_catalog_fixtures(
    catalog: Connection,
    acl: str | None,
    column_acl: str | None,
    kind: str,
    expected: set[tuple[str, str, str, bool]],
) -> None:
    # Execute the production ACL expansion CTEs against catalog-shaped values.
    entries = "relation_acl_entries AS (" + SQL.split("relation_acl_entries AS (", 1)[1]
    entries = entries.split("view_definitions AS (", 1)[0].rstrip().removesuffix(",")
    query = (
        """WITH pg_class AS (
      SELECT 900001::oid AS oid, 'fixture'::name AS relname,
        'public'::regnamespace::oid AS relnamespace, 'postgres'::regrole::oid AS relowner,
        CAST(:kind AS "char") AS relkind, CAST(:acl AS aclitem[]) AS relacl
    ), pg_attribute AS (
      SELECT 900001::oid AS attrelid, 'request_id'::name AS attname,
        CAST(:column_acl AS aclitem[]) AS attacl, 1::smallint AS attnum, false AS attisdropped
    ), """
        + entries
        + """
    SELECT 'relation' AS level,
      CASE WHEN grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(grantee) END AS grantee,
      privilege_type,is_grantable FROM relation_acl_entries
    UNION ALL SELECT 'column',
      CASE WHEN grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(grantee) END,
      privilege_type,is_grantable FROM column_acl_entries"""
    )
    rows = catalog.execute(sa.text(query), dict(acl=acl, column_acl=column_acl, kind=kind))
    assert {tuple(row) for row in rows} == expected


@pytest.mark.parametrize(
    "definition,expected",
    [
        ("SELECT id, name, email FROM customers;", True),
        (" SELECT\n customers.id, customers.name, customers.email FROM public.customers;", True),
        (
            "SELECT public.customers.id, public.customers.name, "
            "public.customers.email FROM customers;",
            True,
        ),
        ("select id ,name , email from public.customers ;", True),
        ("SELECT name, id, email FROM customers;", False),
        ("SELECT id, name, email, created_at FROM customers;", False),
        ("SELECT id, name FROM customers;", False),
        ("SELECT id, name, email FROM orders;", False),
        ("SELECT id, name, email FROM other.customers;", False),
        ("SELECT id, name, email FROM customers WHERE true;", False),
        ("SELECT id, name, email FROM customers JOIN orders ON true;", False),
        ("SELECT DISTINCT id, name, email FROM customers;", False),
        ("SELECT id, name, upper(email) FROM customers;", False),
        ("SELECT id, email AS name, name AS email FROM customers;", False),
        ("SELECT id, name, email FROM customers ORDER BY id;", False),
        ("SELECT id, name, email FROM customers LIMIT 1;", False),
        ("SELECT id, name, email FROM customers; SELECT 1;", False),
        ("SELECT id, name, email FROM customers /* hidden */;", False),
    ],
)
def test_closed_projection_grammar(catalog: Connection, definition: str, expected: bool) -> None:
    a = SQL.index("view_definitions AS (")
    b = SQL.index("-- A closed projection grammar", a)
    fixture = """view_definitions AS (
      SELECT c.relname::text AS view_name,
        CASE WHEN c.relname='v_customers' THEN CAST(:definition AS text)
             ELSE pg_get_viewdef(c.oid,true) END AS definition
      FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='public' AND c.relkind='v'
    ),
    """
    assert (
        view_assertion(catalog, SQL[:a] + fixture + SQL[b:], {"definition": definition}) == expected
    )


@pytest.mark.parametrize(
    "catalog_name,patch,condition",
    [
        (
            "pg_attribute",
            {"atttypid": 23},
            "row.attrelid='public.v_customers'::regclass AND row.attnum=1",
        ),
        (
            "pg_attribute",
            {"attname": "unexpected"},
            "row.attrelid='public.v_customers'::regclass AND row.attnum=1",
        ),
        (
            "pg_attribute",
            {"attnum": 99},
            "row.attrelid='public.v_customers'::regclass AND row.attnum=1",
        ),
        ("pg_class", {"relowner": 0}, "row.oid='public.v_customers'::regclass"),
        (
            "pg_class",
            {"reloptions": ["security_invoker=true"]},
            "row.oid='public.v_customers'::regclass",
        ),
        ("pg_class", {"reloptions": None}, "row.oid='public.v_customers'::regclass"),
        ("pg_class", {"relkind": "m"}, "row.oid='public.v_customers'::regclass"),
    ],
)
def test_view_catalog_contract_rejects_changes(
    catalog: Connection,
    catalog_name: str,
    patch: dict[str, object],
    condition: str,
) -> None:
    # Fixed parameterized catalog-value fixtures, never user-controlled SQL or real updates.
    fixture = f"""{catalog_name} AS (
      SELECT (jsonb_populate_record(NULL::pg_catalog.{catalog_name}, to_jsonb(row) ||
        CASE WHEN {condition} THEN CAST(:patch AS jsonb) ELSE '{{}}'::jsonb END)).*
      FROM pg_catalog.{catalog_name} row
    ),
    """
    prefix, body = SQL.split("WITH\n", 1)
    assert not view_assertion(
        catalog, prefix + "WITH\n" + fixture + body, {"patch": json.dumps(patch)}
    )


@pytest.mark.parametrize(
    "catalog_name,field,acl,expected,check_name",
    [
        ("pg_database", "datacl", None, False, "public_database_revoked"),
        ("pg_database", "datacl", [], True, "public_database_revoked"),
        ("pg_database", "datacl", ["=c/postgres"], False, "public_database_revoked"),
        ("pg_namespace", "nspacl", None, True, "public_schema_revoked"),
        ("pg_namespace", "nspacl", [], True, "public_schema_revoked"),
        ("pg_namespace", "nspacl", ["=U/postgres"], False, "public_schema_revoked"),
    ],
)
def test_public_defaults_and_explicit_empty_acls(
    catalog: Connection,
    catalog_name: str,
    field: str,
    acl: list[str] | None,
    expected: bool,
    check_name: str,
) -> None:
    fixture = f"""{catalog_name} AS (
      SELECT (jsonb_populate_record(NULL::pg_catalog.{catalog_name},
        to_jsonb(row) || CAST(:patch AS jsonb))).* FROM pg_catalog.{catalog_name} row
    ),
    """
    prefix, body = SQL.split("WITH\n", 1)
    assert (
        view_assertion(
            catalog,
            prefix + "WITH\n" + fixture + body,
            {"patch": json.dumps({field: acl})},
            check_name,
        )
        == expected
    )


def test_view_source_oid_must_match(catalog: Connection) -> None:
    fixture = """pg_depend AS (
      SELECT (jsonb_populate_record(NULL::pg_catalog.pg_depend, to_jsonb(row) ||
        CASE WHEN row.classid='pg_rewrite'::regclass
          AND row.objid IN (SELECT oid FROM pg_catalog.pg_rewrite
                            WHERE ev_class='public.v_customers'::regclass)
          AND row.refclassid='pg_class'::regclass
          AND row.refobjid='public.customers'::regclass
        THEN jsonb_build_object('refobjid','public.orders'::regclass::oid)
        ELSE '{}'::jsonb END)).* FROM pg_catalog.pg_depend row
    ),
    """
    prefix, body = SQL.split("WITH\n", 1)
    assert not view_assertion(catalog, prefix + "WITH\n" + fixture + body, {})


@pytest.mark.parametrize(
    "acl,expected",
    [([], True), (["=X/postgres"], False), (["nexus_tool=X/postgres"], False)],
)
def test_function_default_acl_fixtures(
    catalog: Connection,
    acl: list[str],
    expected: bool,
) -> None:
    fixture = """pg_default_acl AS (
      SELECT (jsonb_populate_record(NULL::pg_catalog.pg_default_acl,
        to_jsonb(row) || CAST(:patch AS jsonb))).* FROM pg_catalog.pg_default_acl row
    ),
    """
    prefix, body = SQL.split("WITH\n", 1)
    assert (
        view_assertion(
            catalog,
            prefix + "WITH\n" + fixture + body,
            {"patch": json.dumps({"defaclacl": acl})},
            "global_creator_function_default_revoked",
        )
        == expected
    )


@pytest.mark.parametrize(
    "query,expected",
    [
        ("SELECT has_table_privilege('nexus_tool','public.v_customers','SELECT')", True),
        ("SELECT has_table_privilege('nexus_tool','public.customers','SELECT')", False),
        ("SELECT has_table_privilege('nexus_tool','public.v_orders','INSERT')", False),
        ("SELECT has_column_privilege('nexus_tool','public.v_customers','email','SELECT')", True),
        (
            "SELECT has_column_privilege('nexus_app','public.audit_events','request_id','INSERT')",
            True,
        ),
        ("SELECT has_column_privilege('nexus_app','public.audit_events','id','INSERT')", False),
        (
            "SELECT has_column_privilege('nexus_app','public.audit_events',"
            "'request_id','INSERT WITH GRANT OPTION')",
            False,
        ),
        ("SELECT has_sequence_privilege('nexus_app','public.audit_events_id_seq','USAGE')", False),
        (
            "SELECT has_sequence_privilege('nexus_tool','public.audit_events_id_seq','UPDATE')",
            False,
        ),
    ],
)
def test_effective_catalog_privileges(catalog: Connection, query: str, expected: bool) -> None:
    # Administrator catalog questions only; no runtime authentication or prohibited operation.
    assert catalog.exec_driver_sql(query).scalar_one() is expected


@pytest.mark.parametrize(
    "check_name",
    [
        "exact_effective_table_privileges",
        "exact_effective_column_privileges",
        "no_sequence_privileges",
        "runtime_schema_scope",
    ],
)
def test_overprivileged_catalog_role_is_rejected(catalog: Connection, check_name: str) -> None:
    # Substitute the existing bootstrap role in fixture input, never grant anything.
    query = SQL.replace(
        "runtime_roles(role_name) AS (VALUES ('nexus_app'), ('nexus_tool'))",
        "runtime_roles(role_name) AS (VALUES ('postgres'), ('nexus_tool'))",
    )
    assert query != SQL
    assert not view_assertion(catalog, query, {}, check_name)


@pytest.mark.parametrize(
    "name",
    [
        "public_relation_and_column_revoked",
        "exact_effective_table_privileges",
        "exact_effective_column_privileges",
        "no_sequence_privileges",
        "owner_rights_exact_views",
    ],
)
def test_official_checker_never_suppresses_a_failed_assertion(
    name: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    connection.exec_driver_sql.return_value.all.return_value = [(name, False)]
    monkeypatch.setattr(sa, "create_engine", MagicMock(return_value=engine))
    monkeypatch.setattr(
        admin,
        "bootstrap_environment",
        lambda *args: {"NEXUS_MIGRATION_PASSWORD": "non-secret-test-value"},
    )
    monkeypatch.setattr(admin, "identity", lambda *args: None)
    monkeypatch.setattr(admin, "inventory", lambda *args: (admin.ROLES, admin.TABLES | admin.VIEWS))
    args = argparse.Namespace(
        action="check",
        expected_cluster_id="7705524319955709990",
        env_file=Path("not-read.example"),
    )
    assert admin.run_online(args) == 1
    assert f"{name}: FAIL" in capsys.readouterr().out
    statements = [call.args[0] for call in connection.exec_driver_sql.call_args_list]
    assert statements == ["SET TRANSACTION READ ONLY", SQL]
