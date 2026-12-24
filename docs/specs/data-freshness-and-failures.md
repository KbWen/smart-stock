---
status: shipped
title: Data Freshness and Failures — Say What Could Not Be Read
created: 2026-12-24
primary_domain: api
secondary_domains: [data, frontend]
---

# Data Freshness and Failures — Say What Could Not Be Read

## Goal

The user asked (2026-12-24) to check the project for errors and for information that cannot be read.
An audit of the running app found places where missing, old or failed data is shown as an ordinary
value: a sync in which every download failed reports success, an RSI that was never stored reads 50, a
backtest that could not run shows a 0.00% return. A user cannot tell those from real results.

This spec extends `backend-failure-state-honesty.md`, `frontend-honest-data-states.md` and
`listed-otc-data-completeness.md`; their rules stay.

## Rules

Sync

1. A stock for which no source returned prices, or fewer than 60 daily bars, counts as failed in
   `failed_count`.
2. A sync in which every stock failed, that found no stock list, or that stopped on an error is a failed
   sync. `last_updated` keeps the time of the last sync that saved something, and nothing is added to
   the market history.
3. `python backend/main.py --sync` ends with exit code 1 after a failed sync, and
   `python backend/recalculate.py` when every calculation failed, so that the daily scripts stop. Errors of
   the training and the recalculation reach the log file and the alert webhook, as those of the sync do.
4. `POST /api/sync` accepts `limit` from 1 upwards; anything else is a `422`. It requires the header
   `X-Requested-With: XMLHttpRequest`, as the other writing endpoints do.
5. The dashboard shows how the sync ended and how many stocks failed until the next one starts. A
   refused start (for example `429`) is shown as well. After a sync every view on the page reloads.

Freshness

6. "Price date" is the date of the last stored daily bar. "Calculated at" is the time the scores were
   computed. The dashboard shows both by name and judges "old data" by the price date: old means that a
   newer weekday session has already closed (14:00 Taiwan time). The detail view follows the same rule.
7. A bar of the current day that was downloaded before 14:00 Taiwan time is provisional. The next fetch
   after that time downloads it again instead of taking it from the database.
8. Lists and market status show the newest complete set of scores: of the model versions whose number
   of stocks is at least 80% of the largest set, the one calculated last. The parts of a score in a list
   come from the same set as its total. The detail view calculates a stock anew when its scores are old, so
   it shows the stock's own newest calculation and its time.
9. `scripts` and jobs that save a stock's scores also save its indicators, so both describe the same day.

Values

10. An indicator without a stored row is `null` in the API and "—" or "資料不足" in the UI. It is never
    a neutral default such as RSI 50 or a volume ratio of 1.
11. The average AI probability of the market is `null` when no stock has one, never 0.
12. A daily bar without a close is not saved.
13. A database error is a `503` with the message "Database unavailable", not a "Stock not found".
14. The technical summary says only what the numbers show: it does not claim that a price is above an
    average it is below, and says nothing about an indicator that is missing.
15. The signal shown as "KD 黃金交叉" fires on every day with K above D and K below 80, which is a state
    and not a crossing. It is named "KD 偏多" with that explanation. The value behind it does not change.

Backtest and comparison

16. A backtest that cannot run returns `error` with the reason in plain Chinese and a machine token
    `error_code`: `no_model`, `no_stocks`, `no_data`, `no_picks` or `bad_parameters`. The UI shows the
    reason instead of numbers. The strategy comparison does the same per strategy.
17. The candidate pool is drawn from stocks that have stored prices, not from the whole market list.
    A model's benchmark records this pool. Benchmarks from before this rule were measured on another
    pool: rotation keeps those models and does not rank them.
18. A version that was asked for by name is the version that is used. When its file is missing, the answer
    says so; no other model takes its place. Testing an old version does not change the active one.
19. Changing the parameters starts one run after the last change, not one per step. While results do not
    match the parameters on screen, the page says so.
    A strategy that could not be saved, renamed or deleted is reported with the reason.

Stock list

20. When a source for the market list returns no rows for one of the two markets, the list is incomplete
    and is not cached. Without any list the next attempt waits 60 seconds.
21. Search finds a stock by a part of its code or its name; `%` and `_` are ordinary characters.

## Interface

- `GET /api/market_status`: `ai_sentiment` is `number | null`; new `price_date` (`"YYYY-MM-DD"` or `null`).
- `GET /api/sync/status`: new `last_result` (`"ok"`, `"partial"`, `"failed"` or `null` before the first
  sync). `failed_count` keeps its value after the sync ends.
- `GET /api/v4/sniper/candidates`: new `signals`:
  `{"squeeze": bool, "golden_cross": bool, "volume_spike": bool}` or `null` when no indicators are stored.
  `rsi_14`, `macd_diff` and `volume_ratio` are `number | null`. `version=latest` means the same as no version.
- `GET /api/v4/meta`: inside `signals`, `rsi`, `macd_diff` and `rel_vol` are `number | null`; scores, `last_price`
  and `change_percent` are `null` for a stock that has indicators but no stored score. A ticker with neither
  keeps the zeros of `meta-service-tests.md` AC3 (frozen). A `sparkline` holds the last 30 bars, whatever their
  dates.
- `GET /api/backtest`, `GET /api/strategies/compare`: rule 16.
- `GET /api/transparency`: `model.reason`, the reason token of the model health.
- `GET /api/stock/{ticker}` returns the same scores as `GET /api/v4/stock/{ticker}`.
- `GET /api/stock/{ticker}/verify`: `refresh_db=true` requires the header of rule 4.

## Not included

- Any change to indicator formulas, score weights, model features or labels.
- The training window of `backend/train_ai.py` (it changes the model; the user decides).
- Consistent adjusted prices (`_product-backlog.md`, Batch D) and holidays of the exchange: on a holiday
  the page may call data old that is not.

## Open questions

- How complete must a new set of scores be to replace the old one? Default: 80% of the largest set.
- Should `GET /api/v4/meta` return `null` instead of zeros for a ticker it knows nothing about? Default: no, the
  frozen `meta-service-tests.md` says zeros; no page shows such a ticker.
- When is a day's bar final? Default: 14:00 Taiwan time, half an hour after the close.

## Domain Decisions

- **[DECISION]** Stored data has two dates, the last price bar and the calculation. Only the first says
  whether the data is old; a recalculation of old prices does not make them new.
- **[DECISION]** A failure has its own shape in the API (`error`, `error_code`, `503`) and never travels as
  a zero or an empty list, because the reader cannot tell those from a real result.
- **[CONSTRAINT]** A named model version is answered by that version or not at all.
- **[TRADEOFF]** Backtest numbers from before 2026-12-24 cannot be compared with later ones, because the
  candidate pool changed. A pool without prices measured almost nothing.
