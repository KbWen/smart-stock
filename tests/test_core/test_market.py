import pytest
import os
import tempfile
import json
import pandas as pd
from datetime import datetime

# Monkeypatch the config to use a temp dir for history
import core.config

@pytest.fixture
def mock_market_history(monkeypatch):
    from core import config
    
    with tempfile.TemporaryDirectory() as tmpdirname:
        monkeypatch.setattr(config, "BASE_DIR", tmpdirname)
        yield tmpdirname

def test_get_market_status_empty(mock_db, monkeypatch):
    """Empty database should return unknown breadth and no AI average or price date."""
    import core.market
    monkeypatch.setattr(core.market, "get_db_connection", lambda: mock_db)
    
    status = core.market.get_market_status()
    assert status['bull_ratio'] == 0
    assert status['market_temp'] == 0
    assert status['ai_sentiment'] is None
    assert status['price_date'] is None
    assert status['breadth_level'] == "UNKNOWN"
    assert 'risk_level' not in status  # renamed: it never measured risk
    assert status['total_stocks'] == 0

def test_get_market_status_populated(mock_db, monkeypatch):
    """Database with scores should calculate bull ratio and the correct breadth token."""
    import core.market
    monkeypatch.setattr(core.market, "get_db_connection", lambda: mock_db)
    
    # Insert some dummy data with varying versions, assuming 'v4' is latest
    cursor = mock_db.cursor()
    
    # 3 Bullish, 1 Bearish
    scores = [
        ("2330", 90.0, 30.0, 25.0, 30.0, 100.0, 2.0, 0.8, "v4.latest", "2024-01-01 10:00:00"),
        ("2317", 85.0, 25.0, 20.0, 20.0, 50.0, 1.0, 0.7, "v4.latest", "2024-01-01 10:00:00"),
        ("2454", 80.0, 22.0, 15.0, 15.0, 60.0, 0.5, 0.6, "v4.latest", "2024-01-01 10:00:00"),
        ("2308", 40.0, 10.0, 5.0, 5.0, 20.0, -1.0, 0.2, "v4.latest", "2024-01-01 10:00:00"),
        # Old version, shouldn't be counted
        ("2881", 95.0, 40.0, 30.0, 30.0, 30.0, 5.0, 0.9, "v3.old", "2023-01-01 10:00:00")
    ]
    
    cursor.executemany(
        "INSERT INTO stock_scores VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        scores
    )
    mock_db.commit()
    
    status = core.market.get_market_status()
    
    assert status['total_stocks'] == 4 # Only Latest
    # 3 out of 4 have trend_score > 20
    assert status['bull_ratio'] == 75.0
    # 75% breadth is above the 60% threshold. The value is a stable machine token, not a
    # display string, and it says nothing about risk -- see docs/specs/docs-reality-alignment.md.
    assert status['breadth_level'] == "BULLISH"
    assert 'risk_level' not in status
    assert status['ai_sentiment'] > 0

def test_save_market_history_rotation(mock_market_history):
    """Verify history limits to 30 entries and deduplicates same-day saves."""
    from core.market import save_market_history, get_market_history
    import json
    
    # Seed 30 days of data
    history_file = os.path.join(mock_market_history, "market_history.json")
    seed_data = []
    for i in range(30):
        seed_data.append({
            "timestamp": f"2023-01-{i+1:02d}",
            "bull_ratio": i,
            "market_temp": i,
            "ai_sentiment": i
        })
        
    with open(history_file, "w") as f:
        json.dump(seed_data, f)
        
    # Save a new status today
    today_status = {
        "bull_ratio": 99.9,
        "market_temp": 88.8,
        "ai_sentiment": 77.7
    }
    
    # Save once
    save_market_history(today_status)
    hist = get_market_history()
    
    # Should still be 30, oldest dropped, newest added
    assert len(hist) == 30
    assert hist[-1]["timestamp"] == datetime.now().strftime("%Y-%m-%d")
    assert hist[-1]["bull_ratio"] == 99.9
    
    # Save again today (should update, not append)
    today_status["bull_ratio"] = 100.0
    save_market_history(today_status)
    hist = get_market_history()
    
    assert len(hist) == 30
    assert hist[-1]["bull_ratio"] == 100.0


