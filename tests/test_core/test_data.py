import pytest
import sqlite3
import pandas as pd
from core import data

def test_standardize_ticker():
    """Verify ticker standardization correctly strips TW and TWO suffixes."""
    assert data.standardize_ticker("2330.TW") == "2330"
    assert data.standardize_ticker("6510.TWO") == "6510"
    assert data.standardize_ticker("2330") == "2330"
    assert data.standardize_ticker("") == ""
    assert data.standardize_ticker(None) is None

def test_init_db_creates_tables(mock_db):
    """Verify init_db correctly creates schema (mock_db runs init equivalent)."""
    # Note: mock_db fixture in conftest.py already creates our tables.
    # Let's verify the tables exist with the right columns.
    cursor = mock_db.cursor()
    
    # Check if stock_scores exists
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='stock_scores'")
    assert cursor.fetchone() is not None
    
    # Check structure matches data.py requirements
    cursor.execute("PRAGMA table_info(stock_scores)")
    columns = {row[1] for row in cursor.fetchall()}
    
    expected = {'ticker', 'total_score', 'trend_score', 'momentum_score', 
                'volatility_score', 'last_price', 'change_percent', 
                'ai_probability', 'model_version', 'updated_at'}
    assert expected.issubset(columns)

def test_save_and_load_from_db(mock_db, monkeypatch, tmp_path):
    """Verify we can save and read scores."""
    from core import data
    import core.config
    
    # mock_db creates test_stocks.db in tmp_path
    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "test_stocks.db"))
    
    scores = {
        'total_score_v2': 85.0,
        'trend_score_v2': 30.0,
        'momentum_score_v2': 25.0,
        'volatility_score_v2': 30.0,
        'last_price': 100.0,
        'change_percent': 2.5
    }
    
    # Call save score
    data.save_score_to_db("2330", scores, ai_prob=80.0, model_version="v4.test")
                     
    # Fetch it
    df = data.get_top_scores_from_db(limit=10)
    
    assert len(df) == 1
    assert df[0]['ticker'] == "2330"
    assert df[0]['total_score'] == 85.0
    assert df[0]['model_version'] == "v4.test"
    assert df[0]['ai_probability'] == 80.0


def test_get_stock_name_auto_initializes_cache(monkeypatch):
    from core import data

    data._tw_stocks_cache["name_map"] = {}

    def fake_all_stocks():
        data._tw_stocks_cache["name_map"] = {"2330": "TSMC"}
        data._tw_stocks_cache["data"] = [{"code": "2330", "name": "TSMC"}]
        return data._tw_stocks_cache["data"]

    monkeypatch.setattr(data, "get_all_tw_stocks", fake_all_stocks)

    assert data.get_stock_name("2330.TW") == "TSMC"


def test_fetch_stock_data_calls_yfinance_without_timeout(monkeypatch):
    from core import data

    monkeypatch.setattr(data, "load_from_db", lambda *_args, **_kwargs: pd.DataFrame())
    monkeypatch.setattr(data, "save_to_db", lambda *_args, **_kwargs: None)

    call_kwargs = {}

    class FakeTicker:
        def history(self, **kwargs):
            call_kwargs.update(kwargs)
            return pd.DataFrame(
                {
                    "Date": pd.date_range("2024-01-01", periods=3, freq="D"),
                    "Open": [1, 1, 1],
                    "High": [1, 1, 1],
                    "Low": [1, 1, 1],
                    "Close": [1, 1, 1],
                    "Volume": [100, 100, 100],
                }
            )

    monkeypatch.setattr(data.yf, "Ticker", lambda _ticker: FakeTicker())

    out = data.fetch_stock_data("2330", days=10, force_download=True)

    assert not out.empty
    assert call_kwargs.get("period") == "10d"
    assert call_kwargs.get("auto_adjust") is True
    assert "timeout" not in call_kwargs


