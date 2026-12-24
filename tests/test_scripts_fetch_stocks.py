"""fetch_stocks.py compares two days that have prices, not two days of the calendar."""
import pandas as pd
import pytest

import fetch_stocks

INFO = {
    "2330.TW": {"名稱": "台積電", "成交量": 500000},
    "6488.TWO": {"名稱": "環球晶", "成交量": 500000},
}


def _prices(days):
    index = pd.to_datetime(days)
    columns = pd.MultiIndex.from_product([["Close"], list(INFO)])
    return pd.DataFrame([[100.0 + i, 200.0 - i] for i in range(len(index))], index=index, columns=columns)


@pytest.mark.parametrize("date_new, old_day, new_day", [
    ("2026-12-21", "2026-12-11", "2026-12-21"),  # Monday; nine days before is a Saturday
    ("2026-12-22", "2026-12-11", "2026-12-22"),  # Tuesday; nine days before is a Sunday
    ("2026-12-23", "2026-12-14", "2026-12-22"),  # no prices for the day itself yet
])
def test_uses_the_last_trading_day_on_or_before_each_date(monkeypatch, capsys, date_new, old_day, new_day):
    days = pd.bdate_range("2026-12-01", "2026-12-22")
    monkeypatch.setattr(fetch_stocks.yf, "download", lambda *a, **k: _prices(days))

    result = fetch_stocks.compare_prices(INFO, date_new=date_new)

    assert list(result["代號"]) == ["2330"]  # the other one fell
    assert {f"{old_day} 收盤", f"{new_day} 收盤"} <= set(result.columns)
    assert f"{old_day} → {new_day}" in capsys.readouterr().out


def test_says_so_when_there_are_no_prices_to_compare(monkeypatch, capsys):
    monkeypatch.setattr(fetch_stocks.yf, "download", lambda *a, **k: pd.DataFrame())
    assert fetch_stocks.compare_prices(INFO, date_new="2026-12-22").empty
    assert "無法比對" in capsys.readouterr().out
