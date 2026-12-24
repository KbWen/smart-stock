"""The API says what is stored, and "unknown" for what is not (data-freshness-and-failures.md, rules 4,
10, 14, 16 and 18). Every test runs the real routes on a temporary database."""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import core.config
from backend.limiter import limiter
from backend.main import app
from backend.routes import stock as stock_route
from backend.routes import strategies as strategies_route
from backend.routes import transparency as transparency_route
from backend.services.v4_stock_detail_service import technical_summary
from core import data as cdata
from core.indicators_v2 import compute_v4_indicators
from core.rise_score_v2 import calculate_rise_score_v2

XHR = {"X-Requested-With": "XMLHttpRequest"}
CANDIDATES = "/api/v4/sniper/candidates"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "api.db"))
    monkeypatch.setattr(stock_route.stock_repo, "get_all_tw_stocks", lambda: [])
    monkeypatch.setattr(stock_route.stock_repo, "get_stock_name", lambda ticker: f"N{ticker}")

    def offline(ticker, **_kwargs):
        raise AssertionError(f"no test here may download {ticker}")

    monkeypatch.setattr(stock_route.stock_repo, "fetch_price_history", offline)
    stock_route.clear_api_caches()
    limiter.reset()
    # Without the context manager: no startup hooks, and unhandled errors reach the 500 handler.
    yield TestClient(app, raise_server_exceptions=False)
    stock_route.clear_api_caches()
    limiter.reset()


def _store_prices(ticker, rows=320, seed=1):
    rng = np.random.default_rng(seed)
    close = 100 + np.cumsum(rng.normal(0.1, 1.0, rows))
    # Up to today: prices are loaded for a number of days back from now.
    days = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=rows).strftime("%Y-%m-%d")
    conn = cdata.get_db_connection()
    conn.executemany(
        "INSERT INTO stock_history (ticker, date, open, high, low, close, volume) VALUES (?,?,?,?,?,?,?)",
        [(ticker, d, c, c * 1.01, c * 0.99, c, int(v))
         for d, c, v in zip(days, close, rng.integers(1_000, 5_000, rows))],
    )
    conn.commit()
    conn.close()


def _store_score(ticker, total=70.0, version="v4.20260101_0000", **extra):
    cdata.save_score_to_db(
        ticker,
        {"total_score": total, "trend_score": 40.0, "momentum_score": 20.0, "volatility_score": 10.0,
         "last_price": 100.0, "change_percent": 1.0, **extra},
        ai_prob=None,
        model_version=version,
    )


def _store_indicators(ticker, **values):
    row = {"rsi": 61.0, "macd": 2.0, "macd_signal": 1.5, "sma_20": 95.0, "sma_60": 90.0, "rel_vol": 1.8,
           "is_squeeze": 1, "kd_cross_flag": 0, **values}
    cdata.save_indicators_to_db(ticker, pd.DataFrame([row]))


def _execute(sql, *params):
    conn = cdata.get_db_connection()
    conn.execute(sql, params)
    conn.commit()
    conn.close()


# --- Candidates --------------------------------------------------------------------------------------


def test_candidates_carry_the_stored_signals(client):
    _store_score("2330")
    _store_indicators("2330")
    row = client.get(CANDIDATES).json()[0]
    assert row["signals"] == {"squeeze": True, "golden_cross": False, "volume_spike": True}
    assert (row["rsi_14"], row["macd_diff"], row["volume_ratio"]) == (61.0, 0.5, 1.8)


def test_candidates_without_indicators_are_null_not_neutral(client):
    _store_score("2330")
    row = client.get(CANDIDATES).json()[0]
    assert row["rise_score"] == 70.0
    assert [row[k] for k in ("rsi_14", "macd_diff", "volume_ratio", "signals")] == [None] * 4


def test_candidates_use_the_stored_score_of_a_sync_without_a_model(client, monkeypatch):
    """Such rows have the version "unknown". Recomputing all of them took seconds per request."""
    _store_score("2330", version="unknown")

    def recompute(ticker):
        raise AssertionError("a stored score must not be recomputed")

    monkeypatch.setattr(stock_route.stock_repo, "load_price_history", recompute)
    assert client.get(CANDIDATES).json()[0]["rise_score"] == 70.0


def test_candidates_recompute_scores_of_an_old_formula(client):
    _store_prices("2330")
    _store_score("2330", total=1.0, version="v3.20250101_0000")
    row = client.get(CANDIDATES).json()[0]
    computed = calculate_rise_score_v2(compute_v4_indicators(cdata.load_from_db("2330"))).iloc[-1]
    assert row["rise_score"] == round(float(computed["total_score_v2"]), 1) != 1.0
    assert row["rsi_14"] == round(float(computed["rsi"]), 1)
    assert row["signals"]["volume_spike"] is bool(computed["rel_vol"] > 1.5)