def test_fetch_stock_data_uses_live_download_when_db_is_behind(monkeypatch):
    from core import data

    stale_df = pd.DataFrame(
        {
            "date": pd.to_datetime([pd.Timestamp.now() - pd.Timedelta(days=1)]),
            "open": [100.0],
            "high": [101.0],
            "low": [99.0],
            "close": [100.0],
            "volume": [1000],
        }
    )

    monkeypatch.setattr(data, "load_from_db", lambda *_args, **_kwargs: stale_df)
    monkeypatch.setattr(data, "save_to_db", lambda *_args, **_kwargs: None)
    # Downloaded before the last session closed.
    before_the_close = data._last_final_session() - pd.Timedelta(hours=1)
    monkeypatch.setattr(data, "_load_price_fetch", lambda _t: (before_the_close, 730))

    class FakeTicker:
        def history(self, **_kwargs):
            return pd.DataFrame(
                {
                    "Date": pd.date_range("2024-01-01", periods=2, freq="D"),
                    "Open": [100.0, 101.0],
                    "High": [101.0, 102.0],
                    "Low": [99.0, 100.0],
                    "Close": [100.5, 101.5],
                    "Volume": [1000, 1200],
                }
            )

    monkeypatch.setattr(data.yf, "Ticker", lambda _ticker: FakeTicker())

    out = data.fetch_stock_data("2330", days=30, force_download=False)
    assert len(out) == 2


def test_get_latest_score_for_ticker_returns_latest_row(mock_db, monkeypatch, tmp_path):
    import core.config

    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "test_stocks.db"))

    data.save_score_to_db(
        "2330",
        {
            "total_score": 70,
            "trend_score": 20,
            "momentum_score": 25,
            "volatility_score": 25,
            "last_price": 100,
            "change_percent": 1.2,
        },
        ai_prob=0.6,
        model_version="v4.0",
    )
    data.save_score_to_db(
        "2330",
        {
            "total_score": 75,
            "trend_score": 25,
            "momentum_score": 25,
            "volatility_score": 25,
            "last_price": 101,
            "change_percent": 1.4,
        },
        ai_prob=0.7,
        model_version="v4.1",
    )

    latest = data.get_latest_score_for_ticker("2330")
    assert latest is not None
    assert latest["model_version"] == "v4.1"
    assert latest["last_price"] == 101


def test_get_all_tw_stocks_initializes_name_map_when_twstock_missing(monkeypatch):
    from core import data

    data._tw_stocks_cache["data"] = []
    data._tw_stocks_cache["last_updated"] = 0
    data._tw_stocks_cache["name_map"] = None

    monkeypatch.setattr(data, "twstock", None)
    monkeypatch.setattr(data, "_live_universe", lambda: [])  # no network in tests
    monkeypatch.setattr(data.os.path, "exists", lambda _p: False)

    stocks = data.get_all_tw_stocks()

    assert stocks == []
    assert data._tw_stocks_cache["name_map"] == {}
    assert data.get_stock_name("2330.TW") is None


def test_load_indicators_for_tickers_returns_map(mock_db, monkeypatch, tmp_path):
    from core import data
    import core.config

    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "test_stocks.db"))
    conn = data.get_db_connection()
    conn.execute(
        """
        INSERT INTO stock_indicators (ticker, rsi, macd, macd_signal, updated_at)
        VALUES (?, ?, ?, ?, datetime('now'))
        """,
        ("2330", 55.5, 1.2, 0.8),
    )
    conn.execute(
        """
        INSERT INTO stock_indicators (ticker, rsi, macd, macd_signal, updated_at)
        VALUES (?, ?, ?, ?, datetime('now'))
        """,
        ("2317", 45.2, -0.3, -0.6),
    )
    conn.commit()
    conn.close()

    out = data.load_indicators_for_tickers(["2330", "2317", "9999"])

    assert set(out.keys()) == {"2330", "2317"}
    assert out["2330"]["rsi"] == 55.5
    assert out["2317"]["macd_signal"] == -0.6


def test_get_stock_name_threadsafe_missing_map(monkeypatch):
    from core import data

    data._tw_stocks_cache["name_map"] = None
    data._tw_stocks_cache["data"] = None

    monkeypatch.setattr(data, "get_all_tw_stocks", lambda: [])
    assert data.get_stock_name("2330.TW") is None


