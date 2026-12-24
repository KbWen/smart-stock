import yfinance as yf
import pandas as pd
import numpy as np
import sqlite3
import os
import time
import json
try:
    import twstock
    _twstock_import_error = None
except Exception as e:  # optional dependency used only for ticker universe refresh
    twstock = None
    _twstock_import_error = repr(e)
try:
    from core import universe_source as _universe_source
except Exception:  # keep data layer importable even if live-source deps are missing
    _universe_source = None
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from functools import lru_cache, wraps
from threading import Lock
from zoneinfo import ZoneInfo
from core import config
from core.utils import safe_float
from core.logger import setup_logger

logger = setup_logger(__name__)

if twstock is None:
    logger.warning(
        "twstock cannot be imported (%s): without the live list there are no stock names and no OTC suffixes.",
        _twstock_import_error,
    )


class DatabaseUnavailable(Exception):
    """The database could not be read: not the same as a row that is not there."""


def _raises_database_unavailable(func):
    """Log a database error in ``func`` and raise it as DatabaseUnavailable."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except (sqlite3.Error, pd.errors.DatabaseError) as e:
            logger.error("Database error in %s: %s", func.__name__, e)
            raise DatabaseUnavailable(f"{func.__name__}: {e}") from e
    return wrapper


_DB_INIT_LOCK = Lock()
_DB_READY = False
_DB_READY_PATH = None

_ticker_suffix_map = {}
_ticker_suffix_lock = Lock()

def get_ticker_suffix(ticker: str) -> str:
    """Returns '.TWO' for TPEX/OTC stocks, '.TW' for TWSE/Listed stocks."""
    code = standardize_ticker(ticker).upper()
    import re
    # Bond and leveraged ETFs and preferred shares end in a letter (00679B, 00631L, 2881A).
    if not re.match(r'^\d+[A-Z]?$', code):
        return ""
    with _tw_stocks_cache_lock:
        market = (_tw_stocks_cache.get("market_map") or {}).get(code)
    if market in ('上市', '上櫃'):
        return ".TWO" if market == '上櫃' else ".TW"
    global _ticker_suffix_map
    with _ticker_suffix_lock:
        if not _ticker_suffix_map:
            _ticker_suffix_map = {
                s["code"]: (".TWO" if s["market"] == '上櫃' else ".TW") for s in _twstock_universe()
            }
        return _ticker_suffix_map.get(code, ".TW")



def _create_db_connection():
    conn = sqlite3.connect(config.DB_PATH, timeout=config.DB_TIMEOUT)
    conn.row_factory = sqlite3.Row  # Return dict-like rows
    return conn

def ensure_db_initialized():
    """Initialize DB schema/migrations once per process per DB path before usage."""
    global _DB_READY, _DB_READY_PATH
    db_path = config.DB_PATH

    if _DB_READY and _DB_READY_PATH == db_path:
        return

    with _DB_INIT_LOCK:
        db_path = config.DB_PATH
        if _DB_READY and _DB_READY_PATH == db_path:
            return
        init_db()
        _DB_READY = True
        _DB_READY_PATH = db_path

@_raises_database_unavailable
def get_db_connection():
    ensure_db_initialized()
    return _create_db_connection()


def get_history_context() -> Optional[Dict[str, Any]]:
    """Honest data-sufficiency context: distinct ticker count + date range of stock_history.

    Returns None if the table is empty or the query fails — never fabricates a value.
    """
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT COUNT(DISTINCT ticker) AS n, MIN(date) AS min_date, MAX(date) AS max_date "
            "FROM stock_history"
        ).fetchone()
        if not row or not row["n"]:
            return None
        return {
            "sample_size": int(row["n"]),
            "date_range": {"start": row["min_date"], "end": row["max_date"]},
        }
    except Exception as e:
        logger.warning("Failed to compute history context", extra={"error": str(e)})
        return None
    finally:
        conn.close()

def standardize_ticker(ticker: str) -> str:
    """Standardizes Taiwan stock tickers to numeric codes (e.g., 2454.TW -> 2454)."""
    if not ticker: return ticker
    # Strip common Taiwan suffixes
    for suffix in ['.TW', '.TWO']:
        if ticker.upper().endswith(suffix):
            return ticker[:-len(suffix)]
    return ticker

def init_db():
    conn = _create_db_connection()
    cursor = conn.cursor()
    
    # Enable Write-Ahead Logging for concurrency
    cursor.execute("PRAGMA journal_mode=WAL;")

    # Ensure table exists
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_history (
            ticker TEXT,
            date DATE,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume INTEGER,
            PRIMARY KEY (ticker, date)
        )
    ''')

    # Create indexes after table creation
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_stock_date ON stock_history (ticker, date)")

    # Create scores table for fast ranking
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_scores (
            ticker TEXT,
            total_score REAL,
            trend_score REAL,
            momentum_score REAL,
            volatility_score REAL,
            last_price REAL,
            change_percent REAL,
            ai_probability REAL,
            model_version TEXT,
            updated_at TIMESTAMP,
            PRIMARY KEY (ticker, model_version)
        )
    ''')
    
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_scores_version ON stock_scores (model_version)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_scores_updated ON stock_scores (updated_at DESC)')
    
    # Strategy Lab: saved backtest parameter bundles (local-only, additive).
    # Never touched by seed_demo / recalculate_all — those only touch stock_* tables.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS strategies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            params TEXT NOT NULL,
            notes TEXT,
            created_at TEXT,
            updated_at TEXT
        )
    ''')

    # Create indicators table for caching computation results
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_indicators (
            ticker TEXT PRIMARY KEY,
            rsi REAL,
            macd REAL,
            macd_signal REAL,
            ema_20 REAL,
            ema_50 REAL,
            sma_20 REAL,
            sma_60 REAL,
            k_val REAL,
            d_val REAL,
            atr REAL,
            bb_width REAL,
            rel_vol REAL,
            is_squeeze INTEGER,
            kd_cross_flag INTEGER,
            model_version TEXT,
            updated_at TIMESTAMP
        )
    ''')
    
    # When each stock's newest bar was downloaded, and how many days that download covered (NULL:
    # not known). A bar of the current day changes until the session closes.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_price_fetches (
            ticker TEXT PRIMARY KEY,
            days INTEGER,
            fetched_at TIMESTAMP
        )
    ''')

    # Migration: Check if columns exist
    try:
        cursor.execute("SELECT ai_probability FROM stock_scores LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE stock_scores ADD COLUMN ai_probability REAL")
        
    try:
        cursor.execute("SELECT model_version FROM stock_scores LIMIT 1")
    except sqlite3.OperationalError:
        logger.info("Migrating DB: Adding model_version to stock_scores")
        cursor.execute("ALTER TABLE stock_scores ADD COLUMN model_version TEXT")

    try:
        cursor.execute("SELECT model_version FROM stock_indicators LIMIT 1")
    except sqlite3.OperationalError:
        logger.info("Migrating DB: Adding model_version to stock_indicators")
        cursor.execute("ALTER TABLE stock_indicators ADD COLUMN model_version TEXT")

    try:
        cursor.execute("SELECT bb_width FROM stock_indicators LIMIT 1")
    except sqlite3.OperationalError:
        logger.info("Migrating DB: Adding bb_width to stock_indicators")
        cursor.execute("ALTER TABLE stock_indicators ADD COLUMN bb_width REAL")

    try:
        cursor.execute("SELECT rel_vol FROM stock_indicators LIMIT 1")
    except sqlite3.OperationalError:
        logger.info("Migrating DB: Adding rel_vol to stock_indicators")
        cursor.execute("ALTER TABLE stock_indicators ADD COLUMN rel_vol REAL")

    try:
        cursor.execute("SELECT is_squeeze FROM stock_indicators LIMIT 1")
    except sqlite3.OperationalError:
        logger.info("Migrating DB: Adding is_squeeze to stock_indicators")
        cursor.execute("ALTER TABLE stock_indicators ADD COLUMN is_squeeze INTEGER")

    try:
        cursor.execute("SELECT kd_cross_flag FROM stock_indicators LIMIT 1")
    except sqlite3.OperationalError:
        logger.info("Migrating DB: Adding kd_cross_flag to stock_indicators")
        cursor.execute("ALTER TABLE stock_indicators ADD COLUMN kd_cross_flag INTEGER")
        
    conn.commit()
    conn.close()

@_raises_database_unavailable
def save_indicators_to_db(ticker, df, **kwargs):
    """Saves the last row of indicators to DB for fast scanning.

    An indicator that could not be computed is stored as NULL, never as 0.
    """
    if df.empty: return
    ticker = standardize_ticker(ticker)
    last = df.iloc[-1]
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT OR REPLACE INTO stock_indicators (
                ticker, rsi, macd, macd_signal, ema_20, ema_50, sma_20, sma_60, k_val, d_val, atr, bb_width, rel_vol, is_squeeze, kd_cross_flag, model_version, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            ticker, 
            safe_float(last.get('rsi'), None), safe_float(last.get('macd'), None), safe_float(last.get('macd_signal'), None),
            safe_float(last.get('ema_20'), None), safe_float(last.get('ema_50'), None),
            safe_float(last.get('sma_20'), None), safe_float(last.get('sma_60'), None),
            safe_float(last.get('k'), None), safe_float(last.get('d'), None),
            safe_float(last.get('atr'), None),
            safe_float(last.get('bb_width'), None),
            safe_float(last.get('rel_vol'), None),
            1 if bool(last.get('is_squeeze', False)) else 0,
            1 if bool(last.get('kd_cross_flag', False)) else 0,
            kwargs.get('model_version'),
            datetime.now()
        ))
        conn.commit()
    finally:
        conn.close()

@_raises_database_unavailable
def load_indicators_from_db(ticker):
    """Loads cached indicators for a specific ticker."""
    ticker = standardize_ticker(ticker)
    conn = get_db_connection()
    query = 'SELECT * FROM stock_indicators WHERE ticker = ?'
    try:
        df = pd.read_sql(query, conn, params=(ticker,))
        if not df.empty:
            record = df.to_dict('records')[0]
            # Sanitize for JSON
            for k, v in record.items():
                if pd.isna(v): record[k] = None
            return record
        return None
    finally:
        conn.close()


@_raises_database_unavailable
def load_indicators_for_tickers(tickers: List[str], chunk_size: int = 200) -> Dict[str, Dict]:
    """Load cached indicators for multiple tickers in batches.

    Uses chunked ``IN`` queries to avoid per-ticker DB round-trips on list endpoints.
    """
    if not tickers:
        return {}

    conn = get_db_connection()
    results: Dict[str, Dict] = {}
    try:
        for i in range(0, len(tickers), chunk_size):
            chunk = tickers[i:i + chunk_size]
            placeholders = ",".join(["?"] * len(chunk))
            query = f"SELECT * FROM stock_indicators WHERE ticker IN ({placeholders})"
            df = pd.read_sql(query, conn, params=chunk)
            if df.empty:
                continue
            for record in df.to_dict('records'):
                for k, v in record.items():
                    if pd.isna(v):
                        record[k] = None
                ticker = record.get("ticker")
                if ticker:
                    results[ticker] = record
        return results
    finally:
        conn.close()

# Manual TTL Cache for TW Stocks
_tw_stocks_cache = {
    "data": None,
    "last_updated": 0,
    "name_map": None,
    "market_map": None
}
_tw_stocks_cache_lock = Lock()
# Names are looked up once per row: without this wait, every row would try the network again.
_NO_LIST_RETRY_SECONDS = 60

def _live_universe():
    """Fetch the universe from authoritative live TWSE/TPEX sources.

    Returns [] on any failure (network, parse, missing optional deps) so callers
    fall back to twstock / file cache. Never raises.
    """
    if _universe_source is None:
        return []
    try:
        return _universe_source.build_universe(twstock_module=twstock)
    except Exception as e:
        logger.warning("Live universe fetch failed; will fall back: %s", e)
        return []


def _twstock_universe():
    """Build the universe from the bundled twstock static list (offline fallback).

    Includes both 股票 and ETF across 上市/上櫃, tagged with market + kind.
    """
    stocks = []
    if twstock is None:
        return stocks
    try:
        for code, info in twstock.codes.items():
            if info.type in ('股票', 'ETF') and info.market in ('上市', '上櫃'):
                stocks.append({
                    "code": code,
                    "name": info.name,
                    "market": info.market,
                    "kind": "ETF" if info.type == 'ETF' else "股票",
                })
    except Exception as e:
        logger.warning("twstock universe build failed", extra={"error": str(e)})
    return stocks


def _normalize_loaded(stocks):
    """Ensure every entry has code/name/market/kind (back-compat for legacy caches)."""
    normalized = []
    for s in stocks or []:
        raw_code = s.get("code")
        if raw_code is None:
            continue
        code = str(raw_code).strip()
        if not code or code.lower() == "none":  # drop corrupted/phantom cache rows
            continue
        kind = s.get("kind")
        if not kind:
            if _universe_source is not None:
                kind = _universe_source.classify_kind(code, s.get("name"), twstock)
            else:
                kind = "ETF" if code.startswith("00") else "股票"
        normalized.append({
            "code": code,
            "name": str(s.get("name", "") or code).strip(),
            "market": s.get("market") or "unknown",
            "kind": kind,
        })
    return normalized


def _set_universe_cache(stocks, now):
    with _tw_stocks_cache_lock:
        _tw_stocks_cache["data"] = stocks
        _tw_stocks_cache["last_updated"] = now
        _tw_stocks_cache["name_map"] = {s['code']: s['name'] for s in stocks}
        _tw_stocks_cache["market_map"] = {s['code']: s.get('market') for s in stocks}


def _write_universe_file(stocks):
    if not stocks:  # never overwrite a good cache with an empty result
        return
    try:
        with open(config.STOCK_LIST_CACHE, 'w', encoding='utf-8') as f:
            json.dump(stocks, f, ensure_ascii=False)
    except Exception as e:
        logger.warning("Failed to write stock list file cache", extra={"error": str(e)})


def _existing_universe():
    """The list that is already there, however old: from memory, else from the file."""
    with _tw_stocks_cache_lock:
        existing = _tw_stocks_cache.get("data") or []
    if not existing and os.path.exists(config.STOCK_LIST_CACHE):
        try:
            with open(config.STOCK_LIST_CACHE, 'r', encoding='utf-8') as f:
                existing = _normalize_loaded(json.load(f))
        except Exception:
            existing = []
    if not existing:
        logger.warning("No universe source available; returning empty list.")
    return existing


def _fetch_universe():
    """Fetch the list now (live → twstock → what is already there) and update the caches."""
    stocks = _normalize_loaded(_live_universe())
    if stocks:
        # Only a live list goes to the file: a fallback there would replace a good list for 24 h.
        _write_universe_file(stocks)
    else:
        stocks = _twstock_universe() or _existing_universe()
    _set_universe_cache(stocks, time.time())
    return stocks


def get_all_tw_stocks():
    """Return the full 上市 (TWSE) + 上櫃 (TPEX) universe as {code,name,market,kind}.

    Sourcing precedence: in-memory cache → fresh file cache → live TWSE/TPEX →
    twstock static fallback → any existing/stale cache. ETFs are included. A failed
    refresh never blanks out a previously good list. Thread-safe; caches 1h in
    memory and 24h on disk. Without any list the next attempt waits 60 seconds.
    """
    now = time.time()

    # 1. Memory cache
    with _tw_stocks_cache_lock:
        cached = _tw_stocks_cache["data"]
        ttl = config.CACHE_DURATION if cached else _NO_LIST_RETRY_SECONDS
        if cached is not None and (now - _tw_stocks_cache["last_updated"] < ttl):
            return cached

    # 2. Fresh file cache (24h TTL)
    if os.path.exists(config.STOCK_LIST_CACHE):
        try:
            mtime = os.path.getmtime(config.STOCK_LIST_CACHE)
            if now - mtime < 86400:
                with open(config.STOCK_LIST_CACHE, 'r', encoding='utf-8') as f:
                    stocks = _normalize_loaded(json.load(f))
                if stocks:
                    _set_universe_cache(stocks, now)
                    return stocks
        except Exception as e:
            logger.warning("Failed to read stock list file cache", extra={"error": str(e)})

    # 3. Live authoritative source, 4. twstock fallback, 5. any existing/stale data
    return _fetch_universe()


def refresh_stock_universe(force: bool = False):
    """Force a live re-fetch of the universe and update caches.

    Returns the refreshed list. On a failed/empty live fetch, falls back to
    twstock; if that is also empty, the existing cache is preserved (not blanked).
    When ``force`` is False this is cache-first (== get_all_tw_stocks).
    """
    return _fetch_universe() if force else get_all_tw_stocks()


@_raises_database_unavailable
def report_history_coverage(tickers=None, chunk_size: int = 500):
    """Report how many universe tickers have enough price history for predict/train.

    Returns ``{universe, with_predict_rows, with_train_rows, short}``. ``short`` lists
    tickers below MIN_PREDICT_ROWS — the backfill candidates. Counts are surfaced,
    never silent.
    """
    if tickers is None:
        tickers = [s["code"] for s in get_all_tw_stocks()]
    tickers = [standardize_ticker(t) for t in tickers]

    counts = {}
    if tickers:
        conn = get_db_connection()
        try:
            for i in range(0, len(tickers), chunk_size):
                chunk = tickers[i:i + chunk_size]
                placeholders = ",".join(["?"] * len(chunk))
                query = (
                    f"SELECT ticker, COUNT(*) AS n FROM stock_history "
                    f"WHERE ticker IN ({placeholders}) GROUP BY ticker"
                )
                for row in conn.execute(query, chunk).fetchall():
                    counts[row["ticker"]] = row["n"]
        finally:
            conn.close()

    min_predict = config.MIN_PREDICT_ROWS
    min_train = config.MIN_TRAIN_ROWS
    with_predict = sum(1 for t in tickers if counts.get(t, 0) >= min_predict)
    with_train = sum(1 for t in tickers if counts.get(t, 0) >= min_train)
    short = [t for t in tickers if counts.get(t, 0) < min_predict]
    return {
        "universe": len(tickers),
        "with_predict_rows": with_predict,
        "with_train_rows": with_train,
        "short": short,
    }


def backfill_history(tickers=None, days: int = 730, limit=None):
    """Fetch missing/short price history for backfill candidates.

    When ``tickers`` is None, derives the short list from ``report_history_coverage``.
    Returns ``{attempted, fetched}``. Reuses the rate-limited ``fetch_stock_data``.
    """
    if tickers is None:
        tickers = report_history_coverage()["short"]
    if limit is not None:
        tickers = tickers[:limit]
    fetched = 0
    for code in tickers:
        df = fetch_stock_data(code, days=days, force_download=True)
        if not df.empty:
            fetched += 1
    return {"attempted": len(tickers), "fetched": fetched}

def get_stock_name(ticker: str) -> Optional[str]:
    """Returns the stock name from cached name map, loading cache when needed."""
    with _tw_stocks_cache_lock:
        has_name_map = bool(_tw_stocks_cache.get("name_map"))
    if not has_name_map:
        get_all_tw_stocks()  # Load cache

    code_only = standardize_ticker(ticker)
    with _tw_stocks_cache_lock:
        name_map = _tw_stocks_cache.get("name_map") or {}
    return name_map.get(code_only)

TAIPEI = ZoneInfo("Asia/Taipei")
# Half an hour after the close: from then on the bar of the day no longer changes.
SESSION_FINAL_HOUR = 14
# The fewest bars a stock can be scored on.
MIN_SCORE_ROWS = 60


def _taipei_now() -> datetime:
    return datetime.now(TAIPEI)


def _last_final_session() -> datetime:
    """14:00 Taiwan time of the last weekday whose daily bar is final. Holidays are not known here."""
    session = _taipei_now().replace(minute=0, second=0, microsecond=0)
    if session.hour < SESSION_FINAL_HOUR:
        session -= timedelta(days=1)
    while session.weekday() >= 5:
        session -= timedelta(days=1)
    return session.replace(hour=SESSION_FINAL_HOUR)


def _load_price_fetch(ticker: str):
    """``(fetched_at, days)`` of the download that holds the newest bar, or None when not known."""
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT fetched_at, days FROM stock_price_fetches WHERE ticker = ?",
            (standardize_ticker(ticker),),
        ).fetchone()
        return (datetime.fromisoformat(row["fetched_at"]), row["days"]) if row else None
    finally:
        conn.close()


@_raises_database_unavailable
def get_price_fetch_time(ticker: str) -> Optional[datetime]:
    """When the newest stored bar was downloaded (with its time zone), or None when not known."""
    fetch = _load_price_fetch(ticker)
    return fetch[0] if fetch else None


def _stored_prices_are_current(ticker: str, df: pd.DataFrame, days: int) -> bool:
    """Whether the stored bars ``df`` hold every final bar of the last ``days`` days."""
    fetch = _load_price_fetch(ticker)
    session = _last_final_session()
    if fetch is None or fetch[0] < session:
        return False  # the bar of that session is missing, or was taken before it was final
    fetched_at, fetched_days = fetch
    has_session = df.iloc[-1]['date'].date() >= session.date()
    if fetched_days is None:
        # Bulk history of unknown length: enough bars to score, without a hole before the newest.
        recent = df['date'].iloc[-MIN_SCORE_ROWS:]
        span = recent.iloc[-1] - recent.iloc[0]
        return has_session and len(recent) == MIN_SCORE_ROWS and span < timedelta(days=100)
    if fetched_days < days:
        return False  # a shorter download: older bars can be missing
    # No bar for that session is a holiday, a halted stock or a late source: ask again in an hour.
    return has_session or _taipei_now() - fetched_at < timedelta(hours=1)


def save_to_db(ticker, df, days=None, fetched_at=None):
    """Save daily bars and return how many were written.

    ``fetched_at`` is the time the download started (default: now) and ``days`` the window it
    asked for, when known; both decide later whether the bars must be downloaded again.
    """
    if df.empty: return 0
    
    conn = get_db_connection()
    try:
        df = df.reset_index() if 'date' not in df.columns else df
        df = df[df['close'].notna()]
        if df.empty: return 0
        if not pd.api.types.is_string_dtype(df['date']):
             df = df.assign(date=df['date'].dt.strftime('%Y-%m-%d'))
             
        # Records
        records = df[['date', 'open', 'high', 'low', 'close', 'volume']].to_dict('records')
        # Add standardized ticker to each record
        std_ticker = standardize_ticker(ticker)
        for r in records: r['ticker'] = std_ticker
            
        cursor = conn.cursor()
        cursor.executemany('''
            INSERT OR REPLACE INTO stock_history (ticker, date, open, high, low, close, volume)
            VALUES (:ticker, :date, :open, :high, :low, :close, :volume)
        ''', records)
        newest = cursor.execute(
            "SELECT MAX(date) FROM stock_history WHERE ticker = ? AND close IS NOT NULL", (std_ticker,)
        ).fetchone()[0]
        if max(r['date'] for r in records) == newest:  # older bars say nothing about the newest one
            cursor.execute(
                "INSERT OR REPLACE INTO stock_price_fetches (ticker, days, fetched_at) VALUES (?, ?, ?)",
                (std_ticker, days, (fetched_at or _taipei_now()).isoformat()),
            )
        conn.commit()
        return len(records)
    except Exception as e:
        logger.error("DB error while saving price history", extra={"ticker": ticker, "error": str(e)})
        return 0
    finally:
        conn.close()

@_raises_database_unavailable
def load_from_db(ticker: str, days: int = 730) -> pd.DataFrame:
    """Daily bars of the last ``days`` days; empty when none are stored."""
    ticker = standardize_ticker(ticker)
    conn = get_db_connection()
    
    # Optimization: Filter by date to avoid loading full history
    start_date = (_taipei_now() - timedelta(days=days)).strftime('%Y-%m-%d')
    # Databases from before 2026-12 can hold bars without a close.
    query = 'SELECT * FROM stock_history WHERE ticker = ? AND date >= ? AND close IS NOT NULL ORDER BY date ASC'
    
    try:
        df = pd.read_sql(query, conn, params=(ticker, start_date))
        if not df.empty:
            df['date'] = pd.to_datetime(df['date'])
        return df
    finally:
        conn.close()

@_raises_database_unavailable
def fetch_stock_data(ticker: str, days: int = 730, force_download: bool = False) -> pd.DataFrame:
    # 1. Try DB
    if not force_download:
        df = load_from_db(ticker, days)
        if not df.empty and _stored_prices_are_current(ticker, df, days):
            return df

    # 2. Fetch from YFinance with Retry Logic (Exponential Backoff)
    clean_code = standardize_ticker(ticker)
    
    if ticker.upper().endswith('.TW') or ticker.upper().endswith('.TWO'):
        suffix = ".TW" if ticker.upper().endswith('.TW') else ".TWO"
    else:
        suffix = get_ticker_suffix(clean_code)
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
            import random
            time.sleep(random.uniform(0.5, 1.5))
            fetched_at = _taipei_now()
            yf_ticker = f"{clean_code}{suffix}"
            stock = yf.Ticker(yf_ticker)
            df = stock.history(period=f"{days}d", auto_adjust=True)
            
            if df.empty:
                alternative_suffix = ".TWO" if suffix == ".TW" else ".TW"
                yf_ticker = f"{clean_code}{alternative_suffix}"
                stock = yf.Ticker(yf_ticker)
                df = stock.history(period=f"{days}d", auto_adjust=True)
                if not df.empty:
                    suffix = alternative_suffix
                
            if not df.empty:
                df = df.reset_index()
                df.columns = [c.lower() for c in df.columns]
                df = df[df['close'].notna()]
                if 'date' in df.columns:
                    # Calendar days, as load_from_db returns them: the source can add the live quote
                    # of today, with a time, next to the bar of today.
                    df = df.sort_values('date')
                    df['date'] = pd.to_datetime(pd.to_datetime(df['date']).dt.strftime('%Y-%m-%d'))
                    df = df.drop_duplicates(subset=['date'], keep='last').reset_index(drop=True)
            if not df.empty:
                save_to_db(ticker, df, days=days, fetched_at=fetched_at)
                return df
                
        except DatabaseUnavailable:
            raise  # another download does not repair the database
        except Exception as e:
            # Shift suffix defensively for the next retry in case of timeout/network errors
            if suffix == ".TW":
                suffix = ".TWO"
            elif suffix == ".TWO" and attempt == 0:
                suffix = ".TW"
            wait_time = (2 ** attempt)  # 1s, 2s, 4s
            logger.warning("Fetch error, retrying", extra={"ticker": ticker, "attempt": attempt + 1, "max_retries": max_retries, "wait_seconds": wait_time, "error": str(e)})
            time.sleep(wait_time)
            
    logger.error("Failed to fetch ticker after retries", extra={"ticker": ticker, "max_retries": max_retries})
    return pd.DataFrame()

def save_score_to_db(ticker, score_data, ai_prob=None, model_version=None):
    ticker = standardize_ticker(ticker)
    conn = get_db_connection()
    # v4 compatibility mapping (v2 keys -> v1 columns)
    total = score_data.get('total_score_v2') if 'total_score_v2' in score_data else score_data.get('total_score', 0)
    trend = score_data.get('trend_score_v2') if 'trend_score_v2' in score_data else score_data.get('trend_score', 0)
    momentum = score_data.get('momentum_score_v2') if 'momentum_score_v2' in score_data else score_data.get('momentum_score', 0)
    volatility = score_data.get('volatility_score_v2') if 'volatility_score_v2' in score_data else score_data.get('volatility_score', 0)
    try:
        conn.execute('''
            INSERT OR REPLACE INTO stock_scores (ticker, total_score, trend_score, momentum_score, volatility_score, last_price, change_percent, ai_probability, model_version, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            ticker,
            safe_float(total),
            safe_float(trend),
            safe_float(momentum),
            safe_float(volatility),
            safe_float(score_data.get('last_price', 0)),
            safe_float(score_data.get('change_percent', 0)),
            # Preserve NULL when the prediction is unavailable — never store a fake 0.0
            (None if ai_prob is None else safe_float(ai_prob)),
            model_version,
            datetime.now()
        ))
        conn.commit()
    finally:
        conn.close()


@_raises_database_unavailable
def get_latest_score_for_ticker(ticker: str, model_version: Optional[str] = None) -> Optional[Dict]:
    """Load latest score snapshot for a ticker.

    If model_version is omitted, returns the most recently updated row.
    """
    ticker = standardize_ticker(ticker)
    conn = get_db_connection()
    try:
        if model_version:
            row = conn.execute(
                """
                SELECT * FROM stock_scores
                WHERE ticker = ? AND model_version = ?
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                (ticker, model_version),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT * FROM stock_scores
                WHERE ticker = ?
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                (ticker,),
            ).fetchone()

        return dict(row) if row else None
    finally:
        conn.close()

