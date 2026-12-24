"""Key levels: where the last close stands, from stored daily bars alone.

Rules and output: docs/specs/key-levels.md. Pure function, no I/O.
"""
from typing import Any, Optional

import numpy as np
import pandas as pd

from core.indicators_v2 import compute_v4_indicators
from core.utils import safe_float

MA_WINDOWS = (20, 60, 240)
RANGE_WINDOWS = (20, 60, 240)
RETURN_DAYS = (5, 20, 60)
ATR_WINDOW = 14
VOLUME_WINDOW = 20

_PRICE_COLUMNS = ["high", "low", "close"]


def _round(value: Any, digits: int = 2) -> Optional[float]:
    """Rounded, or None when there is no finite number. `+ 0.0` turns -0.0 into 0.0."""
    number = safe_float(value, None)
    return None if number is None else float(np.round(number, digits)) + 0.0


def _percent(ratio: Any) -> Optional[float]:
    # Four decimals: 3.4482 shown with one decimal is 3.4, but by way of 3.45 it would become 3.5.
    return _round(ratio * 100, 4)


def _usable_bars(df: pd.DataFrame) -> pd.DataFrame:
    """One bar per day in date order; days without a usable high, low or close are not bars."""
    bars = df[["date", *_PRICE_COLUMNS, "volume"]].copy()
    bars["date"] = pd.to_datetime(bars["date"], errors="coerce").dt.normalize()
    for column in [*_PRICE_COLUMNS, "volume"]:
        bars[column] = pd.to_numeric(bars[column], errors="coerce").replace([np.inf, -np.inf], np.nan)
    usable = bars["date"].notna() & (bars[_PRICE_COLUMNS].round(2) > 0).all(axis=1)
    return (
        bars[usable]
        .sort_values("date", kind="stable")
        .drop_duplicates(subset="date", keep="last")
        .reset_index(drop=True)
    )


def _moving_average(value: Any, window: int, close: float) -> dict[str, Any]:
    average = _round(value)
    return {
        "window": window,
        "value": average,
        "distance_pct": None if average is None else _percent(close / average - 1),
    }


def _range(bars: pd.DataFrame, window: int, close: float) -> dict[str, Any]:
    if len(bars) < window:
        return {"window": window, "high": None, "high_date": None,
                "low": None, "low_date": None, "position_pct": None}

    recent = bars.tail(window)
    # The close was traded too. Counting it keeps the position inside 0-100% when a stored high or
    # low misses it, which adjusted prices can do.
    highs = recent[["high", "close"]].max(axis=1).round(2)
    lows = recent[["low", "close"]].min(axis=1).round(2)
    high, low = float(highs.max()), float(lows.min())

    def last_day_at(prices: pd.Series, price: float) -> str:
        return recent.loc[prices == price, "date"].iloc[-1].strftime("%Y-%m-%d")

    return {
        "window": window,
        "high": high,
        "high_date": last_day_at(highs, high),
        "low": low,
        "low_date": last_day_at(lows, low),
        "position_pct": None if high == low else _percent((close - low) / (high - low)),
    }


def _nearest_levels(
    moving_averages: list[dict[str, Any]], ranges: list[dict[str, Any]], close: float,
) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    # min() and max() keep the first of equal prices, so this order names a tie: a high or low before
    # an average, the longer window before the shorter (the high of the year is also the 20-day high).
    levels = [
        (kind, entry["window"], entry[kind])
        for entry in reversed(ranges) for kind in ("high", "low")
    ] + [("ma", entry["window"], entry["value"]) for entry in reversed(moving_averages)]
    levels = [level for level in levels if level[2] is not None]

    def as_dict(level: Optional[tuple[str, int, float]]) -> Optional[dict[str, Any]]:
        if level is None:
            return None
        kind, window, price = level
        return {"kind": kind, "window": window, "price": price, "distance_pct": _percent(price / close - 1)}

    above = min((lv for lv in levels if lv[2] > close), key=lambda lv: lv[2], default=None)
    below = max((lv for lv in levels if lv[2] < close), key=lambda lv: lv[2], default=None)
    return as_dict(above), as_dict(below)


def _daily_move(atr: Any, close: float) -> Optional[dict[str, Any]]:
    if _round(atr) is None:
        return None
    return {"window": ATR_WINDOW, "atr": _round(atr), "atr_pct": _percent(atr / close)}


def _volume(last: pd.Series) -> Optional[dict[str, Any]]:
    volume, average, ratio = (safe_float(last[name], None) for name in ("volume", "vol_ma20", "rel_vol"))
    # An average of zero shares gives no ratio; rel_vol would read 0 there.
    if volume is None or average is None or ratio is None or _round(average) <= 0:
        return None
    # The ratio stays unrounded: 1.504 is above the 1.5 of the volume-spike signal and must not read 1.5.
    return {"last": int(volume), f"avg_{VOLUME_WINDOW}": _round(average), "ratio": ratio}


def compute_key_levels(df: pd.DataFrame) -> Optional[dict[str, Any]]:
    """Averages, ranges, nearest levels, usual move, returns and volume of the last stored bar.

    Args:
        df: Daily bars with date, high, low, close and volume, in any order.

    Returns:
        The payload of the endpoint without the ticker, or None without a usable bar. Prices are
        rounded to two decimals first and compared after that, so that an order or a distance never
        contradicts the prices a reader sees. What the history cannot support is None.
    """
    if df is None or df.empty:
        return None
    bars = _usable_bars(df)
    if bars.empty:
        return None

    last = compute_v4_indicators(bars).iloc[-1]
    closes = bars["close"].round(2)
    close = float(closes.iloc[-1])

    moving_averages = [_moving_average(last[f"sma_{window}"], window, close) for window in MA_WINDOWS]
    ranges = [_range(bars, window, close) for window in RANGE_WINDOWS]
    nearest_above, nearest_below = _nearest_levels(moving_averages, ranges, close)

    return {
        "as_of": last["date"].strftime("%Y-%m-%d"),
        "close": close,
        "bars": len(bars),
        "moving_averages": moving_averages,
        "ranges": ranges,
        "nearest_above": nearest_above,
        "nearest_below": nearest_below,
        "daily_move": _daily_move(last["atr"], close),
        "returns": [
            {"days": days, "pct": _percent(close / closes.iloc[-1 - days] - 1) if len(bars) > days else None}
            for days in RETURN_DAYS
        ],
        "volume": _volume(last),
    }
