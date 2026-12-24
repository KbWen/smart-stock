import importlib
import sys

import pandas as pd
import pytest

# test_backtest injects a fake core.data module; ensure we load the real one here.
if 'core.data' in sys.modules and not hasattr(sys.modules['core.data'], 'get_db_connection'):
    del sys.modules['core.data']

recalculate = importlib.import_module('backend.recalculate')


class DummyConn:
    def close(self):
        return None


def test_load_target_tickers_full(monkeypatch):
    calls = []

    def fake_read_sql(query, conn, params=None):
        calls.append((query, params))
        return pd.DataFrame({'ticker': ['2330', '2317']})

    monkeypatch.setattr(recalculate, 'get_db_connection', lambda: DummyConn())
    monkeypatch.setattr(pd, 'read_sql', fake_read_sql)

    out = recalculate._load_target_tickers(incremental=False, stale_hours=6, model_version='v4.1')
    assert out == ['2330', '2317']
    assert len(calls) == 1


def test_load_target_tickers_incremental(monkeypatch):
    def fake_read_sql(query, conn, params=None):
        if 'SELECT DISTINCT ticker FROM stock_history' in query:
            return pd.DataFrame({'ticker': ['2330', '2317', '1301']})
        return pd.DataFrame({'ticker': ['2317']})

    monkeypatch.setattr(recalculate, 'get_db_connection', lambda: DummyConn())
    monkeypatch.setattr(pd, 'read_sql', fake_read_sql)

    out = recalculate._load_target_tickers(incremental=True, stale_hours=6, model_version='v4.1')
    assert out == ['2317']


def test_load_target_tickers_incremental_considers_new_trading_date(monkeypatch):
    seen = {"query": ""}

    def fake_read_sql(query, conn, params=None):
        seen["query"] = query
        return pd.DataFrame({'ticker': ['2330']})

    monkeypatch.setattr(recalculate, 'get_db_connection', lambda: DummyConn())
    monkeypatch.setattr(pd, 'read_sql', fake_read_sql)

    out = recalculate._load_target_tickers(incremental=True, stale_hours=6, model_version='v4.1')
    assert out == ['2330']
    assert 'MAX(h.date) > DATE(s.updated_at)' in seen["query"]