@_raises_database_unavailable
def get_display_model_version(conn=None) -> Optional[str]:
    """The model version whose scores lists and market status show, or None without scores.

    Of the versions that cover at least 80% as many stocks as the largest one, the one calculated
    last: a set that is still being computed does not replace a complete one.
    """
    own_conn = conn is None
    if own_conn:
        conn = get_db_connection()
    try:
        row = conn.execute(
            """
            WITH sets AS (
                SELECT model_version, COUNT(*) AS stocks, MAX(updated_at) AS calculated_at
                FROM stock_scores
                WHERE model_version IS NOT NULL
                GROUP BY model_version
            )
            SELECT model_version FROM sets
            WHERE stocks * 100 >= 80 * (SELECT MAX(stocks) FROM sets)
            ORDER BY calculated_at DESC, stocks DESC, model_version DESC
            LIMIT 1
            """
        ).fetchone()
        return row[0] if row else None
    finally:
        if own_conn:
            conn.close()


@_raises_database_unavailable
def get_top_scores_from_db(limit=50, sort_by='score', version=None):
    conn = get_db_connection()

    order_clause = "total_score DESC"
    if sort_by == 'ai':
        order_clause = "ai_probability DESC"

    query = (
        "SELECT *, updated_at AS last_sync FROM stock_scores WHERE model_version = ? "
        f"ORDER BY {order_clause} LIMIT ?"
    )

    try:
        version = version or get_display_model_version(conn)
        return [dict(row) for row in conn.execute(query, (version, limit)).fetchall()]
    finally:
        conn.close()