def test_recomputed_candidates_ask_for_the_model_that_was_named(client, monkeypatch):
    import backend.services.v4_candidates_service as candidates_service

    _store_prices("2330")
    _store_score("2330", version="legacy")
    asked = []
    monkeypatch.setattr(candidates_service, "predict_prob", lambda df, version=None: asked.append(version))
    assert client.get(CANDIDATES, params={"version": "legacy"}).json()[0]["ai_prob"] is None
    assert asked == ["legacy"]


@pytest.mark.parametrize("version", ["", "latest"])
def test_latest_and_empty_mean_no_version(client, version):
    """"latest" filtered for rows stored under that name, and an empty answer was then cached."""
    _store_score("2330")
    assert len(client.get(CANDIDATES, params={"version": version}).json()) == 1
    assert len(client.get(CANDIDATES).json()) == 1
    assert len(client.get("/api/top_picks", params={"version": version}).json()) == 1


def test_candidates_refuse_a_version_that_cannot_exist(client):
    for version in ("junk", "v4.2", "../../etc/passwd"):
        assert client.get(CANDIDATES, params={"version": version}).status_code == 422
    for version in ("unknown", "legacy", "v4.20260101_0000"):
        assert client.get(CANDIDATES, params={"version": version}).status_code == 200


def test_candidates_cache_drops_expired_entries(client, monkeypatch):
    service = stock_route.v4_candidates_service
    monkeypatch.setattr(service, "cache_ttl_seconds", 0)
    for minute in range(5):
        client.get(CANDIDATES, params={"version": f"v4.20260101_000{minute}"})
    assert len(service._cache) == 1


# --- Meta --------------------------------------------------------------------------------------------


def test_meta_is_null_for_the_half_that_is_missing(client):
    _store_score("1101")
    _store_indicators("2330")
    data = client.get("/api/v4/meta?tickers=1101,2330").json()["data"]

    assert data["1101"]["total_score"] == 70.0
    assert [data["1101"]["signals"][k] for k in ("rsi", "macd_diff", "rel_vol")] == [None] * 3

    scores = ("total_score", "trend_score", "momentum_score", "volatility_score", "last_price", "change_percent")
    assert [data["2330"][k] for k in scores] == [None] * 6
    assert data["2330"]["signals"]["rsi"] == 61.0
    assert data["2330"]["signals"]["volume_spike"] is True


# --- Detail ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("price, sma_20, sma_60, expected", [
    (110, 100, 90, "強勢多頭：股價站穩 SMA20 與 SMA60 之上。"),
    (110, 100, 105, "回穩：股價於 SMA20 上方蓄積動能。"),
    (95, 100, 90, "整理：股價位於 SMA20 與 SMA60 之間。"),
    (80, 100, 90, "弱勢：股價位於 SMA20 與 SMA60 之下。"),
    (80, 90, 100, "弱勢：股價位於 SMA20 與 SMA60 之下。"),
])
def test_summary_says_where_the_price_really_is(price, sma_20, sma_60, expected):
    row = {"sma_20": sma_20, "sma_60": sma_60, "rsi": 30.0}
    assert technical_summary(price, row, False, False) == expected


@pytest.mark.parametrize("missing", [None, float("nan"), 0.0])
def test_summary_is_silent_about_a_missing_average(missing):
    text = technical_summary(100, {"sma_20": 90.0, "sma_60": missing, "rsi": 55.0}, False, False)
    assert text == "動能：RSI 位於多方區間（40–70）。"


def test_summary_without_any_indicator_is_not_called_neutral():
    assert technical_summary(100, {}, False, False) == "技術指標資料不足，無法產生摘要。"
    # A price that stands still: it equals its averages, and there is no RSI to call it neutral by.
    standing = {"sma_20": 100.0, "sma_60": 100.0, "rsi": float("nan")}
    assert technical_summary(100, standing, False, False) == "技術指標資料不足，無法產生摘要。"
    assert technical_summary(100, {"sma_20": 100.0, "sma_60": 90.0, "rsi": 30.0}, False, False).startswith("目前為中性盤整")


def test_detail_of_a_price_below_its_20_day_average(client):
    """The stored-score branch used to say "above SMA20" whenever SMA20 was above SMA60."""
    _store_score("2330", last_price=92.0)
    _store_indicators("2330", rsi=30.0, rel_vol=1.0, is_squeeze=0)
    summary = client.get("/api/v4/stock/2330").json()["analyst_summary"]
    assert summary == "整理：股價位於 SMA20 與 SMA60 之間。"


