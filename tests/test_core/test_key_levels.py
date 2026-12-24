"""Key levels from daily bars. Spec: docs/specs/key-levels.md.

Expected values are worked out by hand from the made-up series, never copied from the output.
"""
import json

import numpy as np
import pandas as pd
import pytest

from core.indicators_v2 import compute_v4_indicators
from core.key_levels import compute_key_levels


def bars(closes, highs=None, lows=None, volumes=None, start="2025-01-01"):
    closes = [float(c) for c in closes]
    return pd.DataFrame({
        "date": pd.date_range(start, periods=len(closes)),
        "open": closes,
        "high": highs if highs is not None else closes,
        "low": lows if lows is not None else closes,
        "close": closes,
        "volume": volumes if volumes is not None else [1000] * len(closes),
    })


def rising(count):
    """Closes 101, 102, 103, ...; every day trades from 1 below to 2 above its close."""
    closes = [101 + i for i in range(count)]
    return bars(closes, highs=[c + 2 for c in closes], lows=[c - 1 for c in closes])


def by_window(entries, window):
    return next(entry for entry in entries if entry["window"] == window)


def test_full_history_matches_the_hand_calculation():
    result = compute_key_levels(rising(300))  # closes 101..400

    assert result["as_of"] == "2025-10-27"  # day 300 of 2025
    assert result["close"] == 400.0
    assert result["bars"] == 300
    # Means of 381..400, 341..400 and 161..400.
    assert result["moving_averages"] == [
        {"window": 20, "value": 390.5, "distance_pct": 2.4328},
        {"window": 60, "value": 370.5, "distance_pct": 7.9622},
        {"window": 240, "value": 280.5, "distance_pct": 42.6025},
    ]
    # Today's high of 402 tops every window; the lows are those of the closes 381, 341 and 161.
    # Positions: 20/22, 60/62 and 240/242.
    assert result["ranges"] == [
        {"window": 20, "high": 402.0, "high_date": "2025-10-27", "low": 380.0,
         "low_date": "2025-10-08", "position_pct": 90.9091},
        {"window": 60, "high": 402.0, "high_date": "2025-10-27", "low": 340.0,
         "low_date": "2025-08-29", "position_pct": 96.7742},
        {"window": 240, "high": 402.0, "high_date": "2025-10-27", "low": 160.0,
         "low_date": "2025-03-02", "position_pct": 99.1736},
    ]
    assert result["nearest_above"] == {"kind": "high", "window": 240, "price": 402.0, "distance_pct": 0.5}
    assert result["nearest_below"] == {"kind": "ma", "window": 20, "price": 390.5, "distance_pct": -2.375}
    # Every day spans 3; the gap from the previous close never exceeds that.
    assert result["daily_move"] == {"window": 14, "atr": 3.0, "atr_pct": 0.75}
    # 400/395, 400/380 and 400/340.
    assert result["returns"] == [
        {"days": 5, "pct": 1.2658}, {"days": 20, "pct": 5.2632}, {"days": 60, "pct": 17.6471},
    ]
    assert result["volume"] == {"last": 1000, "avg_20": 1000.0, "ratio": pytest.approx(1.0)}


@pytest.mark.parametrize("window", [20, 60, 240])
def test_averages_and_ranges_start_exactly_at_their_window(window):
    just_below = compute_key_levels(rising(window - 1))
    assert by_window(just_below["moving_averages"], window) == {
        "window": window, "value": None, "distance_pct": None}
    assert by_window(just_below["ranges"], window) == {
        "window": window, "high": None, "high_date": None, "low": None, "low_date": None, "position_pct": None}

    exactly = compute_key_levels(rising(window))  # closes 101..100+window
    assert by_window(exactly["moving_averages"], window)["value"] == 100 + (window + 1) / 2
    assert by_window(exactly["ranges"], window)["low"] == 100.0

    just_above = compute_key_levels(rising(window + 1))  # the first bar has left the window
    assert by_window(just_above["moving_averages"], window)["value"] == 101 + (window + 1) / 2
    assert by_window(just_above["ranges"], window)["low"] == 101.0

    for result in (just_below, exactly, just_above):
        assert [e["window"] for e in result["moving_averages"]] == [20, 60, 240]
        assert [e["window"] for e in result["ranges"]] == [20, 60, 240]


@pytest.mark.parametrize("days", [5, 20, 60])
def test_a_return_needs_one_bar_more_than_its_days(days):
    def pct(count):
        return next(e["pct"] for e in compute_key_levels(rising(count))["returns"] if e["days"] == days)

    assert pct(days) is None
    assert pct(days + 1) == pytest.approx(days / 101 * 100, abs=0.0001)  # from 101 to 101 + days


