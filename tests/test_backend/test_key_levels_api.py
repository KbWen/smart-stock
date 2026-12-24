"""GET /api/v4/stock/{ticker}/key-levels. Spec: docs/specs/key-levels.md."""
import json
import sys

import pandas as pd
import pytest
from fastapi.testclient import TestClient

# test_backtest.py injects a fake core.data into sys.modules at import time.
# Drop it so that importing the app binds the real one.
if "core.data" in sys.modules and not hasattr(sys.modules["core.data"], "get_db_connection"):
    del sys.modules["core.data"]

import backend.routes.stock as stock_route  # noqa: E402
from backend.main import app  # noqa: E402
from backend.services.key_levels_service import KeyLevelsService  # noqa: E402

client = TestClient(app)

URL = "/api/v4/stock/{}/key-levels"


def rising(count):
    closes = [101.0 + i for i in range(count)]
    return pd.DataFrame({
        "date": pd.date_range("2025-01-01", periods=count),
        "open": closes,
        "high": [c + 2 for c in closes],
        "low": [c - 1 for c in closes],
        "close": closes,
        "volume": [1000] * count,
    })


@pytest.fixture
def stored(monkeypatch):
    """Stored prices per ticker, the list of tickers that were read, and a tripwire on every fetch."""
    prices, reads = {}, []

    def load(ticker):
        reads.append(ticker)
        return prices.get(ticker, pd.DataFrame())

    def no_network(*args, **kwargs):
        raise AssertionError("key levels must not fetch prices")

    monkeypatch.setattr(stock_route.stock_repo, "load_price_history", load)
    monkeypatch.setattr(stock_route.stock_repo, "fetch_price_history", no_network)
    monkeypatch.setattr("core.data.yf.Ticker", no_network)
    stock_route.clear_api_caches()
    yield prices, reads
    stock_route.clear_api_caches()


def test_returns_the_documented_shape(stored):
    prices, _ = stored
    prices["2330"] = rising(300)

    response = client.get(URL.format("2330"))

    assert response.status_code == 200
    body = response.json()
    assert list(body) == ["ticker", "as_of", "close", "bars", "moving_averages", "ranges", "nearest_above",
                          "nearest_below", "daily_move", "returns", "volume"]
    assert (body["ticker"], body["as_of"], body["close"], body["bars"]) == ("2330", "2025-10-27", 400.0, 300)
    assert body["moving_averages"][0] == {"window": 20, "value": 390.5, "distance_pct": 2.4328}
    assert body["nearest_above"] == {"kind": "high", "window": 240, "price": 402.0, "distance_pct": 0.5}


def test_short_history_keeps_every_entry_with_null_values(stored):
    prices, _ = stored
    prices["6999"] = rising(12)

    response = client.get(URL.format("6999"))

    assert response.status_code == 200
    body = response.json()
    assert body["bars"] == 12
    assert [e["value"] for e in body["moving_averages"]] == [None, None, None]
    assert [e["high"] for e in body["ranges"]] == [None, None, None]
    assert [e["days"] for e in body["returns"]] == [5, 20, 60]
    assert body["nearest_above"] is body["nearest_below"] is body["daily_move"] is body["volume"] is None


def test_prices_the_json_cannot_hold_do_not_break_the_answer(stored):
    prices, _ = stored
    df = rising(30).astype({"high": object, "volume": object})
    df.loc[5, "high"] = float("inf")
    df.loc[29, "volume"] = float("nan")
    prices["2330"] = df

    response = client.get(URL.format("2330"))

    assert response.status_code == 200
    json.loads(response.text, parse_constant=lambda token: pytest.fail(f"{token} in the JSON"))
    assert response.json()["volume"] is None


def test_without_stored_prices_it_is_404_and_does_not_fetch(stored):
    prices, _ = stored
    assert client.get(URL.format("9999")).status_code == 404

    prices["9998"] = rising(3).assign(close=None)
    assert client.get(URL.format("9998")).status_code == 404


def test_invalid_ticker_is_422(stored):
    _, reads = stored
    response = client.get(URL.format("2330;DROP"))
    assert response.status_code == 422
    assert client.get(URL.format("A" * 16)).status_code == 422
    assert reads == []


def test_second_request_comes_from_the_cache_until_it_is_cleared(stored):
    prices, reads = stored
    prices["2330"], prices["2317"] = rising(30), rising(40)

    first = client.get(URL.format("2330")).json()
    assert client.get(URL.format("2330")).json() == first
    assert reads == ["2330"]
    assert client.get(URL.format("2317")).json()["bars"] == 40

    prices["2330"] = rising(31)
    stock_route.clear_api_caches()
    assert client.get(URL.format("2330")).json()["bars"] == 31


def test_a_finished_sync_makes_the_cached_answer_stale(stored, monkeypatch):
    prices, _ = stored
    prices["2330"] = rising(30)
    monkeypatch.setattr(stock_route.system_repo, "get_sync_epoch", lambda: 1)
    assert client.get(URL.format("2330")).json()["bars"] == 30

    prices["2330"] = rising(31)
    assert client.get(URL.format("2330")).json()["bars"] == 30
    monkeypatch.setattr(stock_route.system_repo, "get_sync_epoch", lambda: 2)
    assert client.get(URL.format("2330")).json()["bars"] == 31


class _Repo:
    def __init__(self):
        self.reads = []

    def load_price_history(self, ticker):
        self.reads.append(ticker)
        return rising(30)

    def get_sync_epoch(self):
        return 0


def test_cache_lasts_60_seconds(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("backend.services.key_levels_service.time.time", lambda: now[0])
    repo = _Repo()
    service = KeyLevelsService(stock_repo=repo, system_repo=repo)

    service.get_key_levels("2330")
    now[0] += 59
    service.get_key_levels("2330")
    assert repo.reads == ["2330"]
    now[0] += 1
    service.get_key_levels("2330")
    assert repo.reads == ["2330", "2330"]


def test_cache_is_bounded_and_drops_the_oldest(monkeypatch):
    monkeypatch.setattr(KeyLevelsService, "_CACHE_MAX_ENTRIES", 2)
    repo = _Repo()
    service = KeyLevelsService(stock_repo=repo, system_repo=repo)

    for ticker in ("1101", "1102", "1103"):
        service.get_key_levels(ticker)
    assert len(service._cache) == 2
    service.get_key_levels("1103")
    assert repo.reads == ["1101", "1102", "1103"]
    service.get_key_levels("1101")
    assert repo.reads[-1] == "1101"
