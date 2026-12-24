from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Lock
from typing import Any, Callable, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request

from backend.limiter import limiter
from core import config
from core.ai import get_model_version, predict_prob
from core.data import (
    fetch_stock_data,
    get_all_tw_stocks,
    get_price_fetch_time,
    load_indicators_from_db,
    save_indicators_to_db,
    save_score_to_db,
)
from core.logger import setup_logger

router = APIRouter()
logger = setup_logger("backend.sync")

sync_status = {
    "is_syncing": False,
    "total": 0,
    "current": 0,
    "failed_count": 0,
    "current_ticker": "",
    # Time of the last sync that saved something, and how the last sync ended ("ok", "partial"
    # or "failed"; None before the first one).
    "last_updated": None,
    "last_result": None,
    "sync_epoch": 0,
}
sync_status_lock = Lock()

_cache_clearers: list[Callable[[], None]] = []
_cache_clearers_lock = Lock()


def register_cache_clearer(clearer: Callable[[], None]) -> None:
    with _cache_clearers_lock:
        if clearer not in _cache_clearers:
            _cache_clearers.append(clearer)


def _run_cache_clearers() -> None:
    with _cache_clearers_lock:
        clearers = list(_cache_clearers)
    for clearer in clearers:
        try:
            clearer()
        except Exception:
            logger.exception("Failed to clear registered API cache")


def get_sync_status_snapshot() -> dict[str, Any]:
    with sync_status_lock:
        return dict(sync_status)


def _sync_status_update(**kwargs) -> None:
    with sync_status_lock:
        sync_status.update(kwargs)


def _sync_status_increment_current(failed: bool = False) -> None:
    with sync_status_lock:
        sync_status["current"] += 1
        if failed:
            sync_status["failed_count"] += 1


def _try_start_sync() -> bool:
    with sync_status_lock:
        if sync_status["is_syncing"]:
            return False
        sync_status.update(is_syncing=True, total=0, current=0, failed_count=0, current_ticker="")
        return True


def _mark_sync_completed(result: str = "ok", saved: bool = True) -> None:
    with sync_status_lock:
        sync_status["is_syncing"] = False
        sync_status["last_result"] = result
        if saved:
            sync_status["last_updated"] = datetime.now().isoformat(timespec="seconds")
        sync_status["sync_epoch"] += 1


def _indicators_are_fresh(ticker: str, cached: Optional[dict[str, Any]], model_version: str) -> bool:
    """Saved in the last 6 hours, by this model version, and from the bars that are stored now."""
    if not cached or cached.get("model_version") != model_version:
        return False
    try:
        updated_at = datetime.fromisoformat(str(cached.get("updated_at")).replace("Z", "+00:00"))
    except ValueError:
        return False
    updated_at = updated_at.astimezone()  # stored without a zone: local time
    if (datetime.now().astimezone() - updated_at).total_seconds() >= 21600:
        return False
    fetched_at = get_price_fetch_time(ticker)
    return fetched_at is not None and updated_at >= fetched_at


