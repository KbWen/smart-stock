# Changelog

## [Plain wording] - 2026-12-24

The two READMEs now follow the order of use: features, installation, price updates, training a model,
limitations. Maintenance details live in `docs/WORKFLOW.md` only. The whitepaper and the glossary no longer
promise "high-probability" setups and describe the default labels (multiples of ATR).

The key levels panel and the notices about old prices use common terms, for example 平均每日波動 for the
average true range. No number and no rule changed.

## [Key levels of a stock] - 2026-12-24

The detail card of a stock has a new panel, **價位重點**. It answers what one asks first about a chart:

- Does the close stand above or below the 20- and 60-day averages, and at which price does that change?
- Which level is the nearest above and below, how far away is it, and when was it set?
- How much does the price usually move in a day, also in NT$ for one lot?
- Where in its one-year range does it stand, how did it do in 5, 20 and 60 days, and was the volume unusual?

Everything comes from the stored daily prices, so it needs no trained model and works in the offline demo.
What cannot be computed is named with the number of days that are missing. The levels are past prices, not
advice. For scripts: `GET /api/v4/stock/{ticker}/key-levels` (`docs/API_CONTRACT.md`).

On a wide screen the candidate list shows 10 rows instead of 4 and no longer ends in an empty area.

## [Unknown Is Not Zero — indicators] - 2026-12-24

A stock that is suspended or does not trade has one price for days. The app read that as a signal: K and D
were 0 ("extremely oversold"), RSI kept its last value forever, and the narrow Bollinger bands counted as a
low-volatility squeeze with bonus points. Measured on 2330 with 15 invented days without a trade: the total
went from 60 to **70** and the squeeze signal appeared.

Such a stock now has no RSI, K, D, momentum, volatility or total score, and no squeeze signal. It is listed
after all others, the detail view says why, and the market breadth does not count it. On every day on which
the price moved, all numbers are the same as before; only the first 19 days of a stock's history, for which
the indicators do not exist yet, are empty as well.

**After the update** run `python backend/recalculate.py --all` once: scores that are already stored are
replaced by the next calculation, not by the update itself. `--all` is new. Without it the script skips
scores that are less than 6 hours old, also after a change of the formulas.

## [Readable and honest failures] - 2026-12-24

### A fresh clone works

`./quickstart.sh` was the first command of the README, and on Linux and macOS it ended with
"Permission denied", because the scripts were not marked as executable. They are now.

The quickstart also said "Ready" when the web page had not been built; on Windows it did so even when
installing the Python packages had failed. It now stops, names the step that failed and says what to
do. It checks your Node.js version first: the build needs **20.19+ or 22.12+**, not 18 as the README
said.

### `.env` is ignored by git

`.env.example` and the guides promised it, but it was not true. If you keep a `.env` in your clone,
check with `git log --all -- .env` that it was never committed; if it was, replace the keys in it.
Backup copies of the database (`storage.db.bak...`) are ignored as well.

### Error alerts arrive

Setting `ALERT_WEBHOOK_URL` never did anything. Now every error that the app logs is posted to that
address, in the format of Slack webhooks (Discord: append `/slack`). A slow webhook does not slow the
app down. A sync without a network logs an error for every stock, so at most 10 alerts are sent per
minute and the rest arrives as a number. Without the variable nothing is sent, as before.

### Sync and data

- **A sync in which every stock failed is a failure.** It used to end with "updated just now", add a day to
  the market history and let the daily script go on. It now says how many stocks failed, keeps the time of
  the last sync that worked, and `python backend/main.py --sync` ends with exit code 1.
- **Stock names without a network.** `lxml` was missing in `requirements.txt`, so the built-in list of stocks
  could not be loaded and a fresh install without a network had no names.
- **Prices of today, taken during the session, are replaced after 14:00.** They used to stay as if they were
  the closing prices. After the update each stock is downloaded once more.
- **OTC ETFs** such as 00679B are looked up on the right market.
- **The lists follow a new model.** They showed the set of scores with the most stocks, so after a training
  the page could go on showing scores of the old model.
- An indicator that could not be computed is stored as empty, not as 0. Without a stored indicator the page
  no longer shows "RSI 50" or "volume 1.0x".
- An unreadable database is a `503`, not "Stock not found" or an empty list.
- Search finds a part of a name or code.

### Backtest and comparison

- A backtest that cannot run says why: no model, no prices, nothing above the threshold. It used to show
  0.00% and a win rate of 0%.
