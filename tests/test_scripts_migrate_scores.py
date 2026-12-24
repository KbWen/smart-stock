"""migrate_scores_robust.py decodes blobs and leaves a missing value missing."""
import numpy as np
import pytest

from core import config, data
from scripts import migrate_scores_robust


@pytest.fixture
def db(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "other.db"))
    conn = data.get_db_connection()
    yield conn
    conn.close()


def test_blobs_are_decoded_and_missing_values_stay_null(db):
    blob = np.float64(61.5).tobytes()
    rows = [("2330", blob, None, "v4.1"), ("2317", 40.0, b"abc", None)]
    db.executemany(
        "INSERT INTO stock_scores (ticker, total_score, ai_probability, model_version) VALUES (?, ?, ?, ?)",
        rows,
    )
    db.execute("INSERT INTO stock_indicators (ticker, rsi, macd) VALUES ('2330', ?, NULL)", (blob,))
    db.commit()

    migrate_scores_robust.migrate_db()  # the database of DB_PATH, not storage.db

    scores = {r["ticker"]: r for r in db.execute("SELECT * FROM stock_scores")}
    assert scores["2330"]["total_score"] == 61.5
    assert scores["2330"]["ai_probability"] is None and scores["2330"]["last_price"] is None
    assert scores["2317"]["total_score"] == 40.0
    assert scores["2317"]["ai_probability"] is None  # unreadable; the row has no model version
    indicators = db.execute("SELECT * FROM stock_indicators").fetchone()
    assert indicators["rsi"] == 61.5 and indicators["macd"] is None
