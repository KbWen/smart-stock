"""docs/specs/unknown-is-not-zero-indicators.md: a price that stands still gives no signal and no score."""
import numpy as np
import pandas as pd
import pytest

from core.ai.common import FEATURE_COLS
from core.ai.trainer import prepare_features
from core.analysis import calculate_bollinger, calculate_kd, calculate_rsi
from core.indicators_v2 import compute_v4_indicators
from core.rise_score_v2 import calculate_rise_score_v2


def moving(n=300, seed=7):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.015, n)))
    return pd.DataFrame({
        "date": pd.bdate_range("2024-01-01", periods=n),
        "open": close * 0.998, "high": close * 1.01, "low": close * 0.99, "close": close,
        "volume": rng.integers(500_000, 2_000_000, n).astype(float),
    })


def stand_still(df, days, volume=0.0):
    last = df["close"].iloc[-1]
    still = pd.DataFrame({
        "date": pd.bdate_range(df["date"].iloc[-1], periods=days + 1)[1:],
        "open": last, "high": last, "low": last, "close": last, "volume": volume,
    })
    return pd.concat([df, still], ignore_index=True)


def trade(df, factor):
    """One more day with a single trade at `factor` times the last close."""
    price = df["close"].iloc[-1] * factor
    day = pd.DataFrame({
        "date": [df["date"].iloc[-1] + pd.offsets.BDay()],
        "open": price, "high": price, "low": price, "close": price, "volume": 1000.0,
    })
    return pd.concat([df, day], ignore_index=True)


def scored(df):
    return calculate_rise_score_v2(compute_v4_indicators(df))


# --- Rule 2: K and D -------------------------------------------------------------------------------

def test_kd_is_missing_from_the_ninth_equal_day_on():
    df = calculate_kd(stand_still(moving(60), 12))
    assert df["k"].iloc[60 + 7 - 1:60 + 8].notna().all()   # 8 still days: the window has a range
    assert df[["k", "d"]].iloc[60 + 8:].isna().all().all()


def test_kd_goes_on_from_its_last_real_value():
    before = stand_still(moving(60), 8)
    k_before = calculate_kd(before.copy())["k"].iloc[-1]
    d_before = calculate_kd(before.copy())["d"].iloc[-1]
    after = calculate_kd(trade(stand_still(moving(60), 20), 1.02)).iloc[-1]
    # The day closes at the high of its 9-day window, so its RSV is 100.
    k_expected = k_before * 2 / 3 + 100 / 3
    assert after["k"] == pytest.approx(k_expected, abs=1e-4)
    assert after["d"] == pytest.approx(d_before * 2 / 3 + k_expected / 3, abs=1e-4)


# --- Rule 3: RSI -----------------------------------------------------------------------------------

def test_rsi_is_missing_after_fourteen_unchanged_closes():
    rsi = calculate_rsi(stand_still(moving(60), 15))
    assert rsi.iloc[60 + 12] == pytest.approx(rsi.iloc[59])   # 13 unchanged closes
    assert rsi.iloc[60 + 13:].isna().all()


def test_rsi_of_one_sided_moves_stays_an_extreme():
    up = pd.DataFrame({"close": np.arange(100.0, 130.0)})
    down = pd.DataFrame({"close": np.arange(130.0, 100.0, -1)})
    assert calculate_rsi(up).iloc[-1] == 100
    assert calculate_rsi(down).iloc[-1] == 0


# --- Rule 4: position in a range without width -------------------------------------------------------

@pytest.mark.parametrize("price", [100.0, 33.35, 0.07])
def test_position_in_bands_without_width_is_missing(price):
    df = moving(40)
    df[["open", "high", "low", "close"]] = df[["open", "high", "low", "close"]] * 1.7
    df = pd.concat([df, pd.DataFrame({c: [price] * 20 for c in ["open", "high", "low", "close"]})],
                   ignore_index=True)
    percent = calculate_bollinger(df)["bb_percent"]
    assert np.isfinite(percent.iloc[58])  # 19 equal closes: still a number
    assert np.isnan(percent.iloc[59])


