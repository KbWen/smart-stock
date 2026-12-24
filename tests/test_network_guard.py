"""The guard in conftest.py: unit tests stay off the network and off local data files."""
import os
import subprocess
import sys

from core import config

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 203.0.113.0/24 is reserved for documentation: nothing answers there.
_PROBE = '''
import socket
import pytest
import requests

def swallow(action):
    try:
        action()
    except Exception:
        pass

def test_socket():
    swallow(lambda: socket.create_connection(("203.0.113.1", 80), 1))

def test_requests_through_a_local_proxy(monkeypatch):
    swallow(lambda: requests.get("http://prices.example/", timeout=1))

def test_yfinance():
    curl_requests = pytest.importorskip("curl_cffi.requests")
    swallow(lambda: curl_requests.Session().get("http://203.0.113.1/", timeout=1))

def test_local_server_is_allowed():
    server = socket.create_server(("127.0.0.1", 0))
    socket.create_connection(server.getsockname(), 1).close()
    server.close()
'''


def test_a_swallowed_network_call_still_fails_the_test(tmp_path):
    probe = tmp_path / "test_probe.py"
    probe.write_text(_PROBE, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", str(probe), "-p", "tests.conftest", "-q",
         "-p", "no:cacheprovider", "--rootdir", str(tmp_path)],
        cwd=_ROOT, capture_output=True, text=True, encoding="utf-8",
        env={**os.environ, "HTTP_PROXY": "http://127.0.0.1:9", "PYTHONIOENCODING": "utf-8"},
    )
    out = result.stdout
    assert result.returncode == 1, out + result.stderr
    for target in ("203.0.113.1:80", "prices.example:80", "through curl_cffi"):
        assert target in out
    assert out.count("this unit test tried to reach the network") >= 3
    assert "4 passed, 3 errors" in out


def test_unit_tests_do_not_use_the_files_of_the_repository():
    for path in (config.DB_PATH, config.MODEL_PATH, config.STOCK_LIST_CACHE):
        assert not os.path.abspath(path).startswith(config.BASE_DIR + os.sep), path
