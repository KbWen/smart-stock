# API Contract

Base URL: `http://localhost:8000` (dev) / your production host

All responses are JSON. Errors follow the shape:
```json
{ "status": "error", "message": "..." }
```

A `500` and a `503` also carry `"path": "/api/..."`. A `503` has the message `"Database unavailable"`: the
database could not be read, which says nothing about whether the requested stock exists. When a parameter
has the wrong type or is out of range, the `422` carries a list instead of a message:

```json
{ "status": "error", "detail": [ { "loc": ["query", "days"], "msg": "...", "type": "..." } ] }
```

A `429` carries `{ "error": "Rate limit exceeded: ..." }`.

**`null` means "not known".** An indicator, score or probability that was never stored or cannot be computed is
`null`, not a neutral default such as an RSI of 50. The exceptions are described at `GET /api/market_status` and
`GET /api/v4/meta`.

**Header for requests that write or are expensive:** `X-Requested-With: XMLHttpRequest`. Without it the
endpoints that name it answer `403`.

**Percentages.** `ai_prob` of the candidates and `ai_probability` of `/api/v4/stock/{ticker}` are percent
(0–100). `ai_prob` of `/api/v4/meta` and `ai_probability` of `/api/top_picks`, `/api/smart_scan` and
`/api/stock/{ticker}` are fractions (0–1).

---

## System

### `GET /`
Serve frontend `index.html`. Falls back through 4 candidate paths.

### `GET /api/health`
Returns the system health.

**Response:**
```json
{
  "status": "ok",
  "timestamp": "2026-03-19T08:00:00.123456",
  "db": "connected",
  "model_version": "v4.20260319_0800",
  "concurrency_workers": 5
}
```

When the database cannot be opened, `status` is `"error"` and `db` is `"disconnected"`; the code stays `200`.
`model_version` is `"unknown"` when no model is trained. The time of the last sync is in
`GET /api/sync/status`.

### `GET /api/init`
Consolidated startup payload (market + top picks + models + sync status). Use this to avoid waterfall fetches.

**Response:**
```json
{
  "market": { ... },
  "top_picks": [ ... ],
  "models": [ ... ],
  "sync": { ... },
  "perf_ms": 120
}
```

---

## Market

### `GET /api/market_status`
Current market status (breadth, model version, model health) and its history.

**Response:**
```json
{
  "bull_ratio": 62.0,
  "market_temp": 48.3,
  "ai_sentiment": 31.5,
  "breadth_level": "BULLISH",
  "total_stocks": 1075,
  "price_date": "2026-03-19",
  "model_version": "v4.20260319_0800",
  "model_health": { "status": "degraded", "reason": "below_baseline", "version": "v4.20260319_0800", "message": "..." },
  "history": [ { "timestamp": "2026-03-19", "bull_ratio": 62.0, "market_temp": 48.3, "ai_sentiment": 31.5 } ]
}
```

`ai_sentiment` is the average AI probability in percent, `null` when no stock has one. `price_date` is the
date of the last stored daily bar (`"YYYY-MM-DD"`), `null` without prices. It is not the time at which the
scores were calculated. Without any stored score `breadth_level` is `UNKNOWN`, and `bull_ratio`, `market_temp` and
`total_stocks` are `0`.

`breadth_level` is a stable machine token — `BULLISH` (`bull_ratio > 60`), `BEARISH`
(`< 30`), `NEUTRAL`, or `UNKNOWN` when there is no data. It is **market breadth**: the share
of tracked tickers whose trend score exceeds 20, and nothing else — no volatility, index level,
drawdown or correlation. Display labels live in the frontend (`src/lib/breadth.ts`).

> Renamed from `risk_level` on 2026-09-02. The old field carried display strings
> (`"LOW RISK (BULL)"` / `"HIGH RISK (BEAR)"`) that claimed a risk assessment the computation does
> not perform. No compatibility alias is kept — see `docs/specs/docs-reality-alignment.md`.

---

### `GET /api/transparency`
What the system actually knows: data coverage, and the active model's evaluation.

**Rate limit:** 10 req/min per IP. Cached for 60 seconds.

**Response:** `data` carries history coverage and the date range. `model` carries `status`
(`ok` | `degraded` | `unavailable`), `reason` (a machine token for *why* — `zero_power`,
`below_baseline`, `contaminated_metrics`, `no_baseline`, `metrics_not_for_this_version`,
`not_trained`, `no_metrics`, `ok`), a user-facing zh-TW `message`, `version`, `trained_at`,
`samples`, `test_samples`, `train_class_distribution`, `test_class_distribution`,
`oos_metrics_scope`, `embargo`, and `oos_metrics`.