- **The candidates are drawn from the stocks that have prices.** The old draw took 300 from the whole market;
  with a partly filled database almost none of them had prices, and a win rate of 100% could come from a
  single stock. **Results differ from before.** Older benchmarks of your models are therefore not compared
  with new ones, and the automatic clean-up keeps those models.
- A model version that you name is the one that is used. If its file is gone, the answer says so; another
  model used to take its place in silence.

### Dashboard

- The page shows the **date of the prices** and the time of the calculation as two things. A recalculation of
  old prices used to look like fresh data.
- An idle dashboard no longer sends dozens of requests a second.
- Another stock or other backtest settings never show the numbers of the ones before.
- A strategy that could not be deleted is reported; nothing happened on the page before.
- "KD 黃金交叉" is now **"KD 偏多"**. It marks every day with K above D and K below 80, which is a state: in 90
  days of 2330 it was on for 33 days, with 9 actual crosses. The value has not changed.

### For scripts that call the API

- `POST /api/sync` and `GET /api/stock/{ticker}/verify?refresh_db=true` need the header
  `X-Requested-With: XMLHttpRequest`, as the other writing requests do.
- Values that are not known are `null` where they were `0`, `50` or `1`. A backtest without a result has no
  `summary` but `error` and `error_code`. Details: `docs/API_CONTRACT.md`.

### Scripts no longer report work they did not do

- `scripts/validate_twse_prices.py` said "all match" when it had compared nothing. It now says how many
  days it checked and ends with exit code 2 when there was none.
- `scripts/migrate_scores_robust.py` turned missing scores into `0.0`. A missing score stays empty. The
  script also uses the database of `DB_PATH` now. Scores that an earlier run set to 0 do not come back
  by themselves; `python backend/recalculate.py --all` computes them again for the
  current model.
- `fetch_stocks.py` found nothing on Mondays and Tuesdays, because it compared with a price from the
  weekend. It now takes the last trading day before each date and prints the two days it used.
- `manage_models.py activate` could leave the checksum of the previous model behind, and the app then
  refused to load the one you had chosen.

### Documentation

- `daily_run` **retrains the model every time**. The README said that it uses the existing one.
- `USE_GPU` and the `WEIGHT_*` variables have no effect, and the configuration guide says so. The
  variables for training labels, the backtest and alerts are now listed in `.env.example`.
- The points of the Rise Score, the names of the log files and the rate limits match the code.

### Dependencies

`npm audit` listed 31 packages with known vulnerabilities, 5 of them critical. None is left in the
packages that the web page itself uses. Seven entries remain in the lint tools, all through one
package (`minimatch`), and are rated moderate. The frontend checks now also run the linter and stop at
a new vulnerability rated high or critical.

## [Unknown Is Not Zero] - 2026-09-02

An epic opened from a triage of the 12 GitHub issues left untouched since 2026-06-05. Two of its
three items share one cause: a value that cannot be computed is filled with `0`, and everything
downstream then treats the unknown as known. In progress.

### Rate limits now work behind a reverse proxy — if you tell the app about it

The limiter identified every request by the address that connected to it. Put nginx, Caddy or a CDN
in front (the ordinary way to add TLS to a container that speaks plain HTTP) and that address is the
proxy's — so **every user shared one rate-limit bucket**: your users start collecting `429`s they
did not earn, because someone else spent the budget. Nothing errored; the limiter kept working and
counted everyone as one person.

Set **`TRUSTED_PROXY_COUNT`** to the number of proxies you run. The default is `0` — the app is
reached directly and behaves exactly as before.

The obvious fix would have been worse than the bug. `X-Forwarded-For` is set by the **client**, so
preferring it whenever present lets anyone send a random address per request and never be limited at
all — trading "innocent users are blocked" for "rate limiting does nothing", on the endpoints that
run a backtest. Instead the app walks back exactly the number of hops you declared, from the right
of the header, where each of your proxies wrote what it actually saw. Anything further left came
from outside and is ignored. A chain shorter than declared, or an entry that is not an address,
falls back to the connecting address and logs a warning once.

**Be honest about what this cannot do.** The app checks the chain's *length*; it cannot check who
wrote it. Declare more proxies than actually append the header — a typo, an nginx left on its
default `proxy_pass`, or an origin still reachable without going through your CDN — and callers
choose their own identity. That is now **bounded**: only a few thousand distinct forwarded
identities get their own counter per window, and past that new ones are limited by connecting
address, so a flood degrades to the old shared bucket rather than growing the limiter's in-process
key store without limit. `docs/CONFIGURATION.md` states the two conditions that have to hold, and
the startup log names the mode in force.