def test_detail_without_stored_indicators_reads_them_from_the_prices(client):
    _store_prices("2330")
    last = compute_v4_indicators(cdata.load_from_db("2330")).iloc[-1]
    _store_score("2330", last_price=float(last["close"]))
    body = client.get("/api/v4/stock/2330").json()
    assert body["rise_score_breakdown"]["total"] == 70.0
    assert body["signals"] == {
        "squeeze": bool(last["is_squeeze"]),
        "golden_cross": bool(last["kd_cross_flag"]),
        "volume_spike": bool(last["rel_vol"] > 1.5),
    }
    assert body["analyst_summary"] == technical_summary(
        last["close"], last, bool(last["is_squeeze"]), bool(last["rel_vol"] > 1.5))


def test_recomputed_detail_does_not_mix_in_old_stored_indicators(client):
    _store_prices("2330")
    last = compute_v4_indicators(cdata.load_from_db("2330")).iloc[-1]
    _store_indicators("2330", is_squeeze=int(not last["is_squeeze"]), rel_vol=9.0)
    signals = client.get("/api/v4/stock/2330").json()["signals"]
    assert signals["squeeze"] is bool(last["is_squeeze"])
    assert signals["volume_spike"] is bool(last["rel_vol"] > 1.5)


def test_a_ticker_with_suffix_finds_the_same_indicators(client):
    _store_score("2330")
    _store_indicators("2330")
    assert client.get("/api/v4/stock/2330.TW").json()["signals"] == client.get("/api/v4/stock/2330").json()["signals"]
    assert stock_route.indicator_repo.load_for_ticker("2330.TW")["rsi"] == 61.0


@pytest.mark.parametrize("age", ["fresh", "old", "none"])
def test_both_detail_endpoints_return_the_same_scores(client, age):
    """/api/stock never ran the score formula and returned 0 for every stock."""
    _store_prices("2330")
    if age != "none":
        _store_score("2330")
    if age == "old":
        _execute("UPDATE stock_scores SET updated_at = '2025-01-01 00:00:00'")
    v4 = client.get("/api/v4/stock/2330").json()["rise_score_breakdown"]
    legacy = client.get("/api/stock/2330").json()["score"]
    assert {k: legacy[f"{k}_score"] for k in v4} == v4
    assert v4["total"] == 70.0 if age == "fresh" else v4["total"] > 0


def test_legacy_analysis_does_not_use_an_average_that_does_not_exist(client):
    """130 bars have no 240-day average; filled with 0 it made this a "Multi-Year Alignment"."""
    days = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=130).strftime("%Y-%m-%d")
    conn = cdata.get_db_connection()
    conn.executemany(
        "INSERT INTO stock_history (ticker, date, open, high, low, close, volume) VALUES (?,?,?,?,?,?,?)",
        [("2330", d, 100 + i, 101 + i, 99 + i, 100 + i, 1000) for i, d in enumerate(days)],
    )
    conn.commit()
    conn.close()
    analysis = client.get("/api/stock/2330").json()["score"]["analysis"]
    assert analysis["trend"] == "Mid-term Bullish Trend."


# --- Smart scan and verify ---------------------------------------------------------------------------


def test_smart_scan_names_the_allowed_criteria(client):
    response = client.post("/api/smart_scan", json=["kd_gold", "zzz"], headers=XHR)
    assert response.status_code == 422
    for name in ("'zzz'", "high_ai", "vol_surge", "kd_gold", "macd_bull", "sma_cross"):
        assert name in response.json()["message"]


def test_smart_scan_covers_stocks_without_stored_indicators(client):
    """It computes the indicators from the prices, but skipped every stock without a stored row."""
    _store_prices("2330")
    _store_score("2330")
    assert [r["ticker"] for r in client.post("/api/smart_scan", json=[], headers=XHR).json()] == ["2330"]


def test_smart_scan_that_fails_for_every_stock_is_an_error(client, monkeypatch):
    import backend.services.legacy_service as legacy_service

    for seed, ticker in enumerate(("1101", "2330")):
        _store_prices(ticker, seed=seed)
        _store_score(ticker)
    real = legacy_service.compute_all_indicators
    calls = []

    def fail_first(df):
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("broken")
        return real(df)

    monkeypatch.setattr(legacy_service, "compute_all_indicators", fail_first)
    assert len(client.post("/api/smart_scan", json=[], headers=XHR).json()) == 1

    monkeypatch.setattr(legacy_service, "compute_all_indicators", lambda df: 1 / 0)
    assert client.post("/api/smart_scan", json=[], headers=XHR).status_code == 500


def test_verify_writes_only_with_the_xhr_header(client, monkeypatch):
    _store_score("2330")
    monkeypatch.setattr(
        stock_route.stock_repo, "fetch_price_history",
        lambda ticker, **_kwargs: pd.DataFrame({"close": [100.0, 120.0]}),
    )

    def stored_price():
        return stock_route.score_repo.get_latest_score("2330")["last_price"]

    assert client.get("/api/stock/2330/verify?refresh_db=true").status_code == 403
    assert stored_price() == 100.0
    assert client.get("/api/stock/2330/verify").status_code == 200
    assert stored_price() == 100.0
    assert client.get("/api/stock/2330/verify?refresh_db=true", headers=XHR).status_code == 200
    assert stored_price() == 120.0