`oos_metrics` includes `lift_strong` / `lift_buy` — precision divided by that class's **test-split**
base rate. **1.0 means no better than guessing at the class prevalence**; `null` when the class is
absent from the test split. Read precision through the lift, never on its own.

`oos_metrics_scope: "split_model"` records that the metrics describe the 80/20-split ensemble, while
the artifact named by `version` is a full-data refit. An **absent** `embargo` key means the entry
predates 2026-09-02, when the train/test embargo was measured in pooled rows and separated the two
sides by 0 trading days — those metrics were never out-of-sample.

> Renamed on 2026-09-02: the single `class_distribution` field became
> `train_class_distribution` + `test_class_distribution`. No compatibility alias; see
> `docs/specs/oos-metric-attribution-and-lift.md`.

---

## Stocks

### `GET /api/stocks`
List all TW stocks, optionally filtered by query.

| Param | Type | Required | Description |
|-------|------|----------|-------------|
| `q` | string | No | Filter by code or name (case-insensitive) |

**Response:** Array of `{ code, name }` objects (max 50 unfiltered, 20 filtered).

---

### `GET /api/search`
Search by a part of the code or the name, in the stored stocks and the market list. `%` and `_` are ordinary
characters.

| Param | Type | Required | Description |
|-------|------|----------|-------------|
| `q` | string | Yes | Search term (min 1 char) |

**Response:** Array of `{ ticker, name }`.

---

### `GET /api/top_picks`
Top-scoring stocks ranked by composite score or AI probability.

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `sort` | `score` \| `ai` | `score` | Sort order |
| `version` | string | `latest` | Model version tag |

**Response:** Array (max 50) of
`{ ticker, name, ai_probability, model_version, last_sync, heuristic_target_price, heuristic_stop_price, score }`,
where `score` holds `total_score`, `trend_score`, `momentum_score`, `volatility_score`, `last_price` and
`change_percent`. `ai_probability` is `null` when there is no prediction. The two `heuristic_*` prices are a
fixed +15% / −5% band around the last price and do not come from the model.

---

### `GET /api/stock/{ticker}`
Legacy stock detail with a price history and an English analysis. The dashboard uses
`GET /api/v4/stock/{ticker}`; the four scores of both are the same.

| Path Param | Validation |
|-----------|-----------|
| `ticker` | `^[A-Z0-9.\^\-]{1,15}$` |

**Response:** `ticker`, `last_price`, `change_percent`, `updated_at`, `ai_probability`,
`ai_unavailable_reason` (as below), `heuristic_target_price`, `heuristic_stop_price`, `history` (last 30 bars:
`date`, `close`, `volume`) and `score` with `total_score`, `trend_score`, `momentum_score`, `volatility_score`,
`last_price`, `change_percent`, `analysis` (`trend`, `momentum`, `setup`) and `ai_details`.

---

### `GET /api/stock/{ticker}/verify`
Download the current price and compare it with the stored one.

| Query Param | Type | Default | Description |
|------------|------|---------|-------------|
| `refresh_db` | bool | `false` | Also write the downloaded price and change into the stored score |

**Required header with `refresh_db=true`:** `X-Requested-With: XMLHttpRequest`

**Response:** `ticker`, `within_tolerance`, `tolerance_percent` (0.5), `database`, `realtime` and `diff`. `404`
when no score is stored or nothing could be downloaded.

---

### `POST /api/smart_scan`
Check the 100 best-scored stocks against a list of conditions.

**Required header:** `X-Requested-With: XMLHttpRequest`

**Request body:** a JSON array with any of these names, for example `["high_ai", "kd_gold"]`:

| Name | Kind | Holds when |
|------|------|------------|
| `high_ai` | filter | the AI probability is at least 60% |
| `vol_surge` | filter | the volume is at least 1.5 times its 20-day average |
| `kd_gold` | signal | K crossed above D on the last day, with K below 80 |
| `macd_bull` | signal | MACD crossed above its signal line on the last day |
| `sma_cross` | signal | the 20-day average crossed above the 60-day average on the last day |

A stock matches when every given filter holds and, if signals are given, at least one of them. Any other name
is a `422` whose message lists the allowed ones. An empty array returns all of the 100 that have at least 60 bars.

