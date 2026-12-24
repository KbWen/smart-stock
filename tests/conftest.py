import sys
import os
import tempfile
import types

# Ensure project root is in sys.path for core imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# The defaults in core/config.py are files in the repository, i.e. a developer's own
# database, model and stock list. Has to happen before anything imports core.config.
_TEST_DATA_DIR = tempfile.TemporaryDirectory(prefix="smart-stock-tests-", ignore_cleanup_errors=True)
os.environ["DB_PATH"] = os.path.join(_TEST_DATA_DIR.name, "storage.db")
os.environ["MODEL_PATH"] = os.path.join(_TEST_DATA_DIR.name, "model_sniper.pkl")
os.environ.pop("ALERT_WEBHOOK_URL", None)  # errors that tests provoke must not alert anybody

from core import config

_STOCK_LIST_CACHE = os.path.join(_TEST_DATA_DIR.name, "stock_list_cache.json")
config.STOCK_LIST_CACHE = _STOCK_LIST_CACHE

# Provide lightweight twstock stub for test environments without full parser deps.
if "twstock" not in sys.modules:
    twstock_stub = types.ModuleType("twstock")
    twstock_stub.codes = {}
    sys.modules["twstock"] = twstock_stub

import ipaddress
import socket

import pytest
import pandas as pd
import numpy as np
import requests
import sqlite3
from unittest.mock import MagicMock

try:
    from curl_cffi import Curl  # what yfinance connects with; it bypasses Python's sockets
except ImportError:
    Curl = None

_PROXY_VARS = ("http_proxy", "https_proxy", "all_proxy")


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "integration: mark test as a live-market integration test (deselect with -m 'not integration')",
    )


def _is_local(address):
    if not isinstance(address, tuple):  # AF_UNIX
        return True
    host = address[0]
    if host in ("", "localhost", None):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def network_attempts(request, monkeypatch):
    """Fail a unit test that tries to reach another machine.

    The attempt itself raises OSError, as it would without a network. Production code
    often swallows that, so the test is failed here, after it ran. Tests marked
    `integration` keep the real network.
    """
    if request.node.get_closest_marker("integration"):
        yield None
        return

    attempts = []

    def refuse(target):
        attempts.append(target)
        raise ConnectionRefusedError(f"unit tests have no network: {target}")

    def guarded(original):
        def connect(sock, address, *args):
            if not _is_local(address):
                refuse(f"{address[0]}:{address[1]}")
            return original(sock, address, *args)
        return connect

    real_getaddrinfo = socket.getaddrinfo

    def getaddrinfo(host, port, *args, **kwargs):
        if not _is_local((host.decode() if isinstance(host, bytes) else host, port)):
            refuse(f"{host}:{port}")
        return real_getaddrinfo(host, port, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded(socket.socket.connect))
    monkeypatch.setattr(socket.socket, "connect_ex", guarded(socket.socket.connect_ex))
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    if Curl is not None:
        monkeypatch.setattr(Curl, "perform", lambda *a, **k: refuse("a server, through curl_cffi (yfinance)"))
    # A proxy is often on localhost and would hide the real target from the checks above.
    for name in _PROXY_VARS:
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.upper(), raising=False)
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")

    yield attempts

    if attempts:
        pytest.fail(
            f"this unit test tried to reach the network: {', '.join(sorted(set(attempts)))}. "
            "Mock the source, or mark the test `integration`.",
            pytrace=False,
        )


@pytest.fixture(autouse=True)
def stock_list_cache(monkeypatch):
    """Set again for each test: a test that reloads core.config resets it to the repository's file."""
    monkeypatch.setattr(config, "STOCK_LIST_CACHE", _STOCK_LIST_CACHE)


@pytest.fixture(autouse=True)
def offline_market_list(request, monkeypatch):
    """TWSE and TPEX do not answer, so the market list falls back as it does offline.

    Only the HTTP client of core.universe_source is replaced: a test of the live source
    mocks `universe_source.requests.get` or anything above it as usual.
    """
    if request.node.get_closest_marker("integration"):
        return
    from core import universe_source

    def get(url, **kwargs):
        raise requests.ConnectionError(f"unit tests have no network: {url}")

    offline_requests = types.ModuleType("requests")
    offline_requests.__dict__.update(requests.__dict__, get=get)
    monkeypatch.setattr(universe_source, "requests", offline_requests)


@pytest.fixture
def sample_stock_data():
    """Generates 300 days of synthetic stock data with a slight upward trend."""
    periods = 300
    dates = pd.date_range(end=pd.Timestamp.now(), periods=periods)
    data = {
        'date': dates,
        'open': np.linspace(100, 110, periods) + np.random.normal(0, 1, periods),
        'high': np.linspace(102, 112, periods) + np.random.normal(0, 1, periods),
        'low': np.linspace(98, 108, periods) + np.random.normal(0, 1, periods),
        'close': np.linspace(101, 111, periods) + np.random.normal(0, 1, periods),
        'volume': np.random.randint(1000, 5000, periods)
    }
    df = pd.DataFrame(data)
    # Ensure high is highest and low is lowest
    df['high'] = df[['open', 'close', 'high']].max(axis=1)
    df['low'] = df[['open', 'close', 'low']].min(axis=1)
    return df

@pytest.fixture
def mock_db(tmp_path):
    """Creates a temporary in-memory SQLite database for testing."""
    db_file = tmp_path / "test_stocks.db"
    conn = sqlite3.connect(db_file)
    # Create required tables
    conn.execute("CREATE TABLE stock_history (ticker TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL, volume INTEGER, PRIMARY KEY (ticker, date))")
    conn.execute("CREATE TABLE stock_scores (ticker TEXT, total_score REAL, trend_score REAL, momentum_score REAL, volatility_score REAL, last_price REAL, change_percent REAL, ai_probability REAL, model_version TEXT, updated_at TIMESTAMP, PRIMARY KEY (ticker, model_version))")
    conn.execute("CREATE TABLE stock_indicators (ticker TEXT PRIMARY KEY, rsi REAL, macd REAL, macd_signal REAL, ema_20 REAL, ema_50 REAL, sma_20 REAL, sma_60 REAL, k_val REAL, d_val REAL, atr REAL, bb_width REAL, model_version TEXT, updated_at TIMESTAMP)")
    conn.commit()
    yield conn
    conn.close()
