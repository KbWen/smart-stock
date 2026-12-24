"""Alerts: every ERROR of a setup_logger() logger reaches ALERT_WEBHOOK_URL once."""
import http.server
import json
import logging
import os
import subprocess
import sys
import threading
import time

import pytest
import requests

from core import config
from core import logger as logger_module


@pytest.fixture
def alerts(monkeypatch, tmp_path):
    """The texts posted to the webhook; a fresh handler, and no lines in the real log."""
    sent = []
    monkeypatch.setattr(logger_module, "ALERT_WEBHOOK_URL", "http://alerts.example/hook")
    monkeypatch.setattr(logger_module, "LOG_FILE", str(tmp_path / "app.log"))
    monkeypatch.setattr(logger_module, "alert_handler", logger_module.AlertHandler())
    monkeypatch.setattr(requests, "post", lambda url, json, timeout: sent.append(json["text"]))
    yield sent
    for name in [n for n in logging.Logger.manager.loggerDict if n.startswith("alerttest")]:
        logged = logging.getLogger(name)
        for handler in list(logged.handlers):
            logged.removeHandler(handler)
            if handler is not logger_module.alert_handler:
                handler.close()


def test_error_is_alerted_once_and_warning_is_not(alerts):
    logger_module.setup_logger("alerttest")
    log = logger_module.setup_logger("alerttest")  # set up twice, as re-imported modules do

    log.warning("only a warning")
    log.error("sync of %s failed", "2330")
    logger_module.alert_handler.flush()

    assert len(alerts) == 1
    assert "[ERROR]" in alerts[0] and "alerttest - sync of 2330 failed" in alerts[0]


def test_child_logger_does_not_alert_a_second_time_through_its_parent(alerts):
    logger_module.setup_logger("alerttest")
    logger_module.setup_logger("alerttest.stock").error("boom")
    logger_module.alert_handler.flush()
    assert len(alerts) == 1


def test_traceback_stays_out_of_the_alert(alerts):
    log = logger_module.setup_logger("alerttest")
    try:
        raise ValueError("inner detail")
    except ValueError:
        log.exception("request failed")
    logger_module.alert_handler.flush()
    assert len(alerts) == 1
    assert "request failed" in alerts[0] and "Traceback" not in alerts[0]


def test_nothing_is_sent_without_a_webhook(alerts, monkeypatch):
    monkeypatch.setattr(logger_module, "ALERT_WEBHOOK_URL", "")
    logger_module.setup_logger("alerttest").error("boom")
    logger_module.alert_handler.flush()
    assert alerts == []


def test_a_slow_webhook_does_not_hold_up_the_caller(alerts, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(requests, "post", lambda *a, **k: release.wait(10))
    log = logger_module.setup_logger("alerttest")

    started = time.monotonic()
    log.error("first")
    log.error("second")
    elapsed = time.monotonic() - started

    release.set()
    assert elapsed < 1
    logger_module.alert_handler.flush()


def test_a_failing_webhook_is_ignored_and_does_not_alert_about_itself(alerts, monkeypatch):
    log = logger_module.setup_logger("alerttest")
    calls = []

    def post(url, json, timeout):
        calls.append(json["text"])
        log.error("error while sending")
        raise requests.ConnectionError("webhook is down")

    monkeypatch.setattr(requests, "post", post)
    log.error("boom")
    logger_module.alert_handler.flush()
    assert len(calls) == 1

    log.error("next one")  # the sending thread survived
    logger_module.alert_handler.flush()
    assert len(calls) == 2


def test_a_flood_is_summed_up_instead_of_sent_one_by_one(alerts):
    log = logger_module.setup_logger("alerttest")
    limit = logger_module.ALERTS_PER_MINUTE
    for i in range(limit + 490):
        log.error("no prices for stock %s", i)
    logger_module.alert_handler.flush()
    assert len(alerts) == limit + 1
    assert "490 more errors" in alerts[-1]


def test_alert_of_a_process_that_ends_right_away_is_delivered(tmp_path):
    received = []

    class Hook(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            time.sleep(0.3)  # slower than the exit of the process
            received.append(json.loads(body)["text"])
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Hook)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        result = subprocess.run(
            [sys.executable, "-c",
             "import sys\nfrom core import logger\nlogger.LOG_FILE = sys.argv[1]\n"
             "logger.setup_logger('alerttest').error('sync failed')\nsys.exit(1)",
             str(tmp_path / "app.log")],
            cwd=config.BASE_DIR, capture_output=True, text=True, timeout=60,
            env={**os.environ, "ALERT_WEBHOOK_URL": f"http://127.0.0.1:{server.server_port}/"},
        )
    finally:
        server.shutdown()
        server.server_close()
    assert result.returncode == 1, result.stderr
    assert len(received) == 1 and "sync failed" in received[0]