### Some stocks will stop showing an AI probability

A feature the model needs but the data cannot support used to be filled with `0`. That is not a
blank. `dist_sma240 = 0` asserts *the price sits exactly on its 240-day mean*; a slope of `0`
asserts *flat*. Both are among the most ordinary states a stock can be in, which is exactly why
nothing downstream could tell that anything was missing.

Measured on ticker 2330's real last trading day: with full history `dist_sma240` is **+0.3429** —
the price sat 34.3% above its annual mean, a pronounced uptrend. Given 150 rows of history the
model was told **0.0**. The substitution did not lose a signal, it replaced it with a confident
neutral falsehood.

A stock whose history is shorter than **250 trading days** (the 240-period SMA plus its 10-row
slope) therefore now shows **N/A** for the AI probability instead of a number, and the detail panel
says why: 「歷史資料不足」, rather than the old blanket 「尚未訓練 AI 模型」, which would have sent
you to retrain a model that was working fine. **Technical scores are unaffected** — only the AI
number is withheld.

**A correction to the first version of this note**, which said the bundled dev data was unaffected
because every ticker carries 729+ rows. That measured rows in the database, not the window the model
is actually handed. The nightly recalculation loaded **420 calendar days**, which on the shipped
92-ticker database is ~225 trading rows — below the 250-row requirement — so the refusal fired for
**91 of 92 tickers** and would have wiped the AI probability from the entire product on the first
recalculation. `RECALC_LOOKBACK_DAYS` is now 730, matching what the detail and sync paths already
used, so the same stock can no longer get opposite answers on the same day depending on which writer
ran last. Measured after the fix: **0 of 92** refuse.

That window is counted in **calendar** days from *today*, so the trading rows it yields shrink as a
database goes stale. At 730 days the margin is ~170 rows, roughly eight months of neglect. A test
pins the relationship so nobody lowers it back without seeing the requirement.

Three quieter substitutions were removed alongside it: the prediction path no longer forward-fills
yesterday's indicator into today's prediction row; a model asking for a column the frame does not
have is no longer given it as `0`; and the two request paths that zero-fill the frame for the JSON
payload now hand the model the **unfilled** frame, because that fill was erasing the very evidence
the refusal depends on.

What is still filled is named in `docs/DATA_INTEGRITY.md` rather than left for the next audit.

## [Honest Metrics] - 2026-09-02

An epic correcting 說到做不到 gaps found in the **mathematics** layer by a three-auditor quant panel
(ML methodology / backtest realism / data integrity, commissioned independently). In progress.

### Backtest numbers will change — this is a correction, not a regression

`run_time_machine` used to book a winning trade at the session **high** and a losing trade at the
session **low**. The error was one-directional: every win was credited the best print of the day no
order could have captured, every loss charged the worst print the position never actually paid.

Exits now settle where an order could have filled — a target touch at `target_gain`, a stop touch at
`-stop_loss` — with a gap exception on both sides when the bar opens straight through a barrier. **If
you kept a screenshot of a backtest, the same query will now return different figures.** The run is
seeded, so the picks are the same; the settled returns are not. Affected: `avg_return`,
`avg_net_return`, `profit_factor`, `net_profit_factor`, `sharpe_ratio`, `best_return`. Win rates are
unaffected — trade signs do not change. Max drawdown is unaffected — it measures excursion, not
settlement.

On the 92-ticker dev data the headline moved the *flattering* way (`avg_return` −1.23% → −0.72%),
because that sample was stop-heavy: correcting 11 over-punished losses outweighed correcting 3
over-credited wins. On a hit-heavy sample the sign flips. No threshold or default was changed.

`sharpe_ratio` is now `null` (shown as `—`) instead of `0.00` when the standard deviation of net
returns is undefined or exactly zero — a single pick, or every settled trade landing on the same
barrier. The old code fabricated a zero there. On the dev data at shipped settings this is in fact
the *only* number the release moves, because the honestly-weak model admits one candidate that
touches no barrier.

### The backtest now says when it is grading its own homework

`run_time_machine` scores the **deployed** model over a window that model was trained on — labels
look forward 20 trading days, so at `days_ago=30` it has already seen the outcomes. The page reads
as evidence of skill; it is in-sample recall. The response now carries `model_temporal_scope`, and
the Backtest page and Strategy Lab say so in words. **This is disclosed, not fixed** — removing the
leak needs a model trained as-of each window.

