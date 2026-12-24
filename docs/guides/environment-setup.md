# Environment Setup Guide

This guide explains how to configure Smart Stock Selector for local development and production.

## Quick Start

```bash
cp .env.example .env
# Edit .env — uncomment and set any values you want to override
```

The app reads all configuration from environment variables at startup. Every variable has a sane default, so `.env` is optional for local development.

## Variable Reference

### Database

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_PATH` | `<repo>/storage.db` | Absolute path to SQLite database |
| `DB_TIMEOUT` | `30.0` | SQLite busy-wait timeout (seconds) |

### AI Model

| Variable | Default | Description |
|----------|---------|-------------|
| `MODEL_PATH` | `<repo>/model_sniper.pkl` | Active model file path |
| `PRED_DAYS` | `20` | Look-ahead window for labels (trading days) |
| `LABEL_MODE` | `atr` | Training labels: `atr` (barriers scaled by volatility) or `fixed` |
| `ATR_TARGET_MULT` / `ATR_BUY_MULT` / `ATR_STOP_MULT` | `3.0` / `1.8` / `1.5` | Barriers of the `atr` mode, in multiples of ATR(14) |
| `TARGET_GAIN` | `0.15` | `fixed` mode: Strong Buy target (+15%) |
| `STOP_LOSS` | `0.05` | `fixed` mode: stop loss (-5%) |
| `BUY_TARGET` | `0.10` | `fixed` mode: Buy target (+10%) |
| `MODEL_SIGNING_KEY` | unset | Signs and verifies model files, see [Model Signing](model-signing.md) |

### Backtest / Strategy

| Variable | Default | Description |
|----------|---------|-------------|
| `BACKTEST_AI_THRESHOLD` | `0.35` | Min AI probability to count as a buy signal |
| `BACKTEST_CANDIDATE_POOL` | `300` | How many stocks a backtest draws as candidates |
| `BACKTEST_MIN_AVG_VOLUME` | `0` | Leaves out candidates with a lower average daily volume (`0` = off) |
| `MIN_TRAIN_ROWS` | `260` | Min OHLCV rows required for training |
| `MIN_PREDICT_ROWS` | `120` | Min OHLCV rows required for prediction |

### Backend / System

| Variable | Default | Description |
|----------|---------|-------------|
| `CONCURRENCY_WORKERS` | `5` | Concurrent workers for scoring pipeline |
| `TRAINING_WORKERS` | `CPU_COUNT - 1` | Workers for model training |
| `CACHE_DURATION` | `3600` | How long the list of all stocks stays in memory (seconds) |
| `LOG_LEVEL` | `INFO` | Log verbosity: `DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `ALERT_WEBHOOK_URL` | unset | Posts every logged error to a Slack-compatible webhook, see [Error Alerts](../CONFIGURATION.md#error-alerts) |
| `TRUSTED_PROXY_COUNT` | `0` | Your reverse proxies in front of the app, see [Configuration](../CONFIGURATION.md#deployment-behind-a-reverse-proxy) |

### CORS

| Variable | Default | Description |
|----------|---------|-------------|
| `CORS_ORIGINS` | localhost:5173/5174/3000 | Comma-separated list of allowed frontend origins |

**Production**: always set `CORS_ORIGINS` explicitly:
```
CORS_ORIGINS=https://your-frontend.example.com
```

## Security Notes

- **Never commit `.env`** — it is in `.gitignore`
- **`MODEL_PATH`** should point to a directory with restricted write access in production
- **`CORS_ORIGINS`** wildcard (`*`) is intentionally unsupported — set explicit origins
- Model files (`.pkl`) are integrity-checked via SHA256 sidecar files (`.pkl.sha256`) — do not modify them manually

## Loading `.env` in Development

The app does **not** auto-load `.env` files. Use one of these approaches:

**Option A — export before running:**
```bash
export $(cat .env | grep -v '^#' | xargs)
python backend/main.py
```

**Option B — use `python-dotenv` (install separately):**
```bash
pip install python-dotenv
```
Then add to the top of `backend/main.py`:
```python
from dotenv import load_dotenv
load_dotenv()
```

**Option C — shell profile:**
Add `export VAR=value` lines to `~/.bashrc` or `~/.zshrc` for persistent local config.

## Production Checklist

- [ ] `DB_PATH` points to a persistent, backed-up location
- [ ] `MODEL_PATH` points to a directory with restricted write access
- [ ] `CORS_ORIGINS` set to actual frontend domain(s) — no localhost
- [ ] `LOG_LEVEL=WARNING` or `ERROR` (reduce noise)
- [ ] `.env` file has `chmod 600` permissions
- [ ] `.env` is excluded from any Docker image or deployment artifact