def test_get_ticker_suffix_us_crypto():
    """Verify get_ticker_suffix returns empty string for US/Crypto stocks."""
    from core import data
    assert data.get_ticker_suffix("AAPL") == ""
    assert data.get_ticker_suffix("BTC-USD") == ""
    assert data.get_ticker_suffix("MSFT") == ""
    assert data.get_ticker_suffix("2330") in (".TW", ".TWO")


# --- Universe completeness (feature/data-universe-completeness) -------------

def test_get_all_tw_stocks_uses_live_source(monkeypatch, tmp_path):
    """Live source is the primary universe; entries carry market + kind (incl. ETF)."""
    from core import data
    import core.config

    monkeypatch.setattr(core.config, "STOCK_LIST_CACHE", str(tmp_path / "cache.json"))
    data._tw_stocks_cache.update({"data": None, "last_updated": 0, "name_map": None})

    live = [
        {"code": "2330", "name": "台積電", "market": "上市", "kind": "股票"},
        {"code": "0050", "name": "元大台灣50", "market": "上市", "kind": "ETF"},
    ]
    monkeypatch.setattr(data, "_live_universe", lambda: live)

    out = data.get_all_tw_stocks()
    by = {s["code"]: s for s in out}
    assert by["0050"]["kind"] == "ETF"
    assert by["2330"]["market"] == "上市"
    assert data.get_stock_name("2330.TW") == "台積電"


def test_get_all_tw_stocks_fallback_to_twstock_includes_etf(monkeypatch, tmp_path):
    """When live returns nothing, twstock fallback is used and ETFs are included."""
    import types
    from core import data
    import core.config

    monkeypatch.setattr(core.config, "STOCK_LIST_CACHE", str(tmp_path / "cache.json"))
    data._tw_stocks_cache.update({"data": None, "last_updated": 0, "name_map": None})
    monkeypatch.setattr(data, "_live_universe", lambda: [])

    fake_codes = {
        "2330": types.SimpleNamespace(type="股票", market="上市", name="台積電"),
        "0050": types.SimpleNamespace(type="ETF", market="上市", name="元大台灣50"),
        "6488": types.SimpleNamespace(type="股票", market="上櫃", name="環球晶"),
        "1234": types.SimpleNamespace(type="特別股", market="上市", name="排除我"),
    }
    monkeypatch.setattr(data, "twstock", types.SimpleNamespace(codes=fake_codes))

    out = data.get_all_tw_stocks()
    by = {s["code"]: s for s in out}
    assert by["0050"]["kind"] == "ETF"
    assert by["6488"]["market"] == "上櫃"
    assert "1234" not in by  # neither 股票 nor ETF -> excluded


def test_get_all_tw_stocks_never_overwrites_good_cache_with_empty(monkeypatch, tmp_path):
    """A failed live fetch + no twstock must not blank out a populated in-memory list."""
    from core import data
    import core.config

    monkeypatch.setattr(core.config, "STOCK_LIST_CACHE", str(tmp_path / "cache.json"))
    good = [{"code": "2330", "name": "台積電", "market": "上市", "kind": "股票"}]
    data._tw_stocks_cache.update({"data": good, "last_updated": 0, "name_map": None})  # stale
    monkeypatch.setattr(data, "_live_universe", lambda: [])
    monkeypatch.setattr(data, "twstock", None)

    out = data.get_all_tw_stocks()
    assert out == good


def test_normalize_loaded_drops_phantom_codes():
    """Corrupted cache rows (None / 'None' / empty code) must not leak phantom tickers."""
    from core import data
    out = data._normalize_loaded([
        {"code": "2330", "name": "台積電", "market": "上市", "kind": "股票"},
        {"code": None, "name": "x"},
        {"code": "None", "name": "y"},
        {"code": "", "name": "z"},
    ])
    assert [s["code"] for s in out] == ["2330"]