Entry is also resolved by **calendar date** instead of a row offset. `len(df) - days_ago` counts
rows, and row counts differ per ticker (halts, stale data, partial backfills), so tickers entered on
different days while the summary reported one date taken from the first pick. Every candidate now
enters on its last bar at or before a single `as_of`, or leaves the run — and the count is reported
(`excluded_no_data_at_as_of`, `excluded_no_price_rows`), because a thin cross-section should be
visible rather than inferred. On the bundled dev data that is **284 of 300 candidates with no price
history at all**; the run uses 16.

`summary.holding_days` and `summary.exit_date_actual` are now `null` unless every pick agrees. A
summary field taken from an arbitrary member of a collection is not a summary.

`days_ago` must now be **≥ 2**: with `as_of` on the latest bar every pick has no outcome window.

Two smaller corrections carried over from the settlement fix: a bar that gaps open **above** the
target now settles HIT at the open (it filled on the session's first print, before any tick could
reach the stop), and `best_stock` breaks ties deterministically instead of returning whichever row
sorted first.

### Model rotation will now keep more files, on purpose

Rotation and `manage_models prune` delete `.pkl` files — irreversibly — ranked by
`backtest_30d.profit_factor`. That number was not comparable across the entries it ranked: before the
settlement fix above, a winning trade was booked at the session high, which on the same seed and
window moved profit factor 0.74 → 0.80. **A genuinely better old model could be deleted for having
been measured with a different ruler.**

The rule is now: an irreversible action requires a comparable measurement. Only entries sharing a
`settlement` marker *and* a benchmark window compete for the retention slots. Everything else — every
pre-2026-09-02 entry, anything whose benchmark failed — is **protected**, not ranked last. So your
model store may hold more than `MAX_SAVED_MODELS` files. That is the cost of refusing a bad
comparison; the run logs it and names `manage_models delete <version>` to prune by hand.

`profit_factor: None` used to mean two opposite things — "no losing trades" (a flawless run) and "the
backtest raised" — and the old sort key ranked both *below* a model that lost money on every trade.
The entry now records `status`: `ok` / `no_losing_trades` / `failed`.

Honest note on the rotation benchmark: it scores the model over a window **inside** its own training
data, and no choice of window fixes that under a full-data refit. The entry says so
(`backtest_30d.in_sample: true`). It is a relative yardstick between models, not a measure of skill.

`manage_models delete` now refuses the **active** version without `force=True`: `MODEL_PATH` is a
copy, not a symlink, so deleting its history entry would leave the running model with no provenance.

### Your model will turn orange on upgrade. Nothing about it changed.

`get_model_health` used to return `ok` for any model whose metrics were merely non-zero. It now
returns `degraded` — with the banner and the honest message that go with it — in four cases, and
**every existing install hits at least one of them immediately**, because no history entry written
before 2026-09-02 carries the `embargo` key proving its metrics were out-of-sample.

This is a **measurement change, not a model change.** The model you have is the model you had. What
changed is that the app stopped telling you it was fine without checking.

The four causes are reported separately, because they are different facts to act on and the UI used
to assert only one of them:

- `contaminated_metrics` — the entry predates the date-based embargo, so its numbers were never
  out-of-sample. **Retrain to clear this.**
- `below_baseline` — StrongBuy precision is at or below the test-split base rate. A lift of 1.0 is
  exactly "no better than guessing at the class prevalence", and the boundary is inclusive.
- `zero_power` — the model produced no buy signal at all.
- `no_baseline` / `metrics_not_for_this_version` — the entry cannot be evaluated (missing or
  non-finite lift, or no history entry for the loaded version). These fail toward disclosure rather
  than toward `ok`.

The transparency panel now shows **both** class distributions with the split each belongs to, and
reports precision as **lift over the test-split base rate**. The distribution it used to show under
the OOS heading was the *train* split — not the denominator a reader would reasonably assume.
`models_history.json` gains `test_class_distribution`, `oos_metrics.lift_strong` / `lift_buy`, and
`oos_metrics_scope: "split_model"`, which records that the metrics describe the 80/20-split ensemble
rather than the full-data refit that actually ships. `manage_models list` gains a `Lift` column so
the CLI and the UI cannot disagree about whether a model has an edge.

**Breaking, for JSON consumers**: `/api/transparency`'s `model.class_distribution` is replaced by
`train_class_distribution` + `test_class_distribution`. No alias — an absent key is the marker that
an entry predates the measurement.

### 風險等級 is now 多頭廣度 — it never measured risk

