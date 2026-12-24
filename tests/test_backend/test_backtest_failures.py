"""A backtest that cannot run says why, and draws from stored stocks (data-freshness-and-failures.md,
rules 16 and 17). Unlike test_backtest.py these tests use a real, temporary database."""
import json
import random

import numpy as np
import pandas as pd
import pytest

import core.config
from backend import backtest
from core import data as cdata

# Up to today: prices are loaded for a number of days back from now.
DAYS = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=400)


@pytest.fixture
def db(monkeypatch, tmp_path):
    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "backtest.db"))
    # The market list is large, and none of it is stored unless a test stores it.
    monkeypatch.setattr(
        backtest, "get_all_tw_stocks", lambda: [{"code": str(c), "name": f"N{c}"} for c in range(1000, 3000)]
    )
    monkeypatch.setattr(backtest, "is_model_available", lambda version=None: True)
    monkeypatch.setattr(backtest, "predict_prob", lambda df, version=None: {"prob": 0.9})

    def store(ticker, days=DAYS):
        rng = np.random.default_rng(int("".join(c for c in ticker if c.isdigit()) or 0))
        close = 100 + np.cumsum(rng.normal(0.05, 1.0, len(days)))
        conn = cdata.get_db_connection()
        conn.executemany(
            "INSERT INTO stock_history (ticker, date, open, high, low, close, volume) VALUES (?,?,?,?,?,?,?)",
            [(ticker, d.strftime("%Y-%m-%d"), c, c * 1.01, c * 0.99, c, 1000) for d, c in zip(days, close)],
        )
        conn.commit()
        conn.close()

    return store


def _execute(sql, *params):
    conn = cdata.get_db_connection()
    conn.execute(sql, params)
    conn.commit()
    conn.close()


def test_pool_is_every_stock_with_stored_prices(db):
    """Three stored stocks among a market list of 2,000 used to be missed by a sample of 300."""
    for ticker in ("1101", "2330", "2454"):
        db(ticker)
    db("AAPL")  # looked up once in the detail view; not part of this market
    result = backtest.run_time_machine(days_ago=30, limit=100)
    assert sorted(p["ticker"] for p in result["top_picks"]) == ["1101", "2330", "2454"]
    assert {p["name"] for p in result["top_picks"]} == {"N1101", "N2330", "N2454"}
    assert result["candidates_considered"] == 3
    assert result["excluded_no_price_rows"] == 0


def test_the_sample_is_repeatable_and_leaves_the_shared_generator_alone(db, monkeypatch):
    monkeypatch.setenv("BACKTEST_CANDIDATE_POOL", "3")
    for ticker in ("1101", "1102", "2317", "2330", "2454", "2603"):
        db(ticker)
    random.seed(7)
    expected = random.random()
    random.seed(7)
    first = backtest.run_time_machine(days_ago=30)
    assert random.random() == expected
    second = backtest.run_time_machine(days_ago=30)
    assert [p["ticker"] for p in first["top_picks"]] == [p["ticker"] for p in second["top_picks"]]
    assert first["candidates_considered"] == 3


def _assert_failure(result, error_code):
    assert result["error_code"] == error_code
    assert any("\u4e00" <= c <= "\u9fff" for c in result["error"]), "the reason is for a reader of Chinese"
    # A zero summary is what showed "0.00%" for a run that never happened.
    assert "summary" not in result
    json.dumps(result, allow_nan=False)


def test_no_stocks(db):
    _assert_failure(backtest.run_time_machine(days_ago=30), "no_stocks")


def test_no_model_says_how_to_get_one(db, monkeypatch):
    db("2330")
    monkeypatch.setattr(backtest, "is_model_available", lambda version=None: False)
    result = backtest.run_time_machine(days_ago=30)
    _assert_failure(result, "no_model")
    assert "python backend/train_ai.py" in result["error"]


def test_a_missing_version_is_named(db, monkeypatch):
    db("2330")
    monkeypatch.setattr(backtest, "is_model_available", lambda version=None: version is None)
    result = backtest.run_time_machine(days_ago=30, version="v4.20240101_0900")
    _assert_failure(result, "no_model")
    assert "v4.20240101_0900" in result["error"]
    assert "error" not in backtest.run_time_machine(days_ago=30, version="latest")


def test_no_data_when_the_history_is_shorter_than_the_run(db):
    db("2330", DAYS[:20])
    _assert_failure(backtest.run_time_machine(days_ago=30), "no_data")


def test_no_picks_below_the_threshold(db, monkeypatch):
    db("2330")
    monkeypatch.setattr(backtest, "predict_prob", lambda df, version=None: {"prob": 0.01})
    result = backtest.run_time_machine(days_ago=30)
    _assert_failure(result, "no_picks")
    assert result["candidates_considered"] == 1


@pytest.mark.parametrize("params", [
    {"days_ago": 0}, {"days_ago": 1}, {"days_ago": 30, "limit": 0}, {"days_ago": 30, "version": "../x"},
])
def test_bad_parameters(db, params):
    db("2330")
    _assert_failure(backtest.run_time_machine(**params), "bad_parameters")


def test_a_bar_without_a_close_does_not_break_the_run(db):
    """One such bar on the entry day, inside the window or at the end was a 500 for the whole run."""
    days = [d.strftime("%Y-%m-%d") for d in DAYS]
    db("2330")
    db("2454")
    for day in (days[-30], days[-20], days[-1]):
        _execute("UPDATE stock_history SET close = NULL WHERE ticker = '2454' AND date = ?", day)
    result = backtest.run_time_machine(days_ago=30)
    json.dumps(result["summary"], allow_nan=False)
    by_ticker = {p["ticker"]: p for p in result["top_picks"]}
    assert set(by_ticker) == {"2330", "2454"}
    assert by_ticker["2454"]["entry_date"].strftime("%Y-%m-%d") == days[-31]
    assert by_ticker["2454"]["current_price"] > 0


def test_a_missing_rise_score_is_null_in_the_reply(db, monkeypatch):
    db("2330")
    db("2454")
    from core import rise_score_v2
    real = rise_score_v2.calculate_rise_score_v2
    monkeypatch.setattr(
        rise_score_v2, "calculate_rise_score_v2",
        lambda df: real(df).assign(total_score_v2=np.nan if df["close"].iloc[0] > 101 else 50.0),
    )
    result = backtest.run_time_machine(days_ago=30)
    assert {p["rise_score_at_entry"] for p in result["top_picks"]} == {None, 50.0}


def test_an_unreadable_database_ends_the_run(db, monkeypatch):
    """It is not "no stock had prices"."""
    db("2330")

    def unreadable(*_args, **_kwargs):
        raise RuntimeError("database disk image is malformed")

    monkeypatch.setattr(backtest, "_load_from_db", unreadable)
    with pytest.raises(RuntimeError):
        backtest.run_time_machine(days_ago=30)