def run_sync_task(limit: Optional[int] = None) -> Optional[str]:
    """Sync all stocks. Returns "ok", "partial" or "failed"; None when a sync is already running."""
    if not _try_start_sync():
        logger.warning("Sync task triggered but already running.")
        return None

    logger.info("Starting background sync task...")
    result = "failed"
    saved = False

    try:
        all_stocks = get_all_tw_stocks()
        if limit is not None and limit > 0:
            all_stocks = all_stocks[:limit]
            logger.info("Dev limit applied: only syncing the first %s stocks.", limit)
        _sync_status_update(total=len(all_stocks))

        if not all_stocks:
            logger.error("No stock list: nothing to sync.")
            return result

        def process_stock(stock: dict[str, Any]) -> str:
            ticker = stock["code"]
            name = stock["name"]

            _sync_status_update(current_ticker=f"{ticker} {name}")

            try:
                cached = load_indicators_from_db(ticker)
                current_model_version = get_model_version()

                # First the prices (from the database when they are current): whether the saved
                # indicators are still good depends on them.
                df = fetch_stock_data(ticker, days=730, force_download=False)
                if len(df) >= 60 and _indicators_are_fresh(ticker, cached, current_model_version):
                    _sync_status_increment_current()
                    return "fresh"

                if not df.empty and len(df) >= 60:
                    from core.indicators_v2 import compute_v4_indicators
                    from core.rise_score_v2 import calculate_rise_score_v2

                    df = compute_v4_indicators(df)
                    df = calculate_rise_score_v2(df)
                    last_row = df.iloc[-1]
                    prev_close = float(df.iloc[-2].get("close", 0) or 0) if len(df) > 1 else 0
                    last_close = float(last_row.get("close", 0) or 0)
                    change_percent = ((last_close - prev_close) / prev_close * 100) if prev_close else 0

                    score = {
                        "total_score": last_row.get("total_score_v2", 0),
                        "trend_score": last_row.get("trend_score_v2", 0),
                        "momentum_score": last_row.get("momentum_score_v2", 0),
                        "volatility_score": last_row.get("volatility_score_v2", 0),
                        "last_price": last_close,
                        "change_percent": change_percent,
                    }

                    ai_result = predict_prob(df)
                    ai_prob = None  # None = prediction unavailable (stored as NULL, not a fake 0.0)
                    if isinstance(ai_result, dict):
                        ai_prob = ai_result.get("prob")
                        score["ai_details"] = ai_result.get("details", {})
                    elif ai_result is not None:
                        ai_prob = float(ai_result)

                    save_score_to_db(ticker, score, ai_prob, model_version=current_model_version)
                    save_indicators_to_db(ticker, df, model_version=current_model_version)
                else:
                    logger.warning("Sync: %s has %s daily bars, 60 are needed.", ticker, len(df))
                    _sync_status_increment_current(failed=True)
                    return "failed"

            except Exception:
                logger.exception("Sync error for %s", ticker)
                _sync_status_increment_current(failed=True)
                return "failed"

            _sync_status_increment_current()
            return "saved"

        num_workers = min(config.CONCURRENCY_WORKERS, len(all_stocks))
        logger.info("Syncing %s stocks with %s workers.", len(all_stocks), num_workers)
        with ThreadPoolExecutor(max_workers=num_workers) as executor:
            outcomes = list(executor.map(process_stock, all_stocks))

        saved = "saved" in outcomes
        failed = outcomes.count("failed")
        if failed < len(outcomes):
            result = "partial" if failed else "ok"
        logger.info("Sync task finished: %s (%s of %s stocks failed).", result, failed, len(outcomes))

    except Exception:
        logger.exception("Fatal error in run_sync_task")
    finally:
        if result != "failed":
            try:
                from core.market import get_market_status, save_market_history
                status = get_market_status()
                if status.get("bull_ratio") is not None:
                    save_market_history(status)
            except Exception:
                logger.exception("Failed to save market history during sync")
        _run_cache_clearers()
        _mark_sync_completed(result, saved)
    return result


@router.post("/api/sync")
@limiter.limit("5/minute")
def trigger_sync(
    request: Request, background_tasks: BackgroundTasks, limit: Optional[int] = Query(None, ge=1)
):
    # The same light CSRF defense as POST /api/smart_scan.
    if request.headers.get("X-Requested-With") != "XMLHttpRequest":
        raise HTTPException(status_code=403, detail="Missing X-Requested-With header")
    current_status = get_sync_status_snapshot()
    if current_status["is_syncing"]:
        return {"message": "Sync already in progress"}

    background_tasks.add_task(run_sync_task, limit)
    return {"message": "Sync started in background"}


@router.get("/api/sync/status")
def get_sync_status():
    return get_sync_status_snapshot()