The dashboard card and the Market page showed 風險等級 with values like "LOW RISK (BULL)", and a
tooltip claiming an assessment 「根據動量均值與系統風險」. The value is computed **purely** from the
share of tracked tickers whose trend score exceeds 20 — no volatility, no index level, no drawdown,
no correlation. It is a **breadth** reading, so it is now labelled as one.

The API field `risk_level` is renamed **`breadth_level`** and carries a stable machine token
(`BULLISH` / `NEUTRAL` / `BEARISH` / `UNKNOWN`) instead of a display string; labels and colours live
in the frontend. **No compatibility alias is kept** — keeping the misleading name available would
defeat the point. If you script against `/api/market_status`, update the field name.

Same market state, new words: 偏多 (廣度高) / 中性 / 偏空 (廣度低), with unchanged colours. The no-data state is the one exception: it was a yellow `unknown` and is now a muted `—`, so an empty database no longer looks like a neutral market reading.

### The integrity documentation now matches the code

`docs/DATA_INTEGRITY.md` asserted protections the code did not provide — in two cases by presenting
the *defective* code as the mitigation. Every row is rewritten against what the code does today, with
a runnable check where one exists and a History note where the old text was wrong.

The biggest correction: **survivorship bias is now listed as NOT MITIGATED.** The old text claimed
`random.sample()` handled it. Sampling from a universe of survivors is unbiased *within* survivors and
says nothing about the names that left — backtest results are biased upward by an unmeasured amount.

The "Verification" section used to say that consistent profit factors across `days_ago` prove there is
no look-ahead bias. That is a non-sequitur — both runs inherit the same leak. It now describes a real
control (retrain on shuffled labels; a clean pipeline collapses toward a profit factor of ~1) and
lists what is still unprotected, including that **the backtest scores a model trained on the very
window it is scored over**.

`README.md` no longer claims data leakage is 「完全杜絕」, and the whitepaper no longer asserts
`auto_adjust=True` as a system-wide property — false since the bulk-history path shipped.

### The AI's out-of-sample numbers were not out-of-sample

The training embargo was measured in **pooled rows**, not days. On a panel stacking N tickers, one
calendar day is N rows, so removing `PRED_DAYS = 20` rows removed a fraction of a day. Measured on
the real 92-ticker panel, the split separated train from test by **zero trading days** — while every
label looks forward 20 trading days. The model was scored on outcomes it had been trained on.

The embargo is now counted in trading days from the data's own calendar. Retraining will produce
**worse** numbers, which is the correct direction: on the same panel and seed, StrongBuy recall
falls 0.744 → 0.629 and precision 0.352 → 0.345.

**Your existing `oos_metrics` are stale**, in `models_history.json` and on `/transparency`. This
release does not force a retrain and does not silently rewrite them; the contamination is disclosed
in `docs/specs/ml-label-oos-evaluation.md`, whose 2026-06-13 ATR-vs-fixed table is now marked as
superseded and kept verbatim as the record of what was believed at the time.

Training now **aborts with an explicit message** if the data cannot support a clean embargo, rather
than quietly shrinking it, and the abort is visible to callers: `backend/train_ai.py` exits non-zero
and `scripts/setup_real_ai.py` reports `trained: false` and skips the recalc, so a scheduled retrain
can no longer report success with no model written. A published number that cannot be computed
honestly is worse than no model.

The cross-validation printout is diagnostic only, so when the panel is too short for it the fold
count degrades (3 → 2 → skipped with a warning) rather than failing the run — the holdout embargo,
which is the actual guarantee, is untouched either way.

Each new entry in `models_history.json` now carries an `embargo` block. **An entry without that key
predates this change and its `oos_metrics` are contaminated by construction**, which is the marker
the transparency page will need to badge them.

Honest reading of the corrected numbers: StrongBuy precision `0.3454` now sits **below** the
test-split base rate of `0.3512`. That is a move from "no skill" to "negative skill", not a slight
dip — and `get_model_health` will still call such a model `ok`, because its check predates this.
Fixing that check is the next item in this epic.

Note for anyone with a populated `models_history.json`: `backtest_30d.profit_factor` entries written
before this change are **not comparable** to ones written after, and model rotation ranks on that
field.

## [Directly-Usable v1] - 2026-06-20

A 6-feature epic making the project directly usable as a self-install product (no hosting). PRs #28–#33.