@pytest.mark.parametrize(
    "n_bullish, n_total, expected",
    [
        (9, 10, "BULLISH"),   # 90% breadth, above the 60% threshold
        (7, 10, "BULLISH"),   # 70%
        (6, 10, "NEUTRAL"),   # exactly 60% -- the threshold is strict (>), so NEUTRAL
        (5, 10, "NEUTRAL"),   # 50%
        (3, 10, "NEUTRAL"),   # exactly 30% -- strict (<), so NEUTRAL
        (2, 10, "BEARISH"),   # 20%, below the 30% threshold
        (0, 10, "BEARISH"),   # no breadth at all
    ],
)
def test_breadth_level_boundaries(mock_db, monkeypatch, n_bullish, n_total, expected):
    """`breadth_level` is a stable machine token at documented bull_ratio boundaries.

    It is market BREADTH -- the share of tracked tickers with trend_score > 20 -- and nothing
    else. It was called `risk_level` and rendered as 風險等級 until 2026-09-02, which claimed a
    risk assessment (volatility, index level, drawdown, correlation) that this computation does
    not perform. See docs/specs/docs-reality-alignment.md.
    """
    import core.market

    monkeypatch.setattr(core.market, "get_db_connection", lambda: mock_db)
    cursor = mock_db.cursor()
    rows = []
    for i in range(n_total):
        trend = 30.0 if i < n_bullish else 10.0
        rows.append((f"T{i:04d}", 50.0, trend, 10.0, 10.0, 50.0, 0.0, 0.5,
                     "v4.latest", "2024-01-01 10:00:00"))
    cursor.executemany("INSERT INTO stock_scores VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    mock_db.commit()

    status = core.market.get_market_status()

    assert status["total_stocks"] == n_total
    assert status["breadth_level"] == expected
    # No compatibility alias: the misleading name is gone from the surface entirely.
    assert "risk_level" not in status


SCORE = "INSERT INTO stock_scores VALUES (?, 50, 30, 10, 10, 50, 0, ?, ?, ?)"


def test_ai_sentiment_is_unknown_without_ai_probabilities(mock_db, monkeypatch):
    """docs/specs/data-freshness-and-failures.md, rule 11: no number is not 0%."""
    import core.market

    monkeypatch.setattr(core.market, "get_db_connection", lambda: mock_db)
    rows = [("2330", None, "unknown", "2026-12-01 18:00:00"), ("2317", None, "unknown", "2026-12-01 18:00:00")]
    mock_db.executemany(SCORE, rows)
    status = core.market.get_market_status()
    assert status["ai_sentiment"] is None
    assert status["total_stocks"] == 2


def test_ai_sentiment_averages_the_probabilities_there_are(tmp_path, monkeypatch):
    import core.market

    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "m.db"))
    conn = core.market.get_db_connection()
    conn.executemany(SCORE, [
        ("2330", 0.5, "v4.1", "2026-12-01 18:00:00"),
        ("2317", None, "v4.1", "2026-12-01 18:00:00"),
        ("2454", 0.0, "v4.1", "2026-12-01 18:00:00"),
    ])
    conn.commit()
    conn.close()
    assert core.market.get_market_status()["ai_sentiment"] == 25.0


def test_market_status_uses_the_scores_the_lists_show(tmp_path, monkeypatch):
    """Rule 8: after a retrain with as many stocks, the new scores and not the old ones."""
    import core.market

    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "m.db"))
    conn = core.market.get_db_connection()
    conn.executemany(SCORE, [
        ("2330", 0.1, "v4.1", "2026-12-01 18:00:00"), ("2330", 0.7, "v4.2", "2026-12-02 18:00:00"),
    ])
    conn.commit()
    conn.close()
    assert core.market.get_market_status()["ai_sentiment"] == 70.0


def test_price_date_is_the_date_of_the_last_stored_bar(tmp_path, monkeypatch):
    import core.market

    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "m.db"))
    conn = core.market.get_db_connection()
    conn.executemany("INSERT INTO stock_history VALUES (?, ?, 1, 1, 1, ?, 1)", [
        ("1101", "2026-12-18", 1.0), ("2330", "2026-12-17", 1.0), ("2330", "2026-12-21", 1.0),
        ("9999", "2026-01-05", 1.0), ("9999", "2026-12-22", None),
    ])
    conn.commit()
    assert core.market.get_market_status()["price_date"] == "2026-12-21"
    conn.executemany(SCORE, [("2330", 0.7, "v4.2", "2026-12-02 18:00:00")])
    conn.commit()
    conn.close()
    assert core.market.get_market_status()["price_date"] == "2026-12-21"


def test_market_history_keeps_an_unknown_sentiment_unknown(mock_market_history):
    from core.market import save_market_history, get_market_history

    save_market_history({"bull_ratio": 50.0, "market_temp": 10.0, "ai_sentiment": None})
    assert get_market_history()[-1]["ai_sentiment"] is None
    save_market_history({"bull_ratio": 50.0, "market_temp": 10.0, "ai_sentiment": 0.0})
    assert get_market_history()[-1]["ai_sentiment"] == 0.0
