"""Unit tests for Phase 4 Step 4.8 ingestion integrity validator & CLI summary."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from backend.app.db.ingestion_validator import validate_database_integrity


def test_integrity_validator_detects_clean_vs_corrupted_state() -> None:
    mock_cur = MagicMock()
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur

    # Clean state
    mock_cur.fetchone.side_effect = [
        (100, 100, 100, 100, 0, 0, 0, 0, 0),
        (True,),
    ]
    with patch("backend.app.db.ingestion_validator.managed_connection") as mc:
        mc.return_value.__enter__.return_value = mock_conn
        res_ok = validate_database_integrity(expected_count=100)
    assert res_ok["status"] == "SUCCESS"
    assert res_ok["duplicate_ids"] == 0

    # Corrupted state (missing embedding + orphan + invalid dim)
    mock_cur.fetchone.side_effect = [
        (100, 100, 99, 99, 1, 1, 2, 0, 0),
        (True,),
    ]
    with patch("backend.app.db.ingestion_validator.managed_connection") as mc:
        mc.return_value.__enter__.return_value = mock_conn
        res_bad = validate_database_integrity(expected_count=100)
    assert res_bad["status"] == "FAILED"
    assert res_bad["missing_embeddings"] == 1
    assert res_bad["orphan_embeddings"] == 1
    assert res_bad["invalid_dimensions"] == 2
