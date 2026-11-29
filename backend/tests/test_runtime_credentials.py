"""No real credential generation, file creation or database connection in these tests."""

import secrets
from pathlib import Path
from typing import cast
from unittest.mock import MagicMock

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from nexus.persistence import runtime_credentials as credentials
from nexus.persistence.migration_settings import MigrationSafetyError


def arguments(path: Path) -> list[str]:
    return [
        "provision",
        "--database",
        "nexus_ai",
        "--expected-cluster-id",
        "123",
        "--env-file",
        "never-read.example",
        "--runtime-env-file",
        str(path),
    ]


def forbid(*args: object, **kwargs: object) -> None:
    pytest.fail("Guarded command attempted provisioning or real randomness")


@pytest.mark.parametrize("flags", [[], ["--execute"], ["--acknowledge-target-scope"]])
def test_credential_approval_and_scope_gates(
    flags: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(credentials, "provision", forbid)
    monkeypatch.setattr(secrets, "token_urlsafe", forbid)
    assert credentials.main(arguments(credentials.RUNTIME_FILE) + flags) == 2


def test_fixed_runtime_path_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(credentials, "provision", forbid)
    assert (
        credentials.main(
            arguments(Path("different.example")) + ["--execute", "--acknowledge-target-scope"]
        )
        == 2
    )


def test_existing_file_not_overwritten(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    existing = tmp_path / "existing.example"
    existing.write_text("non-secret-existing-content")
    monkeypatch.setattr(credentials, "RUNTIME_FILE", existing)
    monkeypatch.setattr(credentials, "provision", forbid)
    assert credentials.main(arguments(existing) + ["--execute", "--acknowledge-target-scope"]) == 2
    assert existing.read_text() == "non-secret-existing-content"


def test_credential_driver_failure_is_redacted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    future = tmp_path / "absent.example"
    monkeypatch.setattr(credentials, "RUNTIME_FILE", future)

    def fail(*args: object) -> None:
        raise RuntimeError("sensitive-test-value")

    monkeypatch.setattr(credentials, "provision", fail)
    assert credentials.main(arguments(future) + ["--execute", "--acknowledge-target-scope"]) == 1
    output = capsys.readouterr()
    assert "sensitive-test-value" not in output.out + output.err
    assert "details suppressed" in output.err
    assert not future.exists()


@pytest.mark.parametrize("guard_result", [False, None])
def test_role_password_or_login_drift_stops_before_generation(
    guard_result: bool | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    connection.exec_driver_sql.return_value.all.return_value = [("policy", True)]
    connection.exec_driver_sql.return_value.scalar.return_value = guard_result
    monkeypatch.setattr(sa, "create_engine", MagicMock(return_value=engine))
    monkeypatch.setattr(
        credentials,
        "bootstrap_environment",
        lambda *args: {"NEXUS_MIGRATION_PASSWORD": "non-secret-test-value"},
    )
    monkeypatch.setattr(credentials, "identity", lambda *args: None)
    monkeypatch.setattr(credentials, "write_exclusive_credentials", forbid)
    monkeypatch.setattr(credentials, "suppress_secret_logging", forbid)
    monkeypatch.setattr(secrets, "token_urlsafe", forbid)
    with pytest.raises(MigrationSafetyError, match="refusing rotation"):
        credentials.provision(Path("never-read.example"), "7705524319955709990")
    statements = [call.args[0] for call in connection.exec_driver_sql.call_args_list]
    assert len(statements) == 2
    assert "count(*) = 3" in statements[1]
    assert "rolpassword IS NULL" in statements[1]
    assert "NOT r.rolcanlogin" in statements[1]
    engine.dispose.assert_called_once()


def test_fresh_disabled_passwordless_roles_pass_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    connection = MagicMock()
    connection.exec_driver_sql.return_value.all.return_value = [("policy", True)]
    connection.exec_driver_sql.return_value.scalar.side_effect = [True, False]
    monkeypatch.setattr(credentials, "identity", lambda *args: None)
    credentials.disabled_policy(cast(Connection, connection), "7705524319955709990")
    assert connection.exec_driver_sql.call_count == 3


def test_unreviewed_logging_hooks_block_before_password_operations() -> None:
    connection = MagicMock()
    connection.exec_driver_sql.return_value.scalar.return_value = True
    with pytest.raises(MigrationSafetyError, match="Unreviewed"):
        credentials.suppress_secret_logging(cast(Connection, connection))
    assert connection.exec_driver_sql.call_count == 1
