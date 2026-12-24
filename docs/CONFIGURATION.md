# Configuration Guide - Sniper V4.1

This document outlines the available configuration variables and how to tune the system's performance and scoring behavior.

## Environment Variables

Configuration is managed in `core/config.py`. You can override these defaults by setting environment variables in your OS. The app does not load a `.env` file by itself, see [Environment Setup](guides/environment-setup.md#loading-env-in-development).

### Core Database & System

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_PATH` | `storage.db` | Path to the SQLite database file. |
| `DB_TIMEOUT` | `30.0` | Timeout in seconds for DB locks. |
| `CONCURRENCY_WORKERS` | `5` | Number of parallel threads for data synchronization. |
| `CACHE_DURATION` | `3600` | How long the list of all stocks stays in memory (seconds). Nothing else uses it. |
| `LOG_LEVEL` | `INFO` | Logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |

### Error Alerts

| Variable | Default | Description |
|----------|---------|-------------|
| `ALERT_WEBHOOK_URL` | unset (no alerts) | Every logged `ERROR` or `CRITICAL` is posted here as `{"text": "..."}`, the format of Slack incoming webhooks. For Discord, append `/slack` to the webhook URL. |

Only the message is sent; the traceback stays in `logs/app.log`. After 10 alerts in a minute the rest is
counted and the number sent along, because a sync without a network logs one error per stock. A webhook
that does not answer is ignored and does not slow requests down. The URL is a secret: anybody who has it
can post to your channel.

### Deployment Behind a Reverse Proxy

| Variable | Default | Description |
|----------|---------|-------------|
| `TRUSTED_PROXY_COUNT` | `0` | How many reverse proxies **of yours** sit in front of the app. |

The rate limiter has to decide who a request belongs to. `0` means the app is reached directly and
it uses the connecting address — the only value that requires trusting nothing.

**Both directions are wrong, and neither reports an error:**

- **Left at `0` behind a proxy**, every request appears to come from the proxy, so all your users
  share one rate-limit bucket and an innocent second user gets a `429`. Nothing logs a problem; the
  limiter keeps working, it just counts everyone as one person.
- **Set higher than the real number of proxies**, and the app starts reading a part of
  `X-Forwarded-For` that the **caller** wrote, so a caller can pick a new identity per request and
  never be limited at all.

Count only the proxies you control **that actually append to the header**, in the path between the
internet and the app. One such proxy is `1`; a CDN in front of it is `2`.

**Two things must be true, and the app can check neither of them:**

1. **Every proxy you counted appends the header.** Caddy and Traefik do by default. **nginx does
   not** — a plain `proxy_pass` forwards whatever the client sent and adds nothing. You need:

   ```nginx
   proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
   ```

   Count `1` without this and every caller supplies the entry the app reads.

2. **The app is only reachable through those proxies.** The shipped `docker-compose.yml` publishes
   `8000:8000` on all interfaces. If the origin stays reachable directly, a caller can skip the CDN
   and write the whole chain itself. Bind the port to localhost or firewall it to your proxy.

The app verifies the chain's **length**, never who wrote it. If the count is higher than the number
of proxies that really append, the entry read is one the caller wrote, and the caller picks its own
identity per request. That is bounded rather than prevented: at most a few thousand distinct
forwarded identities get their own counter per window, after which new ones are limited by
connecting address — so a flood degrades to the shared bucket instead of growing the limiter's
in-process key store without limit.

When the chain is shorter than declared, or the entry is not an address, the app falls back to the
connecting address and logs a warning **once** naming what it saw. The startup log states the
effective mode, so `grep "Rate limiting:" logs/app.log` answers "did my setting take?".

### AI Model Strategy

| Variable | Default | Description |
|----------|---------|-------------|
| `MODEL_PATH` | `model_sniper.pkl` | Path to the active AI model file. |
| `PRED_DAYS` | `20` | Look-ahead window for training labels (days). |
| `LABEL_MODE` | `atr` | How training labels are set: `atr` scales the barriers with each stock's volatility, `fixed` uses the percentages below. |
| `ATR_TARGET_MULT` | `3.0` | `atr` mode: Strong Buy target, in multiples of ATR(14). |
| `ATR_BUY_MULT` | `1.8` | `atr` mode: Buy target. |
| `ATR_STOP_MULT` | `1.5` | `atr` mode: stop loss. |
| `TARGET_GAIN` | `0.15` (15%) | `fixed` mode: gain that counts as Strong Buy. |
| `BUY_TARGET` | `0.10` (10%) | `fixed` mode: gain that counts as Buy. |
| `STOP_LOSS` | `0.05` (5%) | `fixed` mode: loss that ends the trade. |

These apply to the next training. A model that is already trained does not change.

### Backtest

| Variable | Default | Description |
|----------|---------|-------------|
| `BACKTEST_AI_THRESHOLD` | `0.35` | Minimum AI probability of a pick. |
| `BACKTEST_CANDIDATE_POOL` | `300` | How many stocks are drawn as candidates. |
| `BACKTEST_MIN_AVG_VOLUME` | `0` (off) | Leaves out candidates with a lower average daily volume. |

### Variables Without Effect

`USE_GPU`, `WEIGHT_TREND`, `WEIGHT_MOMENTUM` and `WEIGHT_VOLATILITY` are read by `core/config.py`, but
nothing uses them. The score weights are fixed in `core/rise_score_v2.py` (40 / 30 / 30 points), and the
models train on the CPU.

## File Locations

* **Database**: `storage.db` (Root)
* **AI Models**: `model_sniper.pkl` (active) and `model_sniper_<date>_<time>.pkl` (Root, or the directory of `MODEL_PATH`), each with a `.sha256` file; `models_history.json` next to them.
* **Logs**: `logs/app.log` (10 MB, 5 older files kept) and the console.
* **Cache**: `stock_list_cache.json`, `market_history.json` (Root).

## Tuning for Performance

* **High-Spec Machine**: Increase `CONCURRENCY_WORKERS` to 10 or 20 for faster sync.
* **Low-Spec / Raspberry Pi**: Decrease `CONCURRENCY_WORKERS` to 2 to prevent database locks.