# Walks the (ticker, date) index from ticker to ticker instead of over every bar: on 800,000 bars
# 14 ms against 90 ms for a plain MAX(date).
_STORED_TICKERS_SQL = """
    WITH RECURSIVE stored(ticker) AS (
        SELECT MIN(ticker) FROM stock_history
        UNION ALL
        SELECT (SELECT MIN(ticker) FROM stock_history WHERE ticker > stored.ticker)
        FROM stored WHERE stored.ticker IS NOT NULL
    )
"""


@_raises_database_unavailable
def get_price_date(conn) -> Optional[str]:
    """The date of the last stored daily bar (``YYYY-MM-DD``), or None without prices."""
    newest = conn.execute(
        _STORED_TICKERS_SQL
        + """
        SELECT MAX((
            SELECT date FROM stock_history h
            WHERE h.ticker = stored.ticker AND h.close IS NOT NULL
            ORDER BY date DESC LIMIT 1
        )) FROM stored
        """
    ).fetchone()[0]
    return str(newest)[:10] if newest else None


@_raises_database_unavailable
def search_stocks_global(query: str):
    """Up to 10 stocks of the database or the stock list whose code or name contains ``query``.

    Stocks with stored data come first.
    """
    q = standardize_ticker(query.strip()).upper()
    if not q:
        return []
    names = {s["code"]: s["name"] for s in get_all_tw_stocks()}
    conn = get_db_connection()
    try:
        sql = _STORED_TICKERS_SQL + "SELECT ticker FROM stored UNION SELECT ticker FROM stock_scores"
        stored = {row["ticker"] for row in conn.execute(sql).fetchall() if row["ticker"]}
    finally:
        conn.close()

    matches = [
        code for code in stored | names.keys()
        if q in code.upper() or q in (names.get(code) or "").upper()
    ]
    matches.sort(key=lambda code: (code.upper() != q, code not in stored, not code.upper().startswith(q), code))
    return [{"ticker": code, "name": names.get(code) or code} for code in matches[:10]]