# --- Models, transparency, health --------------------------------------------------------------------


def test_nan_in_the_model_history_does_not_break_the_replies(client, monkeypatch, tmp_path):
    from core.ai import predictor

    monkeypatch.setattr(predictor, "MODEL_PATH", str(tmp_path / "model.pkl"))
    monkeypatch.setattr(predictor, "_current_model_version", "v4.20260101_0000")
    (tmp_path / "models_history.json").write_text(
        '[{"version": "v4.20260101_0000", "embargo": {"days": 20},'
        ' "oos_metrics": {"precision_buy": 0.3, "lift_strong": NaN}}]'
    )
    transparency_route._reset_transparency_cache()
    try:
        assert client.get("/api/models").json()[0]["oos_metrics"]["lift_strong"] is None
        model = client.get("/api/transparency").json()["model"]
    finally:
        transparency_route._reset_transparency_cache()
    assert model["status"] == "degraded"
    assert model["reason"] == "no_baseline"


# --- Strategies --------------------------------------------------------------------------------------


@pytest.fixture
def strategy_id(client):
    params = {"target_gain": 0.15, "stop_loss": 0.05, "holding_days": 20, "commission_rate": 0.001425,
              "tax_rate": 0.003, "slippage_rate": 0.001, "days_ago": 30}
    return client.post("/api/strategies", json={"name": "S", "params": params}, headers=XHR).json()["id"]


def test_compare_passes_the_reason_on(client, strategy_id, monkeypatch):
    monkeypatch.setattr(
        strategies_route, "run_time_machine",
        lambda **_kwargs: {"error": "還沒有可用的 AI 模型。", "error_code": "no_model"},
    )
    slot = client.get(f"/api/strategies/compare?ids={strategy_id}").json()["results"][0]
    assert slot["error"] == "還沒有可用的 AI 模型。"
    assert slot["error_code"] == "no_model"
    assert slot["summary"] is None


def test_strategy_ids_that_no_row_can_have(client, strategy_id):
    huge = "9" * 23
    for ids in ("²", "٣", huge, str(2**63), "9" * 5000):
        assert client.get("/api/strategies/compare", params={"ids": ids}).status_code == 422
        limiter.reset()
    assert client.get(f"/api/strategies/compare?ids={2**63 - 1}").status_code == 404
    assert client.put(f"/api/strategies/{huge}", json={"notes": "x"}, headers=XHR).status_code == 422
    assert client.delete(f"/api/strategies/{huge}", headers=XHR).status_code == 422
    assert client.delete(f"/api/strategies/{2**63 - 1}", headers=XHR).status_code == 404


# --- One set of scores, one kind of database error ---------------------------------------------------


def test_the_list_and_its_parts_come_from_the_same_set_of_scores(client):
    """A recalculation with a new model has reached one stock of three. The list still shows the old set,
    so the trend, momentum and volatility the page merges into it must not be the new ones."""
    for ticker in ("1101", "2317", "2330"):
        _store_score(ticker, version="v4.20260101_0000")
    _store_score("2330", total=20.0, version="v4.20260202_0000", trend_score=5.0)
    _store_score("9999", version="v4.20260202_0000")

    row = next(r for r in client.get(CANDIDATES).json() if r["ticker"] == "2330")
    meta = client.get("/api/v4/meta?tickers=2330,9999").json()["data"]
    assert (row["rise_score"], row["trend"]) == (70.0, 40.0)
    assert (meta["2330"]["total_score"], meta["2330"]["trend_score"]) == (70.0, 40.0)
    assert meta["9999"]["total_score"] == 70.0  # only in the new set: better than nothing


@pytest.mark.parametrize("url", [
    CANDIDATES, "/api/v4/meta?tickers=2330", "/api/v4/stock/2330", "/api/v4/stock/2330/history",
    "/api/v4/stock/2330/sparkline", "/api/stock/2330", "/api/top_picks", "/api/market_status",
    "/api/search?q=23", "/api/strategies", "/api/backtest?days=30", "/api/transparency",
])
def test_an_unreadable_database_is_a_503_everywhere(client, monkeypatch, tmp_path, url):
    broken = tmp_path / "broken.db"
    broken.write_bytes(b"this is not a database" * 100)
    monkeypatch.setattr(core.config, "DB_PATH", str(broken))
    transparency_route._reset_transparency_cache()
    try:
        reply = client.get(url)
    finally:
        transparency_route._reset_transparency_cache()
    assert (reply.status_code, reply.json()["message"]) == (503, "Database unavailable")
