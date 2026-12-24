"""A stock whose price stands still, from the calculation to the replies of the API
(docs/specs/unknown-is-not-zero-indicators.md, rules 5, 6, 8). Real routes, temporary database."""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import core.config
from backend import recalculate
from backend.limiter import limiter
from backend.main import app
from backend.routes import stock as stock_route
from core import data as cdata
from core.market import get_market_status

HALTED, SHORT = "1101", "1102"
MOVING = ("2317", "2330")


def _store(ticker, close, high=None, low=None, volume=1000):
    close = np.asarray(close, dtype=float)
    days = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=len(close)).strftime("%Y-%m-%d")
    high, low = close if high is None else high, close if low is None else low
    conn = cdata.get_db_connection()
    conn.executemany(
        "INSERT INTO stock_history (ticker, date, open, high, low, close, volume) VALUES (?,?,?,?,?,?,?)",
        [(ticker, d, c, h, lo, c, volume) for d, c, h, lo in zip(days, close, high, low)],
    )
    conn.commit()
    conn.close()


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "flat.db"))
    monkeypatch.setattr(stock_route.stock_repo, "get_all_tw_stocks", lambda: [])
    monkeypatch.setattr(stock_route.stock_repo, "get_stock_name", lambda ticker: f"N{ticker}")
    stock_route.clear_api_caches()
    limiter.reset()

    rng = np.random.default_rng(3)
    for ticker in MOVING:
        close = 100 + np.cumsum(rng.normal(0.1, 1.0, 300))
        _store(ticker, close, close * 1.01, close * 0.99)
    # Rising for a year, then 25 days without a trade: the old formula paid a squeeze bonus for that.
    rising = np.linspace(50, 100, 275)
    _store(HALTED, np.concatenate([rising, np.full(25, 100.0)]),
           np.concatenate([rising * 1.01, np.full(25, 100.0)]),
           np.concatenate([rising * 0.99, np.full(25, 100.0)]))
    assert recalculate.recalculate_all(incremental=False)

    yield TestClient(app, raise_server_exceptions=False)
    stock_route.clear_api_caches()
    limiter.reset()


def _row(sql, *params):
    conn = cdata.get_db_connection()
    try:
        return dict(conn.execute(sql, params).fetchone())
    finally:
        conn.close()


def test_a_missing_score_is_stored_as_null(client):
    score = _row("SELECT * FROM stock_scores WHERE ticker = ?", HALTED)
    assert [score[f"{part}_score"] for part in ("total", "momentum", "volatility")] == [None] * 3
    assert score["last_price"] == 100.0
    indicators = _row("SELECT * FROM stock_indicators WHERE ticker = ?", HALTED)
    assert (indicators["rsi"], indicators["k_val"], indicators["d_val"], indicators["is_squeeze"]) == (None, None, None, 0)
    assert _row("SELECT total_score AS t FROM stock_scores WHERE ticker = '2330'")["t"] is not None


@pytest.mark.parametrize("url, score", [
    ("/api/v4/sniper/candidates", lambda row: row["rise_score"]),
    ("/api/top_picks", lambda row: row["score"]["total_score"]),
])
def test_lists_show_it_last_and_without_a_score(client, url, score):
    rows = client.get(url).json()
    assert [r["ticker"] for r in rows][-1] == HALTED and len(rows) == 3
    assert score(rows[-1]) is None
    assert all(score(r) is not None for r in rows[:-1])


def test_meta_and_legacy_detail_return_null(client):
    meta = client.get(f"/api/v4/meta?tickers={HALTED}").json()["data"][HALTED]
    assert (meta["total_score"], meta["signals"]["rsi"], meta["signals"]["squeeze"]) == (None, None, False)
    legacy = client.get(f"/api/stock/{HALTED}").json()["score"]
    assert (legacy["total_score"], legacy["momentum_score"]) == (None, None)
    assert "Squeeze" not in legacy["analysis"]["setup"] and "Oversold" not in legacy["analysis"]["momentum"]


@pytest.mark.parametrize("stored", [True, False])
def test_detail_says_why_there_is_no_score(client, stored):
    """From the stored score, and calculated anew when nothing is stored."""
    if not stored:
        conn = cdata.get_db_connection()
        conn.execute("DELETE FROM stock_scores")
        conn.commit()
        conn.close()
        stock_route.clear_api_caches()
    detail = client.get(f"/api/v4/stock/{HALTED}").json()
    assert detail["rise_score_breakdown"]["total"] is None
    assert detail["score_unavailable_reason"] == "no_price_movement"
    assert detail["signals"]["squeeze"] is False
    assert "壓縮" not in detail["analyst_summary"]
    assert client.get("/api/v4/stock/2330").json()["score_unavailable_reason"] is None


def test_too_few_days_is_another_reason(client):
    _store(SHORT, 50 + np.arange(12.0))
    detail = client.get(f"/api/v4/stock/{SHORT}").json()
    assert detail["rise_score_breakdown"]["total"] is None
    assert detail["score_unavailable_reason"] == "insufficient_history"


def test_the_market_breadth_does_not_count_it(client):
    assert get_market_status()["total_stocks"] == len(MOVING)
    conn = cdata.get_db_connection()
    conn.execute("DELETE FROM stock_scores WHERE ticker != ?", (HALTED,))
    conn.commit()
    conn.close()
    status = get_market_status()
    assert (status["total_stocks"], status["breadth_level"]) == (0, "UNKNOWN")