- **One-command launch + single-port served frontend** (#28): quickstart builds the UI; the backend serves the built SPA at a single URL (`http://localhost:8000`) with a react-router deep-link fallback; `start.ps1` added; the two-terminal dev workflow is preserved.
- **Credible demo dataset** (#29): 15 recognizable large-cap TWSE tickers (real prices) via a reproducible `scripts/gen_demo_fixture.py`.
- **Legible honest first-run UX** (#30): Traditional-Chinese nav/states, a "示範模式" demo badge from `model_health`, AI N/A reframed with tooltips, sync-button confirm.
- **Accelerated full-universe sync** (#31): `core/bulk_history.py` + `scripts/fast_backfill.py` backfill the whole universe from official TWSE/TPEX per-day bulk endpoints (raw prices); yfinance per-stock remains the fallback.
- **Opt-in real-AI first-run** (#32): `scripts/setup_real_ai.py` chains backfill → gate → train → recalc; honest gating skips a degenerate train (AI stays N/A); weak models are disclosed by `model_health`.
- **Docker self-seed** (#33): the image bundles the demo + seed script and seeds before serving (`docker-entrypoint.sh`); new `.dockerignore`; no model/dev-DB baked (AI stays N/A in-container).
- **Honesty-first preserved throughout**: no bundled model, real data only; backend 227 tests passing.

## [Unreleased] - 2026-03-27

### ✨ 視覺衝擊力升級 Phase 1 — 買入信號視覺化 + AI 計數動畫

- **PriceSignalChart**: 每張 SniperCard 新增 90 天收盤價折線圖，Recharts ComposedChart + ReferenceDot 標注三種 AI 訊號（⚡Squeeze 黃、✦Golden Cross 藍、▲Volume Spike 紫）
- **AI Probability count-up**: ScoreBreakdown 的 AI 勝率數字加入 requestAnimationFrame 計數動畫（ease-out cubic，~1 秒），強化 AI 計算感
- **History Endpoint**: 新增 `GET /api/v4/stock/{ticker}/history`，回傳 90 天 OHLC + 訊號陣列，獨立 60s in-memory cache
- **Race condition 保護**: PriceSignalChart 走 `useCachedApi (enabled flag)` 模式，快速切換 ticker 不殘留舊資料
- **Tests**: Backend 143/143 ✅ Frontend 38/38 ✅ Production build ✅

## [5.0.0] - 2026-03-05

### 🛡️ Runtime v5 Anti-Drift & Concurrency Release

- **Gate Engine & Handshake**: Implemented a hard-path enforcement overlay for `plan`, `ship`, and `implement` workflows. High-risk tasks now require explicit `PROCEED-<STAGE>:<branch>` contextual handshakes to continue.
- **Skill Safety Guardrails**: Established strict precedence (`AGENTS.md` > `workflows` > `skills`) to prevent Antigravity semantic skills from hijacking execution loops.
- **Multi-Session Concurrency**: Added `Owner` and `Session` metadata requirements to Work Logs. `/bootstrap` now checks for concurrent edits to prevent collisions.
- **Legacy Migration Safety**: Introduced the `/audit` workflow for read-only system mapping of non-AgentCortex repos.
- **SSoT Append-only History**: Changed `current_state.md` to use an append-only `## Ship History` for safer archival.
- **Sentinel Token**: Injected `SENTINEL: ACX-READ-OK` to combat context truncation.

## [3.5.4] - 2026-03-04

### 🔌 External Tool Integration (Natural Language Driven)

- **ask-openrouter workflow**: New `[OPTIONAL MODULE]` workflow (`.agent/workflows/ask-openrouter.md`) enabling natural language delegation to OpenRouter models. Features 3-layer architecture: Intent Router, Pre/Post-Flight, and Dynamic Parameter Assembly.
- **codex-cli alignment**: Updated `codex-cli.md` with `[OPTIONAL MODULE]` tag, silent availability check, and `§8.2` reference for consistency.
- **§8.2 External Tool Delegation Protocol**: New section in `engineering_guardrails.md` defining shared rules for all external CLI tools — silent availability check, cost-tier confirmation, and mandatory Pre/Post-Flight.
- **Graceful degradation**: Users without external tools experience zero disruption — AI silently falls back to native execution.
- **Deploy script**: Bumped to v3.5.4. Added `.openrouter/` to gitignore template.
- **SSoT update**: Registered both tools as `[OPTIONAL]` in `current_state.md` Canonical Commands.

## [3.5.2] - 2026-02-27

### ⚖️ Governance Refinement & Directory Polish

- **指令語義優化**: 修正 `/test-skeleton` 的啟動狀態門檻為 `IMPLEMENTABLE`；為 `/implement` 與 `/execute-plan` 加入硬性進入條件提示（state machine 對齊）。
- **平台技能隔離**: 更新 `AGENTS.md` 與 `README.md`，明確區分 `.agent/skills` 與 `.agents/skills` 為平台獨立目錄，取消自動符號連結以增加配置彈性。
- **Token 反思機制**: 在 `/handoff` 工作流加入 `Token & Efficiency Reflection` 區塊，落實自我管理哲學。
- **清理修復**: 移除了已棄用的 `.agent/workflows/` 冗餘檔案（`update-docs.md`, `docs-update.md`）。

## [3.5.1] - 2026-02-27

### 🛠️ Directory Structure & Multi-Platform Support

- **部署升級**: `deploy_brain.sh` 升級為 v3.5.1，全面支援 vNext 目錄結構。
- **文件策略修復**: 修正 `AGENTS.md` 中的「盲目掃描」反模式，改為基於 `current_state.md` 的精準讀取。
- **Token 極致壓縮**: `rules.md` 與 `AGENTS.md` 完成大幅度內縮優化，節省每回合啟動開銷。

## [3.5.0] - 2026-02-27

### 🚀 vNext Self-Managed Architecture Release

- **SSoT 狀態模型**: 導入 `docs/context/current_state.md` 作為唯一真實來源，任務隔離於 `docs/context/work/` 目錄。
- **工作流全面遷移**: 所有 superpowers 遷移至 `.agent/workflows/`，對齊 Google Antigravity 原生指令。
- **任務分類凍結**: `/bootstrap` 現在強制執行任務分類並凍結，防止開發路徑偏離。
- **遷移工具**: 新增 `docs/guides/migration.md`，支援從舊版 v3.0 無縫升級。

## [3.4.0] - 2026-02-23

### 🚀 Release v3.4.0 (Version Sync + Practical Examples)

- **版本同步**: `README.md`、`.agent/AGENT.md`、`deploy_brain.sh` 全面升級為 v3.4.0。
- **實戰範例**: 新增 `docs/PROJECT_EXAMPLES.md`，提供 Node.js（Express + Vitest）與 Python（FastAPI + pytest）導入流程。
- **部署擴充**: `deploy_brain.sh` 現在會部署 `docs/PROJECT_EXAMPLES.md`。
- **驗證強化**: `validate.sh` 新增 `PROJECT_EXAMPLES.md` 存在檢查，並驗證 README 已連結範例文件。

## [3.3.1] - 2026-02-23

### 🔧 Superpowers Features Completion & README Clarity

- **功能補齊**: 新增 `.agent/superpowers/features/` 模組，包含 `brainstorm`, `research`, `spec`, `execute`, `review`, `retro` 六種能力檔案。
- **指令擴充**: `.agent/superpowers/commands.md` 新增 `/brainstorm`, `/research`, `/spec`, `/retro` 指令模板。
- **工作流深化**: `.agent/superpowers/workflows.md` 納入探索型開發節奏（Idea → Spec → Plan → Implement → Review/Test）。
- **操作文件強化**: `README.md` 補上「原始操作流程」與「如何呼叫各功能檔案」的完整範例。
- **部署修正**: `deploy_brain.sh` 支援部署 `.agent/superpowers/features/*.md`。
- **可用性驗證**: 新增 `/.agent/superpowers/validate.sh`，可一鍵檢查指令、功能檔與 README 對應是否一致。
- **命名一致性**: 新增 `features/implement.md` 並將 `execute.md` 改為相容別名，避免 `/implement` 指令對不上檔名。
- **能力補齊**: 新增 `features/bootstrap.md`（任務啟動）與 `features/handoff.md`（跨回合交接）。
- **Codex 平台相容**: 新增 `docs/CODEX_PLATFORM_GUIDE.md`，提供 Web 與 App 兩端一致操作建議。
- **參考來源標註**: README 新增 Superpowers 原始專案連結，明確標示設計參考來源。
- **規範稽核強化**: `validate.sh` 新增平台文件與 AGENT 引用檢查，並驗證 README 含參考來源。
- **流程強制化**: 新增 `policies/methodology.md` 與 `policies/state_machine.md`，導入 workflow gate 與完成條件。
- **Codex 入口**: 新增 `.codex/INSTALL.md`，支援一句話「Fetch and follow instructions ...」載入流程。
- **指令別名**: 新增 `/write-plan`、`/execute-plan` 對齊 Superpowers 常見命名。

## [3.3.0] - 2026-02-23

### 🧩 Superpowers Alignment for Google Antigravity

- **流程升級**: `README.md` 改版為 Antigravity Superpowers Edition，加入 Plan → Implement → Review → Test 的標準節奏。
- **Agent 強化**: `.agent/AGENT.md` 新增 Superpowers 導向執行模式，明確化可重複操作流程。
- **Prompt 工具箱**: 新增 `.agent/superpowers/commands.md`，提供可直接貼用的高訊噪比指令模板。
- **工作流卡片**: 新增 `.agent/superpowers/workflows.md`，涵蓋小修補、中型功能、Hotfix 與文件治理場景。
- **部署腳本更新**: `deploy_brain.sh` 支援部署 `.agent/superpowers/` 內容與 v3.3 版本訊息。

## [3.2.0] - 2026-02-14

### 🧪 Zero-Token Enhancements (零成本工作流強化)

- **品質閘門**: 新增 `.github/PULL_REQUEST_TEMPLATE.md`，標準化 AI 的產出總結與自檢項目。
- **測試規範**: 新增 `docs/TESTING_PROTOCOL.md`，提供邊際情況與錯誤處理的測試標準，採 Opt-in (手動呼叫) 模式以節省 Token。
- **部署擴充**: `deploy_brain.sh` 現在完整支援所有 v3.2 文檔與模板。

## [3.1.0] - 2026-02-14

### ⚖️ Agent-First Constitution (憲法級架構)

- **憲法層級**: 新增 `.agent/rules/engineering_guardrails.md`，定義 Agent 不可違背的工程準則。
- **協作介面**: 新增 `.github/ISSUE_TEMPLATE/agent_issue.md`，將任務描述結構化。
- **角色 manifest**: 新增 `docs/AGENT_PHILOSOPHY.md`，定義 AI 與人類的協作邊界。
- **腳本優化**: `deploy_brain.sh` 支援部署隱藏資料夾（.github）與文檔。

## [3.0.0] - 2026-02-14

### 🪶 Pragmatic Lean (務實精小版)

- **Radical Simplification**: 將 40+ 個檔案整理為 1 個核心 Prompt (`AGENT.md`)，系統提示開銷降低 94%。
- **Antigravity-Native**: 專位 Google Antigravity 打造，利用 IDE 自動讀取 `.agent/` 目錄的特點，減少手動配置。
- **Human-Centric Guidance**: 移除無效的自動路由，改由 `AGENT_MODEL_GUIDE.md` 指引用戶手動切換模型，確保正確使用 Flash/Pro/Advanced 模型。
- **Audit Implementation**: 合併精華版 PII 掩碼、Secrets 偵測與編碼規範。

## [2.6.5] - 2026-02-13

### 🚀 Flash-First Strategy (重大策略轉變)

- **架構反轉**: 核心邏輯改為以 Flash 為主體，處理 80% 低成本任務。
- **升級請求 (Escalation)**: 當背景超出 Flash 負荷時，模型會主動停止並提示切換至 Pro，確保 100% 節省 Pro Token。
- **新版 README**: 強調操作流程的改變，降低 Token 誤用風險。

## [2.5.1] - 2026-02-13

### 🛡️ Security & Language

- **強制語言**: 全局強制使用繁體中文 (台灣) 進行對話。
- **隱私加固**: `08_compliance` 加入 PII 掩碼規則。
- **漏洞掃描**: `08_code_review` 加入 OWASP Top 10 與 Secrets 掃描指南。

## [2.5.0] - 2026-02-13

### ✨ Added

- **重大升級**: 正式進入工業級架構 (Industrial-Grade)。
- **元數據驅動**: 全檔案加入 YAML frontmatter 支援元數據解析。
- **精細化 Thresholds**: 支援各工作流自定義 Token 閾值，極大化節省成本。
- **新增 4 大工作流**: 工程開發 (`01`)、內容創作 (`10`)、數據報表 (`11`)、環境自檢 (`12`)。
- **新增 3 大規則**: 安全合規 (`08`)、格式標准 (`09`)、指令設計 (`10`)。
- **新增 3 大技能**: 質量審查、圖表建議、架構設計。

### 🚀 Optimized

- **Meta Router**: 升級動態信心調節與多階執行邏輯。
- **README**: 全面繁體中文優化，新增「擴充指南」範例。
- **Deployment**: `deploy_brain.sh` 支援更精確的模組複寫。