**Response:** Array of `{ ticker, name, ai_probability, model_version, last_sync, score, price,
heuristic_target_price, heuristic_stop_price, matches }`.

**Rate limit:** None

---

### `GET /api/backtest`
Run time-machine simulation over past N days.

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `days` | int | `30` | Look-back window in trading days (1–365; a run needs at least 2) |
| `version` | string | `latest` | Model version. A named version is used itself or the run fails with `no_model`; no other model takes its place |
| `commission_rate` | float | `0.001425` | Per-side commission (0–0.05) |
| `tax_rate` | float | `0.003` | Sell-side transaction tax (0–0.05) |
| `slippage_rate` | float | `0.001` | Per-side slippage (0–0.05) |
| `target_gain` | float | `0.15` | Stop-profit target (0.01–0.50) |
| `stop_loss` | float | `0.05` | Stop-loss threshold (0.01–0.50) |
| `holding_days` | int | `20` | Max holding window (1–90) |

**Rate limit:** 20 req/min per IP

**Candidates:** a fixed random sample of up to 300 stocks (`BACKTEST_CANDIDATE_POOL`) from those with stored
prices. The same database gives the same sample.

**A run that has no result** is a `200` without `summary` and `top_picks`:

```json
{
  "error": "還沒有可用的 AI 模型，回測需要它來挑選股票。請先執行 python backend/train_ai.py 訓練模型。",
  "error_code": "no_model"
}
```

`error` is written for the user. `error_code` is one of:

| `error_code` | Meaning |
|---|---|
| `no_model` | no trained model, or the file of the named version is missing or cannot be loaded |
| `no_stocks` | no stock has stored prices |
| `no_data` | the stored history is too short for the look-back window |
| `no_picks` | no candidate reached the AI threshold, or the model could not score any of them |
| `bad_parameters` | fewer than 2 days, or a malformed version |

When the candidates were looked at, the reply also has `simulated_date`, `candidates_considered` and the
`excluded_*` counts below.