def test_recalculate_uses_bounded_lookback_window(monkeypatch):
    import pandas as pd

    captured = {"days": None}

    monkeypatch.setattr(recalculate, "_load_target_tickers", lambda **_kwargs: ["2330"])
    monkeypatch.setattr(recalculate, "get_model_version", lambda: "v4.1")

    def fake_load_from_db(ticker, days=730):
        captured["days"] = days
        return pd.DataFrame(
            {
                "date": pd.date_range("2024-01-01", periods=80, freq="D"),
                "close": [100.0 + i for i in range(80)],
            }
        )

    monkeypatch.setattr(recalculate, "load_from_db", fake_load_from_db)
    import core.indicators_v2 as indicators_v2
    import core.rise_score_v2 as rise_score_v2
    monkeypatch.setattr(indicators_v2, "compute_v4_indicators", lambda df: df)
    monkeypatch.setattr(rise_score_v2, "calculate_rise_score_v2", lambda df: df.assign(total_score_v2=1, trend_score_v2=1, momentum_score_v2=1, volatility_score_v2=1))
    monkeypatch.setattr(recalculate, "generate_analysis_report", lambda *_args, **_kwargs: "ok")
    monkeypatch.setattr(recalculate, "predict_prob", lambda _df: {"prob": 0.5})
    monkeypatch.setattr(recalculate, "save_score_to_db", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(recalculate, "save_indicators_to_db", lambda *_args, **_kwargs: None)

    recalculate.recalculate_all(incremental=True, stale_hours=6)

    assert captured["days"] == recalculate.RECALC_LOOKBACK_DAYS


def test_recalculate_hands_the_model_an_unfilled_frame(monkeypatch):
    """docs/specs/unknown-is-not-zero-ml-features.md: the display fill must not reach the model.

    `recalculate` zero-fills the frame so NaN never reaches the API payload. That fill also
    erases what predict_prob() needs in order to refuse: a feature that could not be computed
    arrives as a real number. This is the path that writes ai_prob for the whole universe, so
    a substitution here is stored, not merely displayed.

    Falsifiable: pass `df` instead of `df_for_model` and the captured frame has no NaN left.
    """
    import numpy as np
    import pandas as pd

    captured = {}

    monkeypatch.setattr(recalculate, "_load_target_tickers", lambda **_kwargs: ["2330"])
    monkeypatch.setattr(recalculate, "get_model_version", lambda: "v4.1")
    monkeypatch.setattr(
        recalculate, "load_from_db",
        lambda _ticker, days=730: pd.DataFrame({
            "date": pd.date_range("2024-01-01", periods=80, freq="D"),
            "close": [100.0 + i for i in range(80)],
        }),
    )

    import core.indicators_v2 as indicators_v2
    import core.rise_score_v2 as rise_score_v2
    # One uncomputable indicator, exactly as a short history produces.
    monkeypatch.setattr(indicators_v2, "compute_v4_indicators", lambda df: df.assign(dist_sma240=np.nan))
    monkeypatch.setattr(
        rise_score_v2, "calculate_rise_score_v2",
        lambda df: df.assign(total_score_v2=1, trend_score_v2=1, momentum_score_v2=1, volatility_score_v2=1),
    )
    monkeypatch.setattr(recalculate, "generate_analysis_report", lambda *_a, **_k: "ok")
    monkeypatch.setattr(recalculate, "save_score_to_db", lambda *_a, **_k: None)
    monkeypatch.setattr(recalculate, "save_indicators_to_db", lambda *_a, **_k: None)

    def capture(df):
        captured["frame"] = df.copy()
        return None

    monkeypatch.setattr(recalculate, "predict_prob", capture)

    recalculate.recalculate_all(incremental=False)

    frame = captured["frame"]
    assert frame["dist_sma240"].isna().all(), (
        "the model was handed a display-filled frame; an uncomputable feature arrived as 0"
    )


def test_recalc_window_clears_the_feature_requirement():
    """docs/specs/unknown-is-not-zero-ml-features.md: the window must not starve the model.

    `load_from_db` anchors its window on `datetime.now()` in CALENDAR days, so the number of
    trading rows it yields shrinks as the database ages. When RECALC_LOOKBACK_DAYS was 420 the
    shipped 92-ticker DB produced ~225 rows per ticker -- below MIN_FEATURE_ROWS (250) -- and
    predict_prob correctly refused 91 of 92 tickers, wiping the AI number from the whole product.

    A calendar day is at most 5/7 of a trading day, and TW holidays take more, so 0.66 is a
    conservative upper bound on the conversion. The window must clear the requirement with real
    margin, not by two rows.
    """
    from core.ai.common import MIN_FEATURE_ROWS

    trading_rows = recalculate.RECALC_LOOKBACK_DAYS * 0.66
    assert trading_rows >= MIN_FEATURE_ROWS * 1.5, (
        f"RECALC_LOOKBACK_DAYS={recalculate.RECALC_LOOKBACK_DAYS} yields about "
        f"{trading_rows:.0f} trading rows against a {MIN_FEATURE_ROWS}-row feature requirement; "
        f"the recalculation would refuse most of the universe"
    )


# --- Scores and indicators of one day (docs/specs/data-freshness-and-failures.md, rule 9) ---

@pytest.fixture
def recalc_db(monkeypatch, tmp_path):
    """The database module that ``recalculate`` itself uses, on an empty database."""
    import core.config

    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "recalc.db"))
    monkeypatch.setattr(recalculate, "get_model_version", lambda: "v4.1")
    monkeypatch.setattr(recalculate, "predict_prob", lambda _df: None)
    return sys.modules[recalculate.load_from_db.__module__]


def _bars(n):
    days = pd.bdate_range(end=pd.Timestamp.now().normalize(), periods=n)
    close = [100.0 + i * 0.5 + (i % 3) for i in range(n)]
    return pd.DataFrame({
        "date": days.strftime("%Y-%m-%d"), "open": close, "high": [c + 1 for c in close],
        "low": [c - 1 for c in close], "close": close, "volume": 1000,
    })