def test_refresh_stock_universe_force_refetches(monkeypatch, tmp_path):
    """AC3: force=True bypasses the fresh in-memory cache and re-fetches live."""
    import time as _time
    from core import data
    import core.config

    monkeypatch.setattr(core.config, "STOCK_LIST_CACHE", str(tmp_path / "cache.json"))
    data._tw_stocks_cache.update({
        "data": [{"code": "9999", "name": "old", "market": "上市", "kind": "股票"}],
        "last_updated": _time.time(),  # deliberately fresh
        "name_map": None,
    })
    calls = {"n": 0}

    def fake_live():
        calls["n"] += 1
        return [{"code": "2330", "name": "台積電", "market": "上市", "kind": "股票"}]

    monkeypatch.setattr(data, "_live_universe", fake_live)
    out = data.refresh_stock_universe(force=True)
    assert calls["n"] == 1  # refetched despite fresh memory cache
    assert {s["code"] for s in out} == {"2330"}


def test_backfill_history_invokes_fetch_for_short(monkeypatch):
    """AC4: backfill derives short tickers and reuses fetch_stock_data, counting hits."""
    from core import data

    monkeypatch.setattr(data, "report_history_coverage", lambda *a, **k: {"short": ["1111", "2222"]})
    fetched = []

    def fake_fetch(code, days=730, force_download=False):
        fetched.append(code)
        return pd.DataFrame({"close": [1]}) if code == "1111" else pd.DataFrame()

    monkeypatch.setattr(data, "fetch_stock_data", fake_fetch)
    res = data.backfill_history(limit=5)
    assert res["attempted"] == 2
    assert res["fetched"] == 1  # only 1111 returned data
    assert fetched == ["1111", "2222"]


def test_report_history_coverage_counts(mock_db, monkeypatch, tmp_path):
    """Coverage report classifies tickers by available history depth."""
    from core import data
    import core.config

    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "test_stocks.db"))
    conn = data.get_db_connection()

    def seed(ticker, n):
        dates = pd.date_range("2018-01-01", periods=n, freq="D").strftime("%Y-%m-%d")
        rows = [(ticker, d, 1.0, 1.0, 1.0, 1.0, 100) for d in dates]
        conn.executemany(
            "INSERT OR REPLACE INTO stock_history (ticker,date,open,high,low,close,volume)"
            " VALUES (?,?,?,?,?,?,?)",
            rows,
        )

    seed("1111", 130)  # >= MIN_PREDICT(120), < MIN_TRAIN(260)
    seed("2222", 300)  # >= both
    seed("3333", 50)   # short
    conn.commit()
    conn.close()

    cov = data.report_history_coverage(["1111", "2222", "3333"])
    assert cov["universe"] == 3
    assert cov["with_predict_rows"] == 2
    assert cov["with_train_rows"] == 1
    assert "3333" in cov["short"]
    assert "2222" not in cov["short"]


# --- Freshness and failures (docs/specs/data-freshness-and-failures.md) ------

@pytest.fixture
def db(monkeypatch, tmp_path):
    import core.config

    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "data.db"))
    monkeypatch.setattr(core.config, "STOCK_LIST_CACHE", str(tmp_path / "list.json"))
    monkeypatch.setattr(data, "_tw_stocks_cache", {"data": None, "last_updated": 0, "name_map": None})
    monkeypatch.setattr(data, "_ticker_suffix_map", {})
    return data


def _add_scores(version, stocks, updated_at, first=1000):
    conn = data.get_db_connection()
    conn.executemany(
        "INSERT INTO stock_scores (ticker, total_score, model_version, updated_at) VALUES (?, ?, ?, ?)",
        [(str(first + i), 50.0, version, updated_at) for i in range(stocks)],
    )
    conn.commit()
    conn.close()


@pytest.mark.parametrize("new_stocks, expected", [
    (10, "v4.new"),  # as many stocks: the one calculated last, not the older version string
    (8, "v4.new"),   # exactly 80% of the largest set
    (7, "v4.old"),   # still being calculated
])
def test_lists_show_the_newest_complete_set_of_scores(db, new_stocks, expected):
    _add_scores("v4.old", 10, "2026-12-01 18:00:00")
    _add_scores("v4.new", new_stocks, "2026-12-02 18:00:00.000001")
    assert db.get_display_model_version() == expected
    assert {r["model_version"] for r in db.get_top_scores_from_db()} == {expected}