**Response:** `summary` includes `avg_return`, `avg_net_return` (after friction),
`win_rate`, `net_win_rate`, `sniper_hit_rate`, `sniper_hits`, `sniper_stops`,
`profit_factor` and `net_profit_factor` (**`null` when there are no losing trades**).
Top-level alongside `summary`: `days_ago`, `model_version`, `simulated_date` (the run's single entry
date — every pick is anchored to it), `candidates_considered` (the size of the sample),
`candidate_pool_size` (how many of them passed the AI threshold), `excluded_no_data_at_as_of`, `excluded_no_price_rows` and
`excluded_unscorable` (candidates dropped, so a thin cross-section is visible rather than inferred;
`excluded_unscorable` counts stocks the model refused to score because a feature could not be
computed from that window — booking them under the AI threshold would have called a refusal "the
model said 0%"), and `model_temporal_scope`
(`in_sample` | `as_of_model`). **`in_sample` means the model scoring the run was trained
over the window it scored** — the numbers measure recall over data it has already seen, not
predictive skill. It fails toward `in_sample` when the model's training date cannot be determined.

`summary.holding_days` and `summary.exit_date_actual` are **`null` unless every pick agrees** — they
used to be read off `top_picks[0]` and presented as the whole run's.

`sharpe_ratio` (unannualized single-period mean ÷ stddev of net returns — not a
conventional annualized Sharpe; **`null` when that stddev is undefined or exactly zero**,
i.e. a single pick, or every settled trade landing on the same barrier),
`avg_max_drawdown`, `worst_drawdown`; plus `top_picks[]`: `ticker`, `name`, `entry_date`, `entry_price`,
`current_price`, `ai_prob_at_entry` (0–1), `rise_score_at_entry` (`null` when it could not be computed),
`actual_return`, `net_return`, `sniper_result` (`HIT` | `STOP` | `PENDING`), `max_gain`, `max_drawdown`,
`holding_days` and `exit_date`.

---

## Strategies

A strategy is a named set of backtest parameters.

```json
{
  "id": 1,
  "name": "Tight",
  "params": {
    "target_gain": 0.08, "stop_loss": 0.04, "holding_days": 10,
    "commission_rate": 0.001425, "tax_rate": 0.003, "slippage_rate": 0.001, "days_ago": 30
  },
  "notes": "窄幅停利停損，快進快出",
  "created_at": "2026-03-19T08:00:00+00:00",
  "updated_at": "2026-03-19T08:00:00+00:00"
}
```

All seven parameters are required and have the ranges of `GET /api/backtest` (`days_ago` is its `days`).
Unknown fields are a `422`. An `id` is a whole number up to 9223372036854775807; a larger one is a `422`.

**Rate limit:** 30 req/min per IP, `compare` 5 req/min per IP. **Required header** for `POST`, `PUT` and `DELETE`:
`X-Requested-With: XMLHttpRequest`

| Endpoint | Body | Response |
|---|---|---|
| `GET /api/strategies` | — | Array of strategies |
| `POST /api/strategies` | `name`, `params`, optional `notes` | The new strategy; `409` when the name exists |
| `PUT /api/strategies/{id}` | any of `name`, `params` (complete), `notes` | The changed strategy; `404`, `409` |
| `DELETE /api/strategies/{id}` | — | `{ "ok": true }`; `404` |

### `GET /api/strategies/compare`
Run the backtest of up to 4 strategies, one after the other, with the active model.

| Param | Type | Required | Validation |
|-------|------|----------|-----------|
| `ids` | string | Yes | Comma-separated ids, each once. Max 4 |

**Response:**
```json
{
  "context": { "sample_size": 1075, "date_range": { "start": "2024-03-19", "end": "2026-03-19" } },
  "results": [
    { "id": 1, "name": "Tight", "summary": { "...": "as in /api/backtest" }, "model_temporal_scope": "in_sample", "simulated_date": "2026-02-02" },
    { "id": 2, "name": "Balanced", "summary": null, "error": "...", "error_code": "no_picks", "simulated_date": "2026-02-02" }
  ]
}
```

`context` is `null` without stored prices. A strategy whose backtest has no result has `summary: null` with the
`error` and `error_code` of `GET /api/backtest`. When its backtest crashed or took more than 30 seconds, `error`
is the fixed text `"backtest failed for this strategy"` and `error_code` is `null`. The other strategies are
returned all the same. `404` when an id does not exist.

---

## V4 Sniper API

### `GET /api/v4/sniper/candidates`
Primary endpoint: returns ranked stock candidates with scores and AI probability.

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `limit` | int | `50` | Max results (1–500) |
| `sort` | `score` \| `ai` | `score` | Sort order |
| `version` | string | — | Model version whose scores are listed, such as `v4.20260319_0800`. `latest`, an empty value and no value mean the same. A malformed version is a `422`; one without stored scores gives an empty list |

**Rate limit:** 60 req/min per IP

**Response:** a plain array.
```json
[
  {
    "ticker": "2330",
    "name": "台積電",
    "price": 1000.0,
    "change_percent": 1.2,
    "rise_score": 87.5,
    "ai_prob": 74.0,
    "trend": 40.0,
    "momentum": 30.0,
    "volatility": 17.5,
    "rsi_14": 58.3,
    "macd_diff": 2.1,
    "volume_ratio": 1.3,
    "signals": { "squeeze": false, "golden_cross": true, "volume_spike": false },
    "updated_at": "2026-03-19 08:00:00.123456"
  }
]
```

`rsi_14`, `macd_diff` and `volume_ratio` are `null` when that indicator is not stored. `signals` is `null` when
the stock has no stored indicators at all: `false` would say that they were looked at. `volume_spike` means a
volume of more than 1.5 times the 20-day average. `golden_cross` is true on every day with K above D and K below
80, which is a state and not a crossing. `name` is `null` when the market list could not be loaded.

`ai_prob` is **nullable** on every candidate. It is `null` when no probability exists for that
stock — no model, or a feature the model needs that could not be computed from the loaded window
(shorter than `MIN_FEATURE_ROWS`, 250 rows). It is never a fake `0.0`, which would be
indistinguishable from a genuinely low probability. Unlike the detail endpoint, the candidate list
carries **no** `ai_unavailable_reason`: it reads a stored scalar from the `scores` table, which has
nowhere to record one.


---

### `GET /api/v4/stock/{ticker}`
V4 stock detail: scores, indicators, signals.

| Path Param | Validation |
|-----------|-----------|
| `ticker` | `^[A-Z0-9.\^\-]{1,15}$` |

**Response:**
```json
{
  "ticker": "2330",
  "name": "台積電",
  "price": 1000.0,
  "updated_at": "2026-03-19T08:00:00",
  "rise_score_breakdown": {
    "total": 87.5,
    "trend": 40.0,
    "momentum": 30.0,
    "volatility": 17.5
  },
  "score_unavailable_reason": null,
  "ai_probability": 74.0,
  "ai_unavailable_reason": null,
  "analyst_summary": "強勢多頭：股價站穩 SMA20 與 SMA60 之上。 動能：RSI 位於多方區間（40–70）。",
  "signals": {
    "squeeze": false,
    "golden_cross": true,
    "volume_spike": false
  },
  "model_health": { "status": "ok", "reason": "ok", "version": "v4.20260319_0800", "message": "" }
}
```

A stored score that is less than 6 hours old is returned as it is; otherwise the scores are computed from the
stored prices. A score that could not be computed is `null`; `total` is `null` when one of its parts is, and
`score_unavailable_reason` then says why: `"no_price_movement"` (the price stood still, so RSI, KD or the
Bollinger bands have no value), `"insufficient_history"` (fewer than 20 stored days) or `null` (another cause). `analyst_summary` is Chinese text with one sentence
per indicator; it says nothing about an indicator that is missing. `model_health` has the fields described at
`GET /api/transparency`.

`ai_probability` is `null` whenever no prediction was made — never a fake `0.0`, which would be
indistinguishable from a genuinely low probability.

`ai_unavailable_reason` says **why**, when the cause can be attributed to this stock's data:

```
"insufficient_history" | null
```

`insufficient_history` means the price history is shorter than the longest indicator window the
feature set needs (`MIN_FEATURE_ROWS`, 250 rows = the 240-period SMA plus its 10-row slope), so at
least one model input could not be computed. The model is **not** given a substitute value; it is
not consulted at all. The technical scores are unaffected and still returned.

The reason is `null` when `ai_probability` is present, when the cause is the model rather than the
data (no model trained, load failure — `model_health` reports those and this field must not
relabel them as a data problem), and when `/api/v4/stock/{ticker}` returns a stored score, because the stored
row does not record the cause.


---

### `GET /api/v4/stock/{ticker}/sparkline`
Lightweight close-only history for sparklines (last 30 bars). No indicator calculations. Cached for 60 seconds.

| Path Param | Validation |
|-----------|-----------|
| `ticker` | `^[A-Z0-9.\^\-]{1,15}$` |

**Response:**
```json
[
  {
    "date": "2026-05-15",
    "close": 1000.0
  }
]
```

---

### `GET /api/v4/stock/{ticker}/history`
Closes and signals of the last 90 bars for detail page charting. Cached for 60 seconds.

| Path Param | Validation |
|-----------|-----------|
| `ticker` | `^[A-Z0-9.\^\-]{1,15}$` |

**Response:**
```json
[
  {
    "date": "2026-05-15",
    "close": 1000.0,
    "is_squeeze": false,
    "golden_cross": true,
    "volume_spike": false
  }
]
```

---

### `GET /api/v4/stock/{ticker}/key-levels`
Where the last stored close stands: moving averages, ranges, nearest levels, usual daily move, returns and
volume. Computed from the stored daily bars only: no network request, no model. Cached for 60 seconds.
Rules: `docs/specs/key-levels.md`.

| Path Param | Validation |
|-----------|-----------|
| `ticker` | `^[A-Z0-9.\^\-]{1,15}$` |

**Response:** (one entry of each list shown)
```json
{
  "ticker": "2330",
  "as_of": "2026-06-18",
  "close": 1008.0,
  "bars": 360,
  "moving_averages": [{ "window": 20, "value": 985.0, "distance_pct": 2.335 }],
  "ranges": [{ "window": 60, "high": 1050.0, "high_date": "2026-05-28", "low": 902.0,
               "low_date": "2026-04-09", "position_pct": 71.6216 }],
  "nearest_above": { "kind": "high", "window": 60, "price": 1050.0, "distance_pct": 4.1667 },
  "nearest_below": { "kind": "ma", "window": 20, "price": 985.0, "distance_pct": -2.2817 },
  "daily_move": { "window": 14, "atr": 21.5, "atr_pct": 2.1329 },
  "returns": [{ "days": 5, "pct": 1.2 }],
  "volume": { "last": 31250000, "avg_20": 24100000.0, "ratio": 1.2966804979253113 }
}
```

- `moving_averages` and `ranges` always hold the windows 20, 60 and 240, `returns` the days 5, 20 and 60.
  A value that the stored history cannot support is `null`: a window needs that many bars, a return one
  bar more than its days, `daily_move` 14 bars and `volume` 20. `bars` is the number of stored bars used;
  days without a usable high, low or close do not count.
- Prices are rounded to two decimals, percents to four. Percents are numbers such as `3.2`, not `0.032`.
- In `moving_averages`, `distance_pct` is the distance of the close from the average; in `nearest_above`
  and `nearest_below` it is the distance of the level from the close.
- `nearest_above` and `nearest_below` are `{ "kind": "ma" | "high" | "low", ... }`, or `null` when no level
  lies on that side or the history is too short for any. A level equal to the close is on neither side.
- `position_pct` is `null` when the high equals the low.
- `volume.ratio` is the unrounded `rel_vol` behind the volume-spike signal, which fires above `1.5`.
  `volume` is `null` as well when the volume of the last day is unknown or the 20-day average is zero.

**Errors:** `404` when no prices are stored for the ticker (the endpoint does not fetch them), `422` for an
invalid ticker.

---

### `GET /api/v4/meta`
Bulk meta payload for multiple tickers.

| Param | Type | Required | Validation |
|-------|------|----------|-----------|
| `tickers` | string | Yes | Comma-separated. Max 100. Each: `^[A-Z0-9.\^\-]{1,15}$` |

**Rate limit:** 30 req/min per IP

**Response:**
```json
{
  "data": {
    "2330": {
      "total_score": 87.5,
      "trend_score": 40.0,
      "momentum_score": 30.0,
      "volatility_score": 17.5,
      "last_price": 1000.0,
      "change_percent": 1.2,
      "ai_prob": 0.74,
      "signals": {
        "squeeze": false,
        "golden_cross": true,
        "volume_spike": false,
        "rsi": 58.3,
        "macd_diff": 2.1,
        "rel_vol": 1.3
      },
      "updated_at": "2026-03-19T08:00:00",
      "model_version": "v4.20260319_0800",
      "name": "台積電",
      "sparkline": [ { "date": "2026-03-18", "close": 988.0 }, { "date": "2026-03-19", "close": 1000.0 } ]
    }
  }
}
```

The keys of `data` are the tickers as they were asked for. `sparkline` holds the last 30 bars, whatever their
dates.

- A stock with a stored score but no indicators: `rsi`, `macd_diff` and `rel_vol` are `null` and the three signals
  are `false`.
- A stock with indicators but no stored score: the four scores, `last_price` and `change_percent` are `null`.
- **A ticker with neither** gets zeros, an `rsi` of 50 and a `rel_vol` of 1 (`docs/specs/meta-service-tests.md`
  AC3). They are not values of this stock. `updated_at: null` identifies such an entry.

---

## Models

### `GET /api/models`
List all trained model versions with metrics.

**Response:**
```json
[
  {
    "version": "v4.20260319_0800",
    "timestamp": "20260319_0800",
    "samples": 12000,
    "oos_metrics": { "accuracy": 0.821, "precision_strong": 0.76 },
    "backtest_30d": { "profit_factor": 2.1, "win_rate": 0.667 }
  }
]
```

A metric that is not a finite number is `null`.

---

## Sync

### `GET /api/sync/status`
Current sync job status.

**Response:**
```json
{
  "is_syncing": false,
  "total": 1075,
  "current": 1075,
  "failed_count": 12,
  "current_ticker": "",
  "last_updated": "2026-03-19T15:10:00",
  "last_result": "partial",
  "sync_epoch": 4
}
```

`last_result` says how the last sync ended: `"ok"`, `"partial"` (some stocks failed), `"failed"` (nothing was
updated), or `null` before the first one. `failed_count` keeps its value after the sync ends. `last_updated` is the
time of the last sync that saved something.

### `POST /api/sync`
Trigger a background data sync (non-blocking). Rate limit: 5 req/min per IP.

**Required header:** `X-Requested-With: XMLHttpRequest`

| Query Param | Type | Default | Description |
|------------|------|---------|-------------|
| `limit` | int | all | Sync only the first `limit` stocks (1 or more, otherwise `422`) |

**Response:** `{ "message": "Sync started in background" }`, or `{ "message": "Sync already in progress" }`.

---

## HTTP Status Codes

| Code | Meaning |
|------|---------|
| 200 | Success |
| 403 | Forbidden (missing required header) |
| 404 | Not found |
| 409 | A strategy with this name already exists |
| 422 | Validation error (invalid ticker, out-of-range param) |
| 429 | Rate limit exceeded |
| 500 | Internal server error (details logged server-side, not returned) |
| 503 | Database unavailable |