def test_position_in_a_year_without_range_is_missing():
    flat = moving(300)
    flat[["open", "high", "low", "close"]] = 50.0
    assert np.isnan(compute_v4_indicators(flat)["pos_52w"].iloc[-1])
    first_day_had_a_range = stand_still(moving(1), 99)
    assert np.isfinite(compute_v4_indicators(first_day_had_a_range)["pos_52w"].iloc[-1])


# --- Rule 5: squeeze ---------------------------------------------------------------------------------

@pytest.mark.parametrize("days", [11, 15, 20, 40, 60])
def test_a_stock_that_stands_still_is_not_a_squeeze(days):
    last = compute_v4_indicators(stand_still(moving(), days)).iloc[-1]
    assert last["is_squeeze"] == 0
    assert last["squeeze_unknown"] == 1


def test_half_of_the_days_without_movement_is_still_judged():
    last = compute_v4_indicators(stand_still(moving(), 10)).iloc[-1]
    assert last["squeeze_unknown"] == 0


def test_a_real_squeeze_still_fires():
    df = moving(200)
    calm = 100 + np.sin(np.arange(40)) * np.linspace(0.5, 0.02, 40)   # it trades, less and less
    tail = pd.DataFrame({
        "date": pd.bdate_range(df["date"].iloc[-1], periods=41)[1:],
        "open": calm, "high": calm + 0.05, "low": calm - 0.05, "close": calm, "volume": 1e6,
    })
    last = compute_v4_indicators(pd.concat([df, tail], ignore_index=True)).iloc[-1]
    assert last["is_squeeze"] == 1
    assert last["squeeze_unknown"] == 0


# --- Rule 6: scores ----------------------------------------------------------------------------------

@pytest.mark.parametrize("days", [9, 11, 15, 20, 60])
def test_a_stock_that_stands_still_has_no_total_score(days):
    last = scored(stand_still(moving(), days)).iloc[-1]
    assert np.isnan(last["momentum_score_v2"])
    assert np.isnan(last["total_score_v2"])
    assert np.isfinite(last["trend_score_v2"])


def test_the_first_trade_after_a_standstill_is_not_a_top_score():
    last = scored(trade(stand_still(moving(), 20), 1.02)).iloc[-1]
    assert last["is_squeeze"] == 0
    assert np.isnan(last["volatility_score_v2"])
    assert np.isnan(last["total_score_v2"])


# --- Rule 7: nothing else changes --------------------------------------------------------------------

def test_ordinary_days_are_complete():
    df = scored(moving())
    columns = ["k", "d", "rsi", "bb_percent", "momentum_score_v2", "volatility_score_v2", "total_score_v2"]
    assert df[columns].iloc[19:].notna().all().all()
    assert (df["squeeze_unknown"] == 0).all()


def test_ordinary_values_are_the_known_ones():
    """K and D by hand: RSV over 9 days, then K = 2/3 K' + 1/3 RSV, starting at the first RSV."""
    df = moving(40)
    result = calculate_kd(df.copy())
    k = d = None
    for i in range(8, len(df)):
        window = df.iloc[i - 8:i + 1]
        rsv = (df["close"][i] - window["low"].min()) / (window["high"].max() - window["low"].min()) * 100
        k = rsv if k is None else k * 2 / 3 + rsv / 3
        d = k if d is None else d * 2 / 3 + k / 3
        assert result["k"][i] == pytest.approx(k, abs=1e-6)
        assert result["d"][i] == pytest.approx(d, abs=1e-6)


# --- Rule 9: the model -------------------------------------------------------------------------------

def test_training_drops_the_days_without_movement():
    df = trade(stand_still(moving(400), 20), 1.02)
    rest = moving(120, seed=11)
    rest["date"] = pd.bdate_range(df["date"].iloc[-1], periods=121)[1:]
    df = pd.concat([df, rest], ignore_index=True)

    X, _ = prepare_features(df, is_training=True)

    assert np.isfinite(X[FEATURE_COLS].to_numpy(float)).all()
    still_days = set(range(400 + 8, 420))   # from the ninth equal day on K and D do not exist
    assert not still_days & set(X.index), "a day without KD was filled with an earlier day's value"
    assert 400 + 7 in X.index               # the day before is a real observation