def test_scores_without_a_version_do_not_decide_which_set_is_shown(db):
    assert db.get_display_model_version() is None
    _add_scores(None, 30, "2026-12-03 18:00:00")
    assert db.get_display_model_version() is None
    assert db.get_top_scores_from_db() == []
    _add_scores("v4.new", 5, "2026-12-02 18:00:00")
    assert db.get_display_model_version() == "v4.new"
    assert len(db.get_top_scores_from_db()) == 5


def test_a_version_asked_for_by_name_is_the_one_returned(db):
    _add_scores("v4.old", 2, "2026-12-01 18:00:00")
    _add_scores("v4.new", 10, "2026-12-02 18:00:00")
    assert {r["model_version"] for r in db.get_top_scores_from_db(version="v4.old")} == {"v4.old"}


def test_an_indicator_that_could_not_be_computed_is_stored_as_unknown(db):
    frame = pd.DataFrame({"rsi": [float("nan")], "macd": [1.5], "is_squeeze": [1]})
    db.save_indicators_to_db("2330.TW", frame, model_version="v4.1")
    for ticker in ("2330", "2330.TW"):
        row = db.load_indicators_from_db(ticker)
        assert row["rsi"] is None and row["sma_60"] is None
        assert row["macd"] == 1.5 and row["is_squeeze"] == 1


def test_sparklines_hold_the_last_bars_whatever_their_dates(db):
    def add(ticker, last_day, n, first_close):
        days = pd.bdate_range(end=last_day, periods=n).strftime("%Y-%m-%d")
        db.save_to_db(ticker, pd.DataFrame({
            "date": days, "open": 1.0, "high": 1.0, "low": 1.0,
            "close": [first_close + i for i in range(n)], "volume": 1,
        }))

    add("2330", "2020-06-12", 40, 100.0)
    add("2317", "2026-12-18", 5, 50.0)
    # A bar without a close, as older versions saved them, is no point and does not count as one.
    conn = db.get_db_connection()
    conn.executemany("INSERT INTO stock_history (ticker, date) VALUES (?, ?)",
                     [("2330", "2020-06-15"), ("2317", "2026-12-21")])
    conn.commit()
    conn.close()

    out = db.load_sparklines_from_db(["2330", "2317", "9999", "2330"], days=30)
    assert set(out) == {"2330", "2317"}
    assert [p["close"] for p in out["2330"]] == [110.0 + i for i in range(30)]
    assert out["2330"][-1]["date"] == "2020-06-12"
    assert [p["close"] for p in out["2317"]] == [50.0, 51.0, 52.0, 53.0, 54.0]


def _use_list(db, stocks):
    db._set_universe_cache(db._normalize_loaded(stocks), db.time.time())


def test_search_finds_a_part_of_the_code_or_the_name(db):
    _use_list(db, [
        {"code": "1101", "name": "台泥", "market": "上市"},
        {"code": "2330", "name": "台積電", "market": "上市"},
        {"code": "5347", "name": "世界", "market": "上櫃"},
        {"code": "6451", "name": "訊芯-KY", "market": "上市"},
    ])
    _add_scores("v4.1", 1, "2026-12-01 18:00:00", first=2330)
    _add_scores("v4.1", 1, "2026-12-01 18:00:00", first=9330)  # no longer in the list

    assert db.search_stocks_global("積電") == [{"ticker": "2330", "name": "台積電"}]
    assert [r["ticker"] for r in db.search_stocks_global("台")] == ["2330", "1101"]  # stored data first
    assert [r["ticker"] for r in db.search_stocks_global("33")] == ["2330", "9330"]
    assert db.search_stocks_global("9330") == [{"ticker": "9330", "name": "9330"}]
    assert [r["ticker"] for r in db.search_stocks_global("ky")] == ["6451"]
    assert [r["ticker"] for r in db.search_stocks_global(" 2330.TW ")] == ["2330"]


@pytest.mark.parametrize("query", ["%", "_", "2_30", "2%0", " "])
def test_search_has_no_wildcards(db, query):
    _use_list(db, [{"code": "2330", "name": "台積電", "market": "上市"}])
    _add_scores("v4.1", 1, "2026-12-01 18:00:00", first=2330)
    assert db.search_stocks_global(query) == []


