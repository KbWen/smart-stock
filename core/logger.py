import logging
import os
import queue
import threading
import time
from logging.handlers import RotatingFileHandler
from datetime import datetime
from core import config

# Ensure logs directory exists
LOGS_DIR = os.path.join(config.BASE_DIR, "logs")
if not os.path.exists(LOGS_DIR):
    os.makedirs(LOGS_DIR)

LOG_FILE = os.path.join(LOGS_DIR, "app.log")

# Optional alert sink. Alerts are sent ONLY when this is configured — when it is
# unset (the default), alerting is a silent no-op. We do not claim to alert when
# there is no sink (honesty-first).
ALERT_WEBHOOK_URL = os.getenv("ALERT_WEBHOOK_URL", "")
ALERTS_PER_MINUTE = 10    # a sync without a network logs one error per stock
ALERT_EXIT_WAIT = 5.0     # seconds the process may wait at exit for alerts still being sent

def setup_logger(name=__name__):
    """Sets up a logger with rotating file handler and console output."""
    logger = logging.getLogger(name)
    
    # Set level from config
    level_str = config.LOG_LEVEL.upper()
    level = getattr(logging, level_str, logging.INFO)
    logger.setLevel(level)

    # Prevent duplicate handlers
    if not logger.handlers:
        # File Handler (Rotating: 10MB per file, keep 5)
        file_handler = RotatingFileHandler(LOG_FILE, maxBytes=10*1024*1024, backupCount=5, encoding='utf-8')
        file_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)

        # Console Handler
        console_handler = logging.StreamHandler()
        console_formatter = logging.Formatter('%(levelname)s: %(message)s')
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)

        logger.addHandler(alert_handler)

    return logger

def send_alert(message, level="ERROR"):
    """
    Send an alert to the configured webhook (Slack/Discord/etc.) for ERROR or
    CRITICAL logs. No-op (and NOT logged) when ALERT_WEBHOOK_URL is unset — we
    do not imply an alert fired when no sink is configured. Best-effort:
    delivery failures are swallowed so alerting never breaks the logging path.
    """
    if not ALERT_WEBHOOK_URL:
        return

    alert_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    formatted_msg = f"🔔 [{level}] {alert_time}: {message}"
    try:
        import requests
        requests.post(ALERT_WEBHOOK_URL, json={"text": formatted_msg}, timeout=3)
    except Exception:
        # Never let alert delivery crash the caller's logging call.
        pass

class AlertHandler(logging.Handler):
    """Sends ERROR and CRITICAL records to the alert webhook, one alert per record.

    A background thread does the sending, so that a slow webhook does not hold up the
    request or sync that logged the error. Above ALERTS_PER_MINUTE the rest is counted
    and the number sent along. Only the message is sent; the traceback stays in the log.
    """
    def __init__(self):
        super().__init__(level=logging.ERROR)
        self._queue = queue.Queue()
        self._worker = None
        self._window_start = 0.0
        self._in_window = 0
        self._unsent = 0

    def emit(self, record):
        # A child logger hands its record to the parent logger, which has this handler too.
        if not ALERT_WEBHOOK_URL or getattr(record, "alerted", False):
            return
        if threading.current_thread() is self._worker:  # an error while sending an alert
            return
        try:
            record.alerted = True
            now = time.monotonic()
            if not self._window_start or now - self._window_start >= 60:
                self._window_start, self._in_window = now, 0
            self._in_window += 1
            if self._in_window > ALERTS_PER_MINUTE:
                self._unsent += 1
                return
            message = f"{record.name} - {record.getMessage()}"
            if self._unsent:
                message += f" (+{self._unsent} earlier errors, see logs/app.log)"
                self._unsent = 0
            self._send_later(message, record.levelname)
        except Exception:
            self.handleError(record)

    def _send_later(self, message, level):
        if self._worker is None:
            self._worker = threading.Thread(target=self._run, name="alerts", daemon=True)
            self._worker.start()
        self._queue.put((message, level))

    def _run(self):
        while True:
            message, level = self._queue.get()
            try:
                send_alert(message, level=level)
            finally:
                self._queue.task_done()

    def flush(self):
        """logging.shutdown() calls this at exit: a failed sync ends the process right
        after it logged the error, and that is the alert that matters."""
        if self._unsent:
            self._send_later(f"{self._unsent} more errors, see logs/app.log", "ERROR")
            self._unsent = 0
        with self._queue.all_tasks_done:
            self._queue.all_tasks_done.wait_for(
                lambda: not self._queue.unfinished_tasks, timeout=ALERT_EXIT_WAIT)

alert_handler = AlertHandler()

# Singleton-like default logger
default_logger = setup_logger("sniper")