@_raises_database_unavailable
def load_sparklines_from_db(tickers: List[str], days: int = 30) -> Dict[str, List[Dict[str, Any]]]:
    """Close-only histories of the last ``days`` bars per ticker, whatever their dates, in one query."""
    if not tickers:
        return {}

    conn = get_db_connection()
    # The date of the oldest wanted bar comes from the index, so older bars are never read.
    placeholders = ",".join(["(?)"] * len(tickers))
    query = f"""
        WITH wanted(ticker) AS (VALUES {placeholders}),
        windows AS (
            SELECT DISTINCT ticker, (
                SELECT date FROM stock_history n
                WHERE n.ticker = wanted.ticker AND n.close IS NOT NULL
                ORDER BY date DESC LIMIT 1 OFFSET ?
            ) AS first_date
            FROM wanted
        )
        SELECT h.ticker, h.date, h.close
        FROM windows w JOIN stock_history h
          ON h.ticker = w.ticker AND h.date >= COALESCE(w.first_date, '')
        WHERE h.close IS NOT NULL
        ORDER BY h.date ASC
    """
    try:
        cursor = conn.cursor()
        rows = cursor.execute(query, list(tickers) + [days - 1]).fetchall()
        
        # Group by ticker
        grouped = {}
        for row in rows:
            ticker = row["ticker"]
            if ticker not in grouped:
                grouped[ticker] = []
            date_val = row["date"]
            if hasattr(date_val, "strftime"):
                date_str = date_val.strftime("%Y-%m-%d")
            else:
                date_str = str(date_val)[:10]
            grouped[ticker].append({
                "date": date_str,
                "close": round(safe_float(row["close"]), 2)
            })
            
        return grouped
    finally:
        conn.close()


if __name__ == "__main__":
    ensure_db_initialized()
