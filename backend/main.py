import argparse
import os
import sqlite3
import sys

# Add parent directory to path - MUST BE FIRST for core imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from backend.limiter import describe_configuration, limiter

from backend.routes.market import router as market_router
from backend.routes.stock import router as stock_router
from backend.routes.strategies import router as strategies_router
from backend.routes.sync import run_sync_task, router as sync_router
from backend.routes.system import router as system_router
from backend.routes.transparency import router as transparency_router
from backend.repositories.strategy_repo import StrategyRepository
from core.data import DatabaseUnavailable, get_all_tw_stocks, init_db
from core.logger import setup_logger

logger = setup_logger("backend")

app = FastAPI(title="Smart Stock Selector")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.on_event("startup")
def _log_rate_limit_identity() -> None:
    """Say which identity rate limits are keyed on.

    A mis-declared TRUSTED_PROXY_COUNT produces no error in either direction -- the app can check
    the X-Forwarded-For chain's length but never who wrote it. One line at startup turns "did my
    setting take?" into a grep. See docs/specs/trusted-proxy-client-identity.md.
    """
    logger.info("Rate limiting: %s", describe_configuration())


@app.on_event("startup")
def _seed_strategy_presets() -> None:
    """Idempotent: seeds 2-3 preset strategies on first run (docs/specs/strategy-lab.md AC4)."""
    try:
        StrategyRepository().seed_presets()
    except Exception as e:
        logger.error("Strategy preset seeding failed: %s", e)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Global Error Catch: %s", exc, exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "message": "Internal server error",
            "path": request.url.path,
        },
    )


@app.exception_handler(DatabaseUnavailable)
@app.exception_handler(sqlite3.DatabaseError)
async def database_exception_handler(request: Request, exc: Exception):
    logger.error("Database unavailable: %s", exc, exc_info=exc)
    return JSONResponse(
        status_code=503,
        content={
            "status": "error",
            "message": "Database unavailable",
            "path": request.url.path,
        },
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"status": "error", "message": exc.detail},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # FastAPI's default handler echoes the raw offending input (e.g. NaN/Infinity)
    # back into the JSON error body, which crashes stdlib json.dumps (not JSON
    # compliant) and turns a clean 422 into an unhandled 500. Return a generic,
    # always-serializable structured message instead (no raw input echo).
    errors = [
        {"loc": list(e.get("loc", [])), "msg": e.get("msg", "Invalid request"), "type": e.get("type", "value_error")}
        for e in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"status": "error", "detail": errors})


# CORS allowed origins: configure via env var CORS_ORIGINS (comma-separated).
# Wildcard ("*") + allow_credentials=True is intentionally avoided — browsers
# reject this combination and it is an OWASP A05 Security Misconfiguration.
def _get_allowed_origins() -> list[str]:
    env_val = os.environ.get("CORS_ORIGINS", "").strip()
    if env_val:
        return [o.strip() for o in env_val.split(",") if o.strip()]
    return [
        "http://localhost:5174",
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5174",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "Authorization", "X-Requested-With"],
)

frontend_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")
if not os.path.exists(frontend_path):
    os.makedirs(frontend_path)

dist_assets_path = os.path.join(frontend_path, "v4", "dist", "assets")
if not os.path.exists(dist_assets_path):
    os.makedirs(dist_assets_path, exist_ok=True)
app.mount("/assets", StaticFiles(directory=dist_assets_path), name="assets")


@app.get("/")
async def read_index():
    candidates = [
        os.path.join(frontend_path, "index.html"),
        os.path.join(frontend_path, "index_legacy.html"),
        os.path.join(frontend_path, "v4", "dist", "index.html"),
        os.path.join(frontend_path, "v4", "index.html"),
    ]
    for entry in candidates:
        if os.path.exists(entry):
            return FileResponse(entry)
    raise HTTPException(status_code=404, detail="Frontend entry file not found")


app.mount("/static", StaticFiles(directory=frontend_path, html=True), name="static")

app.include_router(sync_router)
app.include_router(market_router)
app.include_router(stock_router)
app.include_router(system_router)
app.include_router(strategies_router)
app.include_router(transparency_router)


# SPA deep-link fallback (registered LAST so it never shadows API routes or the
# /assets, /static mounts). The frontend uses react-router BrowserRouter, so
# client-side paths like /backtest or /risk exist only in the browser. A hard
# refresh or direct navigation to one of them reaches the backend, which must
# return the built index.html for the SPA to boot — NOT a 404. API and asset
# paths are excluded so this catch-all can never mask them.
@app.get("/{full_path:path}")
async def spa_fallback(full_path: str):
    if full_path in ("api", "assets", "static") or full_path.startswith(
        ("api/", "assets/", "static/")
    ):
        raise HTTPException(status_code=404, detail="Not found")
    return await read_index()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sync", action="store_true", help="Run sync and exit")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of stocks to sync")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be 1 or more")

    if args.sync:
        print("Starting Sync-Only Mode...")
        if run_sync_task(limit=args.limit) not in ("ok", "partial"):
            print("Sync FAILED, see the messages above.", file=sys.stderr)
            sys.exit(1)
        print("Sync Complete.")
    else:
        try:
            init_db()
            get_all_tw_stocks()
            logger.info("Stock list cached successfully.")
        except Exception as e:
            logger.error("Failed to cache stock list: %s", e)

        import uvicorn

        uvicorn.run(app, host="0.0.0.0", port=8000)