def test_daily_move_needs_14_bars_and_counts_the_gap_over_night():
    assert compute_key_levels(rising(13))["daily_move"] is None
    assert compute_key_levels(rising(14))["daily_move"]["atr"] == 3.0

    # 14 quiet days spanning 2, then a day that opens 9 above the last close and spans 2 itself:
    # its true range is 111 - 100 = 11, so the mean of the last 14 is (13 * 2 + 11) / 14.
    closes = [100] * 14 + [110]
    result = compute_key_levels(bars(closes, highs=[c + 1 for c in closes], lows=[c - 1 for c in closes]))
    assert result["daily_move"] == {"window": 14, "atr": 2.64, "atr_pct": 2.4026}


def test_volume_is_compared_with_the_20_day_average_including_the_last_day():
    assert compute_key_levels(bars([50] * 19, volumes=[1000] * 19))["volume"] is None
    # (19 * 1000 + 2000) / 20 = 1050
    assert compute_key_levels(bars([50] * 20, volumes=[1000] * 19 + [2000]))["volume"] == {
        "last": 2000, "avg_20": 1050.0, "ratio": pytest.approx(2000 / 1050)}


@pytest.mark.parametrize("last_volume", [1628, 1622, 1624, 5000])
def test_volume_ratio_is_the_one_of_the_volume_spike_signal(last_volume):
    df = bars([50] * 40, volumes=[1000] * 39 + [last_volume])
    rel_vol = compute_v4_indicators(df).iloc[-1]["rel_vol"]
    ratio = compute_key_levels(df)["volume"]["ratio"]
    assert ratio == rel_vol
    assert (ratio > 1.5) == (rel_vol > 1.5)


def test_volume_without_an_average_is_nothing_to_show():
    assert compute_key_levels(bars([50] * 30, volumes=[0] * 30))["volume"] is None
    assert compute_key_levels(bars([50] * 30, volumes=[1000] * 29 + [None]))["volume"] is None
    assert compute_key_levels(bars([50] * 30, volumes=[1000] * 25 + [None] + [1000] * 4))["volume"] is None


def test_a_day_without_trades_is_a_real_zero():
    volume = compute_key_levels(bars([50] * 30, volumes=[1000] * 29 + [0]))["volume"]
    assert volume == {"last": 0, "avg_20": 950.0, "ratio": 0.0}


def test_flat_series_has_no_levels_and_no_position():
    result = compute_key_levels(bars([88.8] * 250))
    assert result["nearest_above"] is None
    assert result["nearest_below"] is None
    assert [e["position_pct"] for e in result["ranges"]] == [None, None, None]
    assert [e["distance_pct"] for e in result["moving_averages"]] == [0.0, 0.0, 0.0]
    assert result["daily_move"] == {"window": 14, "atr": 0.0, "atr_pct": 0.0}
    assert [e["pct"] for e in result["returns"]] == [0.0, 0.0, 0.0]


def test_close_at_the_high_of_the_year_has_nothing_above():
    result = compute_key_levels(bars(range(1, 251)))
    assert result["nearest_above"] is None
    assert by_window(result["ranges"], 240)["position_pct"] == 100.0
    assert result["nearest_below"]["price"] == 240.5  # 20-day mean of 231..250


def test_close_at_the_low_of_the_year_has_nothing_below():
    result = compute_key_levels(bars(range(300, 50, -1)))  # ends at 51
    assert result["nearest_below"] is None
    assert by_window(result["ranges"], 240)["position_pct"] == 0.0
    assert result["nearest_above"] == {"kind": "ma", "window": 20, "price": 60.5, "distance_pct": 18.6275}


def test_a_level_equal_to_the_close_is_neither_above_nor_below():
    # 20 closes with mean 100 and a last close of 100: the average sits on the price.
    closes = [90, 110] * 9 + [100, 100]
    result = compute_key_levels(bars(closes))
    assert by_window(result["moving_averages"], 20)["value"] == 100.0
    assert result["nearest_above"]["price"] == 110.0
    assert result["nearest_below"]["price"] == 90.0


def test_equality_is_judged_on_the_prices_that_are_shown():
    # The mean is 100.003, which a reader sees as 100: it must not be a level 0.00% above the close.
    closes = [90, 110] * 9 + [100.06, 100]
    result = compute_key_levels(bars(closes))
    assert by_window(result["moving_averages"], 20) == {"window": 20, "value": 100.0, "distance_pct": 0.0}
    assert result["nearest_above"]["kind"] == "high"


