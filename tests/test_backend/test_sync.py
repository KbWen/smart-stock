"""How a sync ends, and what it says about the stocks it could not load.

Spec: docs/specs/data-freshness-and-failures.md, rules 1-4, 7 and 13.
"""
import os
import runpy
import subprocess
import sys
from datetime import datetime, timedelta

import pandas as pd
import pytest

# test_backtest.py leaves a fake core.data in sys.modules; same guard as test_transparency.py.
if "core.data" in sys.modules and not hasattr(sys.modules["core.data"], "get_db_connection"):
    del sys.modules["core.data"]

from fastapi.testclient import TestClient  # noqa: E402

import core.config  # noqa: E402
from backend.limiter import limiter  # noqa: E402
from backend.routes import sync  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
XHR = {"X-Requested-With": "XMLHttpRequest"}
FRESH_STATUS = dict(sync.sync_status, is_syncing=False, total=0, current=0, failed_count=0,
                    current_ticker="", last_updated=None, last_result=None)


def bars(n=300):
    close = [100.0 + i * 0.1 for i in range(n)]
    return pd.DataFrame({
        "date": pd.bdate_range(end=pd.Timestamp.now().normalize(), periods=n),
        "open": close, "high": close, "low": close, "close": close, "volume": 1000,
    })


@pytest.fixture
def env(monkeypatch, tmp_path):
    """A sync on an empty database with stocks and prices that the test sets."""
    # The module that the sync itself uses, whatever other test files did to sys.modules.
    data = sys.modules[sync.save_score_to_db.__module__]
    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "sync.db"))
    monkeypatch.setattr(core.config, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(sync, "sync_status", dict(FRESH_STATUS))
    monkeypatch.setattr(sync, "get_model_version", lambda: "v4.1")
    monkeypatch.setattr(sync, "predict_prob", lambda _df: None)

    class Env:
        prices = {}
        fetched = []
        history_file = tmp_path / "market_history.json"

        @staticmethod
        def status():
            return sync.get_sync_status_snapshot()

    def fetch(ticker, **_kwargs):
        Env.fetched.append(ticker)
        out = Env.prices[ticker]
        if isinstance(out, Exception):
            raise out
        return out

    Env.data, Env.fetched = data, []
    monkeypatch.setattr(sync, "fetch_stock_data", fetch)
    monkeypatch.setattr(sync, "get_all_tw_stocks", lambda: [{"code": c, "name": c} for c in Env.prices])
    return Env


def test_a_sync_of_every_stock_is_ok(env):
    env.prices = {"2330": bars(), "2317": bars(60)}
    assert sync.run_sync_task() == "ok"
    status = env.status()
    assert (status["last_result"], status["failed_count"], status["current"]) == ("ok", 0, 2)
    assert status["last_updated"] is not None
    assert not status["is_syncing"]
    assert env.history_file.exists()
    assert env.data.load_indicators_from_db("2317") is not None


@pytest.mark.parametrize("bad", [pd.DataFrame(), bars(59), RuntimeError("boom")])
def test_a_stock_without_usable_prices_counts_as_failed(env, bad):
    env.prices = {"2330": bars(), "2317": bad}
    assert sync.run_sync_task() == "partial"
    status = env.status()
    assert (status["last_result"], status["failed_count"], status["current"]) == ("partial", 1, 2)
    assert status["last_updated"] is not None


def test_a_database_error_counts_as_a_failure_of_that_stock(env, monkeypatch):
    env.prices = {"2330": bars(), "2317": bars()}
    real = sync.save_indicators_to_db

    def locked(ticker, *args, **kwargs):
        if ticker == "2317":
            raise env.data.DatabaseUnavailable("database is locked")
        return real(ticker, *args, **kwargs)

    monkeypatch.setattr(sync, "save_indicators_to_db", locked)
    assert sync.run_sync_task() == "partial"
    assert env.status()["failed_count"] == 1


def _no_list(env, monkeypatch):
    env.prices = {}


def _list_error(env, monkeypatch):
    def broken():
        raise RuntimeError("boom")
    monkeypatch.setattr(sync, "get_all_tw_stocks", broken)


def _all_fail(env, monkeypatch):
    env.prices = {"2330": pd.DataFrame(), "2317": pd.DataFrame()}


@pytest.mark.parametrize("outage, failed_count", [(_no_list, 0), (_list_error, 0), (_all_fail, 2)])
def test_a_failed_sync_changes_nothing_but_its_result(env, monkeypatch, outage, failed_count):
    env.prices = {"2330": bars()}
    sync.run_sync_task()
    sync.sync_status["last_updated"] = "2026-12-01T18:00:00"
    env.history_file.write_text("[]")

    outage(env, monkeypatch)
    assert sync.run_sync_task() == "failed"
    status = env.status()
    assert (status["last_result"], status["failed_count"]) == ("failed", failed_count)
    assert status["last_updated"] == "2026-12-01T18:00:00"
    assert env.history_file.read_text() == "[]"
    assert not status["is_syncing"]


def test_the_counters_of_the_last_sync_go_when_the_next_one_starts(env, monkeypatch):
    env.prices = {"2330": pd.DataFrame()}
    sync.run_sync_task()
    seen = {}
    monkeypatch.setattr(sync, "get_all_tw_stocks", lambda: seen.update(env.status()) or [])
    sync.run_sync_task()
    assert (seen["failed_count"], seen["current"], seen["is_syncing"]) == (0, 0, True)


def test_a_second_sync_does_not_start(env):
    sync.sync_status["is_syncing"] = True
    assert sync.run_sync_task() is None
    assert env.status()["last_result"] is None


# --- Stocks that need no work ------------------------------------------------

def _saved_indicators(env, age, fetched_age):
    now = datetime.now()
    env.data.save_to_db("2330", bars(), days=730, fetched_at=(now - fetched_age).astimezone())
    env.data.save_indicators_to_db("2330", pd.DataFrame({"rsi": [55.0]}), model_version="v4.1")
    conn = env.data.get_db_connection()
    conn.execute("UPDATE stock_indicators SET updated_at = ?", (str(now - age),))
    conn.commit()
    conn.close()


def _recomputed(env):
    return env.data.load_indicators_from_db("2330")["rsi"] != 55.0


def test_a_stock_with_fresh_indicators_counts_as_fine(env):
    _saved_indicators(env, age=timedelta(hours=1), fetched_age=timedelta(hours=2))
    env.prices = {"2330": bars(), "2317": pd.DataFrame()}
    assert sync.run_sync_task() == "partial"
    assert not _recomputed(env)
    status = env.status()
    assert (status["failed_count"], status["current"]) == (1, 2)
    assert status["last_updated"] is None  # this sync saved nothing


@pytest.mark.parametrize("age, fetched_age", [
    (timedelta(hours=7), timedelta(hours=8)),    # old
    (timedelta(hours=1), timedelta(minutes=5)),  # computed from bars that were replaced since
])
def test_indicators_of_other_prices_are_computed_again(env, age, fetched_age):
    _saved_indicators(env, age, fetched_age)
    env.prices = {"2330": bars()}
    assert sync.run_sync_task() == "ok"
    assert _recomputed(env)


def test_a_recalculation_does_not_keep_the_next_sync_from_loading_prices(env):
    """The demo data: indicators saved a minute ago, from prices of last summer."""
    old = bars().assign(date=pd.bdate_range(end="2026-06-12", periods=300).strftime("%Y-%m-%d"))
    env.data.save_to_db("2330", old)
    env.data.save_indicators_to_db("2330", pd.DataFrame({"rsi": [55.0]}), model_version="v4.1")
    env.prices = {"2330": pd.DataFrame()}
    assert sync.run_sync_task() == "failed"
    assert env.fetched == ["2330"]


# --- The endpoint ------------------------------------------------------------

@pytest.fixture
def client(env, monkeypatch):
    from backend.main import app

    calls = []
    monkeypatch.setattr(sync, "run_sync_task", lambda limit=None: calls.append(limit))
    limiter.reset()
    client = TestClient(app)
    client.syncs = calls
    yield client
    limiter.reset()


def test_starting_a_sync_needs_the_header(client):
    response = client.post("/api/sync")
    assert response.status_code == 403
    assert response.json()["message"] == "Missing X-Requested-With header"
    assert client.syncs == []
    assert client.post("/api/sync", headers=XHR).status_code == 200
    assert client.syncs == [None]


@pytest.mark.parametrize("limit", ["-1", "0", "abc"])
def test_a_limit_below_one_does_not_start_a_full_sync(client, limit):
    assert client.post(f"/api/sync?limit={limit}", headers=XHR).status_code == 422
    assert client.syncs == []


def test_the_limit_is_passed_on(client):
    assert client.post("/api/sync?limit=1", headers=XHR).status_code == 200
    assert client.syncs == [1]


def test_status_has_no_result_before_the_first_sync(client):
    body = client.get("/api/sync/status").json()
    assert body["last_result"] is None and body["last_updated"] is None


# --- The command line ----------------------------------------------------------

def _run_main(monkeypatch, *argv):
    """Runs backend/main.py as a script and returns its exit code."""
    monkeypatch.setattr(sys, "argv", ["main.py", *argv])
    try:
        runpy.run_path(os.path.join(ROOT, "backend", "main.py"), run_name="__main__")
    except SystemExit as e:
        return e.code
    return 0


@pytest.mark.parametrize("result, code", [("ok", 0), ("partial", 0), ("failed", 1), (None, 1)])
def test_the_exit_code_of_a_sync_from_the_command_line(env, monkeypatch, capsys, result, code):
    limits = []
    monkeypatch.setattr(sync, "run_sync_task", lambda limit=None: limits.append(limit) or result)
    assert _run_main(monkeypatch, "--sync", "--limit", "5") == code
    assert limits == [5]
    assert ("Sync Complete." in capsys.readouterr().out) == (code == 0)


def test_the_command_line_refuses_a_limit_below_one(env, monkeypatch, capsys):
    monkeypatch.setattr(sync, "run_sync_task", lambda limit=None: pytest.fail("a sync was started"))
    assert _run_main(monkeypatch, "--sync", "--limit", "-1") == 2
    assert "--limit must be 1 or more" in capsys.readouterr().err


# --- A broken database, in a process of its own (one copy of every module) -----

def _requests(tmp_path, prepare, *paths):
    code = (
        "from fastapi.testclient import TestClient\n"
        "from core import config, data\n"
        f"config.STOCK_LIST_CACHE = {str(tmp_path / 'list.json')!r}\n"
        "data.twstock = None\n"
        "data._live_universe = lambda: []\n"
        f"{prepare}\n"
        "from backend.main import app\n"
        "client = TestClient(app)\n"
        f"for path in {paths!r}:\n"
        "    r = client.get(path); print(r.status_code, r.json())\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120,
        env={**os.environ, "DB_PATH": str(tmp_path / "broken.db")},
    )
    assert out.returncode == 0, out.stderr
    return out.stdout.strip().splitlines()


def _unavailable(path):
    return f"503 {{'status': 'error', 'message': 'Database unavailable', 'path': '{path}'}}"


def test_a_broken_database_is_a_503(tmp_path):
    (tmp_path / "broken.db").write_bytes(b"this is not a database" * 100)
    paths = ("/api/market_status", "/api/v4/stock/2330", "/api/search?q=23")
    assert _requests(tmp_path, "", *paths) == [_unavailable(p.split("?")[0]) for p in paths]


def test_a_failing_query_outside_core_data_is_a_503_too(tmp_path):
    prepare = (
        "data.save_score_to_db('2330', {}, model_version='v4.1')\n"
        "conn = data.get_db_connection()\n"
        "conn.execute('ALTER TABLE stock_scores RENAME COLUMN trend_score TO gone')\n"
        "conn.commit()"
    )
    assert _requests(tmp_path, prepare, "/api/market_status") == [_unavailable("/api/market_status")]
