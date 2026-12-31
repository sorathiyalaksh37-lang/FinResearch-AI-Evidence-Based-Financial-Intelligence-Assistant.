"""Unit tests for Phase 4 Step 4.6 database configuration, pooling, and health checks."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import psycopg2
import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings, redact_database_url
from backend.app.db.health import check_database_health
from backend.app.db.session import DatabaseConnectionError, managed_connection


def test_settings_validation_and_redaction() -> None:
    s = Settings(
        DATABASE_URL="postgresql://user:secret@localhost:5432/finresearch",
        DB_POOL_MIN_CONN=1,
        DB_POOL_MAX_CONN=4,
    )
    assert s.db_connect_timeout_sec == 5
    redacted = redact_database_url(s.database_url)
    assert "secret" not in redacted
    assert "user" not in redacted
    assert "***@localhost:5432/finresearch" in redacted

    with pytest.raises(ValidationError, match="postgresql://"):
        Settings(DATABASE_URL="mysql://localhost/db")

    with pytest.raises(ValidationError, match="DB_POOL_MIN_CONN"):
        Settings(DB_POOL_MIN_CONN=10, DB_POOL_MAX_CONN=2)


def test_failed_connectivity_redacts_credentials() -> None:
    with patch("backend.app.db.session.psycopg2.connect", side_effect=psycopg2.OperationalError("conn refused")):
        with pytest.raises(DatabaseConnectionError) as exc_info:
            with managed_connection("postgresql://admin:supersecret@db.internal:5432/finresearch"):
                pass
        assert "supersecret" not in str(exc_info.value)
        assert "***@db.internal:5432/finresearch" in str(exc_info.value)


def test_managed_connection_always_closes_on_error() -> None:
    mock_conn = MagicMock()
    with patch("backend.app.db.session.psycopg2.connect", return_value=mock_conn):
        with pytest.raises(RuntimeError, match="boom"):
            with managed_connection("postgresql://localhost:5432/finresearch"):
                raise RuntimeError("boom")
    mock_conn.close.assert_called_once()


def test_health_check_reports_unhealthy_on_connection_failure() -> None:
    with patch("backend.app.db.session.psycopg2.connect", side_effect=psycopg2.OperationalError("timeout")):
        report = check_database_health("postgresql://u:pw@localhost:5432/finresearch", connect_timeout=2)
    assert report["status"] == "UNHEALTHY"
    assert report["connected"] is False
    assert "pw" not in report["database_target"]
    assert len(report["errors"]) == 1