def test_equal_levels_name_the_longest_window():
    # The high of 120 lies 5 bars back, so it is the 20-, 60- and 240-day high at once.
    closes = [100.0] * 244 + [120.0] + [100.0, 101.0, 100.0, 101.0, 100.5]
    result = compute_key_levels(bars(closes))
    assert {e["high"] for e in result["ranges"]} == {120.0}
    assert result["nearest_above"]["kind"] == "ma"  # 20-day mean: (15 * 100 + 120 + 402.5) / 20

    closes = [100.0] * 244 + [120.0] * 5 + [119.0]
    result = compute_key_levels(bars(closes))
    assert result["nearest_above"] == {"kind": "high", "window": 240, "price": 120.0, "distance_pct": 0.8403}


def test_equal_highs_are_dated_by_the_latest():
    closes = [100.0] * 20
    closes[3] = closes[11] = 130.0
    entry = by_window(compute_key_levels(bars(closes))["ranges"], 20)
    assert (entry["high"], entry["high_date"]) == (130.0, "2025-01-12")
    assert (entry["low"], entry["low_date"]) == (100.0, "2025-01-20")


def test_days_without_a_usable_price_are_not_bars():
    complete = compute_key_levels(rising(240))
    for column in ("high", "low", "close"):
        for broken in (None, 0, -5, float("inf")):
            df = rising(240).astype({column: object})
            df.loc[100, column] = broken
            result = compute_key_levels(df)
            assert result["bars"] == 239, (column, broken)
            assert by_window(result["moving_averages"], 240)["value"] is None
            assert by_window(result["ranges"], 60) == by_window(complete["ranges"], 60)


def test_the_date_is_that_of_the_last_usable_bar():
    df = rising(30)
    df.loc[29, "close"] = None
    result = compute_key_levels(df)
    assert (result["as_of"], result["close"], result["bars"]) == ("2025-01-29", 129.0, 29)


def test_input_order_and_repeated_days_do_not_matter():
    df = rising(250)
    expected = compute_key_levels(df)
    assert compute_key_levels(df.sample(frac=1, random_state=7)) == expected

    # An older version of a day is replaced by the later row; a later row without a price is not.
    stale = df.iloc[[249]].assign(high=999.0, close=998.0)
    empty = df.iloc[[249]].assign(close=None)
    assert compute_key_levels(pd.concat([stale, df, empty])) == expected


def test_input_is_not_changed():
    df = rising(30)
    before = df.copy()
    compute_key_levels(df)
    pd.testing.assert_frame_equal(df, before)


@pytest.mark.parametrize("df", [
    None,
    pd.DataFrame(),
    bars([]),
    bars([10, 11]).assign(close=None),
    bars([10, 11]).assign(high=0),
])
def test_nothing_usable_is_none(df):
    assert compute_key_levels(df) is None


def test_a_single_bar_answers_only_what_one_bar_can():
    result = compute_key_levels(bars([42.5]))
    assert (result["close"], result["bars"], result["as_of"]) == (42.5, 1, "2025-01-01")
    assert result["nearest_above"] is result["nearest_below"] is result["daily_move"] is result["volume"] is None
    assert all(e["value"] is None for e in result["moving_averages"])
    assert all(e["pct"] is None for e in result["returns"])


def test_a_close_outside_its_stored_high_and_low_keeps_the_position_inside_the_range():
    # Adjusted prices can put the stored high a little below the close.
    df = bars([100.0] * 10 + [110.0] * 10)
    df.loc[19, "high"] = 109.5
    df.loc[10:18, "high"] = 109.0
    entry = by_window(compute_key_levels(df)["ranges"], 20)
    assert (entry["high"], entry["position_pct"]) == (110.0, 100.0)


def test_dirty_input_never_reaches_the_json_and_the_rules_hold():
    rng = np.random.default_rng(20261224)
    junk = [np.nan, np.inf, -np.inf, 0.0, -1.0, 0.004, None]
    for _ in range(60):
        count = int(rng.integers(1, 320))
        closes = np.round(50 * np.exp(np.cumsum(rng.normal(0, 0.02, count))), 2)
        df = bars(closes, highs=closes * 1.01, lows=closes * 0.99,
                  volumes=rng.integers(0, 3000, count)).astype(object)
        for column in ("high", "low", "close", "volume"):
            for row in rng.integers(0, count, size=int(rng.integers(0, 6))):
                df.loc[int(row), column] = junk[int(rng.integers(0, len(junk)))]
        result = compute_key_levels(df)
        if result is None:
            continue
        json.dumps(result, allow_nan=False)
        close = result["close"]
        levels = [e["value"] for e in result["moving_averages"]]
        levels += [e[k] for e in result["ranges"] for k in ("high", "low")]
        above = [p for p in levels if p is not None and p > close]
        below = [p for p in levels if p is not None and p < close]
        assert (result["nearest_above"] or {}).get("price") == (min(above) if above else None)
        assert (result["nearest_below"] or {}).get("price") == (max(below) if below else None)
        for entry in result["ranges"]:
            assert entry["position_pct"] is None or 0 <= entry["position_pct"] <= 100