def test_search_returns_ten_stocks_with_the_exact_code_first(db):
    _use_list(db, [{"code": "0050", "name": "元大台灣50", "market": "上市"}])
    _add_scores("v4.1", 30, "2026-12-01 18:00:00", first=10050)
    _add_scores("v4.1", 5, "2026-12-01 18:00:00", first=100500)
    out = db.search_stocks_global("0050")
    assert out[0] == {"ticker": "0050", "name": "元大台灣50"}
    assert len(db.search_stocks_global("100")) == 10


@pytest.mark.parametrize("source", ["list", "twstock"])
def test_otc_suffix_covers_etfs_and_codes_with_a_letter(db, monkeypatch, source):
    from types import SimpleNamespace

    codes = {
        "2330": ("股票", "上市"), "6488": ("股票", "上櫃"), "006201": ("ETF", "上櫃"),
        "00679B": ("ETF", "上櫃"), "00631L": ("ETF", "上市"),
    }
    if source == "list":
        monkeypatch.setattr(data, "twstock", None)
        _use_list(db, [{"code": c, "name": c, "market": m, "kind": k} for c, (k, m) in codes.items()])
    else:
        monkeypatch.setattr(data, "twstock", SimpleNamespace(
            codes={c: SimpleNamespace(type=k, market=m, name=c) for c, (k, m) in codes.items()}))

    for code, (_kind, market) in codes.items():
        assert db.get_ticker_suffix(code) == (".TWO" if market == "上櫃" else ".TW"), code
    assert db.get_ticker_suffix("00679b") == ".TWO"
    assert db.get_ticker_suffix("AAPL") == ""


def test_without_any_list_the_next_attempt_waits_60_seconds(db, monkeypatch):
    now = [1_000_000.0]
    attempts = []

    def slow_outage():
        attempts.append(now[0])
        now[0] += 90  # the wait counts from the end of an attempt, however long it took
        return []

    monkeypatch.setattr(data, "twstock", None)
    monkeypatch.setattr(data, "_live_universe", slow_outage)
    monkeypatch.setattr(data.time, "time", lambda: now[0])

    for _ in range(15):  # one lookup per row of a list
        assert db.get_stock_name("2330") is None
    assert len(attempts) == 1
    now[0] += 59
    db.get_all_tw_stocks()
    assert len(attempts) == 1
    db.refresh_stock_universe(force=True)
    assert len(attempts) == 2
    now[0] += 60
    db.get_all_tw_stocks()
    assert len(attempts) == 3


def test_a_fallback_list_does_not_replace_the_file_of_a_live_one(db, monkeypatch):
    """The file counts as fresh for 24 h: a fallback in it would hide the live list for a day."""
    import json
    import os
    from types import SimpleNamespace
    import core.config

    good = [{"code": "7777", "name": "新上市", "market": "上市", "kind": "股票"}]
    with open(core.config.STOCK_LIST_CACHE, "w", encoding="utf-8") as f:
        json.dump(good, f)
    os.utime(core.config.STOCK_LIST_CACHE, (0, 0))
    monkeypatch.setattr(data, "_live_universe", lambda: [])
    monkeypatch.setattr(data, "twstock", SimpleNamespace(
        codes={"2330": SimpleNamespace(type="股票", market="上市", name="台積電")}))

    assert [s["code"] for s in db.get_all_tw_stocks()] == ["2330"]
    assert [s["code"] for s in db.refresh_stock_universe(force=True)] == ["2330"]
    with open(core.config.STOCK_LIST_CACHE, encoding="utf-8") as f:
        assert json.load(f) == good

    # Without twstock the file is the last resort, however old.
    monkeypatch.setattr(data, "twstock", None)
    monkeypatch.setattr(data, "_tw_stocks_cache", {"data": None, "last_updated": 0, "name_map": None})
    assert [s["code"] for s in db.get_all_tw_stocks()] == ["7777"]


def test_a_missing_twstock_is_logged():
    """Names and OTC suffixes depend on it, so its absence must not be silent."""
    import subprocess
    import sys
    import core.config

    code = "import sys; sys.modules['twstock'] = None; import core.data"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=core.config.BASE_DIR)
    assert out.returncode == 0, out.stderr
    assert "WARNING: twstock cannot be imported" in out.stderr
