"""Seed refusal and transaction tests using mocks; never connect."""

from dataclasses import asdict
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import sqlalchemy as sa

from nexus.domain.seed_data import Dataset, manifest
from nexus.persistence import security_admin as admin
from nexus.persistence import seed
from nexus.persistence.migration_settings import MigrationSafetyError


@pytest.mark.parametrize("action", ["plan", "validate"])
def test_offline_never_loads_secret_or_connects(
    action: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("Offline command attempted I/O")

    monkeypatch.setattr(seed, "bootstrap_environment", forbidden)
    monkeypatch.setattr(sa, "create_engine", forbidden)
    assert seed.main([action]) == 0


@pytest.mark.parametrize("change", ["execute", "database", "cluster", "schema"])
def test_invalid_flags_refuse_before_secret_access(
    change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    load = MagicMock(side_effect=AssertionError("secret accessed"))
    connect = MagicMock(side_effect=AssertionError("engine created"))
    monkeypatch.setattr(seed, "bootstrap_environment", load)
    monkeypatch.setattr(sa, "create_engine", connect)
    flags = [
        "apply",
        "--database",
        "nexus_ai",
        "--expected-cluster-id",
        seed.APPROVED_CLUSTER,
        "--expected-schema-sha256",
        seed.APPROVED_SCHEMA,
    ]
    if change != "execute":
        flags.append("--execute")
        index = {"database": 2, "cluster": 4, "schema": 6}[change]
        flags[index] = "wrong"
    assert seed.main(flags) == 2
    load.assert_not_called()
    connect.assert_not_called()


def test_engine_failure_redacts_details(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    private = tmp_path / "bootstrap.example"
    private.write_text("not credentials")
    private.chmod(0o600)
    monkeypatch.setattr(
        seed,
        "bootstrap_environment",
        lambda *args: {"NEXUS_MIGRATION_PASSWORD": "test-only-placeholder"},
    )
    monkeypatch.setattr(
        sa,
        "create_engine",
        MagicMock(side_effect=sa.exc.SQLAlchemyError("SENSITIVE_TEST_SENTINEL")),
    )
    assert (
        seed.main(
            [
                "check",
                "--database",
                "nexus_ai",
                "--expected-cluster-id",
                seed.APPROVED_CLUSTER,
                "--expected-schema-sha256",
                seed.APPROVED_SCHEMA,
                "--env-file",
                str(private),
            ]
        )
        == 1
    )
    output = capsys.readouterr()
    assert "details suppressed" in output.err
    assert "SENSITIVE_TEST_SENTINEL" not in output.err + output.out


@pytest.mark.parametrize("state", ["empty", "exact", "partial", "bad_postcheck"])
def test_seed_transaction_dml_order_and_postcheck(
    state: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection = MagicMock()
    guard = MagicMock()
    monkeypatch.setattr(seed, "target_guard", guard)
    data = manifest()
    initial = data if state == "exact" else Dataset((), (), ())
    if state == "partial":
        initial = Dataset(data.customers, (), ())
    reader = MagicMock(side_effect=[initial, initial if state == "bad_postcheck" else data])
    monkeypatch.setattr(seed, "read_dataset", reader)
    if state in {"partial", "bad_postcheck"}:
        with pytest.raises(MigrationSafetyError):
            seed.seed_transaction(connection, execute=True)
    else:
        assert seed.seed_transaction(connection, execute=True) == (
            "EXACT" if state == "exact" else "INSERTED"
        )
    guard.assert_called_with(connection)
    assert guard.call_count == 2
    statements = [call.args[0] for call in connection.execute.call_args_list]
    assert [statement.table.name for statement in statements] == (
        ["customers", "orders", "shipment_events"] if state in {"empty", "bad_postcheck"} else []
    )
    assert reader.call_count == (2 if state in {"empty", "bad_postcheck"} else 1)
    assert len(connection.exec_driver_sql.call_args_list) == 3


def test_read_dataset_is_bounded() -> None:
    connection = MagicMock()
    data = manifest()
    results = []
    for rows in (data.customers, data.orders, data.shipment_events):
        result = MagicMock()
        result.mappings.return_value = [asdict(row) for row in rows]
        results.append(result)
    connection.execute.side_effect = results
    assert seed.read_dataset(connection) == data
    compiled = [call.args[0].compile() for call in connection.execute.call_args_list]
    assert [list(statement.params.values()) for statement in compiled] == [[5], [10], [11]]
    assert all("LIMIT" in str(statement) for statement in compiled)


@pytest.mark.parametrize("empty", [True, False])
def test_read_only_transaction_path_never_locks_or_inserts(
    empty: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection = MagicMock()
    monkeypatch.setattr(seed, "target_guard", lambda *args: None)
    monkeypatch.setattr(
        seed, "read_dataset", lambda *args: Dataset((), (), ()) if empty else manifest()
    )
    assert seed.seed_transaction(connection, execute=False) == ("EMPTY" if empty else "EXACT")
    connection.execute.assert_not_called()
    connection.exec_driver_sql.assert_not_called()


def test_check_cli_starts_read_only_before_inspection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private = tmp_path / "bootstrap.example"
    private.write_text("not credentials")
    private.chmod(0o600)
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    monkeypatch.setattr(sa, "create_engine", MagicMock(return_value=engine))
    monkeypatch.setattr(
        seed,
        "bootstrap_environment",
        lambda *args: {"NEXUS_MIGRATION_PASSWORD": "non-secret-test-value"},
    )
    inspector = MagicMock(return_value="EMPTY")
    monkeypatch.setattr(seed, "seed_transaction", inspector)
    assert (
        seed.main(
            [
                "check",
                "--database",
                "nexus_ai",
                "--expected-cluster-id",
                seed.APPROVED_CLUSTER,
                "--expected-schema-sha256",
                seed.APPROVED_SCHEMA,
                "--env-file",
                str(private),
            ]
        )
        == 0
    )
    inspector.assert_called_once_with(connection, execute=False)
    connection.exec_driver_sql.assert_called_once_with(
        "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
    )


@pytest.mark.parametrize("redirect", [True, None])
def test_target_guard_rejects_unexpected_triggers_rules(
    redirect: bool | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seed, "frozen_config", lambda: None)
    monkeypatch.setattr(seed, "identity", lambda *args: None)
    monkeypatch.setattr(seed, "inventory", lambda *args: (admin.ROLES, admin.TABLES | admin.VIEWS))
    monkeypatch.setattr(seed, "schema_fingerprint", lambda *args: seed.APPROVED_SCHEMA)
    connection = MagicMock()
    revision, redirection = MagicMock(), MagicMock()
    revision.scalars.return_value.all.return_value = ["0001_initial_schema"]
    redirection.scalar.return_value = redirect
    connection.exec_driver_sql.side_effect = [revision, redirection]
    with pytest.raises(MigrationSafetyError, match="trigger/rule"):
        seed.target_guard(connection)
    assert connection.exec_driver_sql.call_count == 2