def _final_counts(caplog):
    return {m.split(":")[0].strip(): int(m.split(":")[1]) for m in caplog.messages if m.startswith("  ")}


def test_recalculate_saves_the_indicators_of_the_same_day(recalc_db, caplog):
    recalc_db.save_to_db("2330", _bars(80))
    recalc_db.save_indicators_to_db("2330", pd.DataFrame({"rsi": [1.0]}), model_version="v4.0")
    recalculate.recalculate_all(incremental=False)

    from core.indicators_v2 import compute_v4_indicators
    row = recalc_db.load_indicators_from_db("2330")
    assert row["model_version"] == "v4.1"
    assert row["rsi"] == pytest.approx(compute_v4_indicators(_bars(80)).iloc[-1]["rsi"])


def test_recalculate_does_not_save_the_display_fill_as_an_indicator(recalc_db, monkeypatch):
    import numpy as np
    import core.indicators_v2 as indicators_v2

    real = indicators_v2.compute_v4_indicators
    monkeypatch.setattr(indicators_v2, "compute_v4_indicators", lambda df: real(df).assign(rel_vol=np.nan))
    recalc_db.save_to_db("2330", _bars(80))
    recalculate.recalculate_all(incremental=False)
    row = recalc_db.load_indicators_from_db("2330")
    assert row["rel_vol"] is None
    assert row["rsi"] is not None


def test_recalculate_counts_every_stock_once_and_goes_on_after_an_error(recalc_db, monkeypatch, caplog):
    for ticker, n in (("1101", 80), ("2317", 20), ("2330", 80), ("2454", 20)):
        recalc_db.save_to_db(ticker, _bars(n))
    real = recalculate.load_from_db

    def one_unreadable(ticker, **kwargs):
        if ticker == "1101":
            raise recalc_db.DatabaseUnavailable("disk I/O error")
        return real(ticker, **kwargs)

    monkeypatch.setattr(recalculate, "load_from_db", one_unreadable)
    with caplog.at_level("INFO", logger=recalculate.logger.name):
        recalculate.recalculate_all(incremental=False)
    assert _final_counts(caplog) == {"Processed": 4, "Updated": 1, "Skipped": 2, "Errors": 1}
    assert recalc_db.get_latest_score_for_ticker("2330") is not None


@pytest.mark.parametrize("broken, ok", [([], True), (["2317"], True), (["2317", "2330"], False)])
def test_recalculation_reports_failure_only_when_nothing_was_calculated(monkeypatch, broken, ok):
    """The daily script prints "Best picks are ready" unless this ends with an error."""
    def load(ticker, days):
        if ticker in broken:
            raise ValueError("unreadable")
        return pd.DataFrame({"date": pd.date_range("2026-01-01", periods=90), "open": 10.0, "high": 11.0,
                             "low": 9.0, "close": [10 + i % 7 for i in range(90)], "volume": 1000})

    monkeypatch.setattr(recalculate, "_load_target_tickers", lambda **k: ["2317", "2330"])
    monkeypatch.setattr(recalculate, "load_from_db", load)
    monkeypatch.setattr(recalculate, "predict_prob", lambda *a, **k: None)
    monkeypatch.setattr(recalculate, "save_score_to_db", lambda *a, **k: None)
    monkeypatch.setattr(recalculate, "save_indicators_to_db", lambda *a, **k: None)
    assert recalculate.recalculate_all() is ok


@pytest.mark.parametrize("argv, updated", [([], 0), (["--all"], 1)])
def test_all_replaces_scores_that_are_still_fresh(recalc_db, caplog, argv, updated):
    """After an update of the formulas every stored score is out of date, however new it is."""
    recalc_db.save_to_db("2330", _bars(80))
    assert recalculate.main([]) == 0
    with caplog.at_level("INFO", logger=recalculate.logger.name):
        caplog.clear()
        assert recalculate.main(argv) == 0
    assert _final_counts(caplog)["Updated"] == updated


def test_batch_jobs_log_where_the_alerts_are_sent():
    from core.logger import alert_handler

    train_ai = importlib.import_module("backend.train_ai")
    for job in (recalculate, train_ai):
        assert alert_handler in job.logger.handlers
