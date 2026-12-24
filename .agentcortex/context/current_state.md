# Project Current State (vNext)

- **Project Intent**: Taiwan stock analysis platform with AI-powered buy signal prediction using ensemble ML (Gradient Boosting + Random Forest + MLP), technical indicators, and V4 sniper scoring system.
- **Project Name**: smart-stock
- **Core Guardrails**:
  - Correctness first: No claim of completion without evidence.
  - Small & reversible: Prioritize small, reversible changes; avoid unauthorized refactoring.
  - Document-first: Core logic or structural changes require a Spec/ADR first.
  - Ship references: `feature` / `architecture-change` name document, code and Work Log at `/ship`.
- **System Map**:
  - Global SSoT: `.agentcortex/context/current_state.md`
  - Task Isolation: `.agentcortex/context/work/<worklog-key>.md`
  - Active Work Log Path: derive <worklog-key> from the raw branch name using filesystem-safe normalization before any gate checks.
  - Workflows & Policies: `.agent/workflows/*.md`, `.agent/rules/*.md`
- **Last Updated**: 2026-12-24T07:45:00Z (Agentic OS v1.10.0)
- **Update Sequence**: 13
- **ADR Index**:
  - docs/adr/ADR-001-vnext-self-managed-architecture.md: vNext self-managed architecture · applies_to: .agentcortex/
  - docs/adr/ADR-002-build-system-modernization.md: [Proposed] pyproject + dep split + lockfile (from 2026-07-19 audit) · applies_to: requirements.txt, pyproject.toml, backend/, core/
  - docs/adr/ADR-003-data-module-decomposition.md: [Proposed] core/data.py god-module split (defer unless triggered) · applies_to: core/data.py
  - docs/adr/ADR-004-model-rotation-sort-key.md: [Proposed] rotation net-vs-gross profit factor · applies_to: core/ai/common.py, core/ai/trainer.py, backend/manage_models.py
- **Active Backlog**: `docs/specs/_product-backlog.md` (**Unknown Is Not Zero** epic, opened 2026-09-02 from a triage of the 12 GitHub issues untouched since 2026-06-05: #1 Unknown is not zero — ML features ✅ **Shipped**, #2 Trusted-proxy client identity ✅ **Shipped**, #3 Unknown is not zero — technical indicators Pending. Two of the three share one cause: a value that cannot be computed is filled with `0`, and downstream then treats the unknown as known. Prior **Honest Metrics** epic [all 6 shipped 2026-09-02] archived to `docs/specs/_product-backlog-honest-metrics-2026-09-02.md`; batch D — price-source consistency — carried into the new backlog's §Deferred, still unaddressed. Prior **Honest Research Workbench** [all 6 shipped 2026-07-02] and **Directly-Usable v1** [all 6 shipped 2026-06-20] backlogs archived alongside it.)
  - When a multi-feature product spec is decomposed, the backlog path is recorded here (e.g., `docs/specs/_product-backlog.md`). Bootstrap reads this to detect ongoing product work.
- **Spec Index**:
  - `[key-levels] docs/specs/key-levels.md` - Key Levels — Where the Price Stands, [Shipped 2026-12-24]
  - `[unknown-indicators] docs/specs/unknown-is-not-zero-indicators.md` - Unknown Is Not Zero — Technical Indicators, [Shipped 2026-12-24] [EXTENDS unknown-is-not-zero-ml-features]
  - `[data-freshness] docs/specs/data-freshness-and-failures.md` - Data Freshness and Failures — Say What Could Not Be Read, [Shipped 2026-12-24] [EXTENDS backend-failure-state-honesty + frontend-honest-data-states + listed-otc-data-completeness]
  - `[honest-be] docs/specs/backend-failure-state-honesty.md` - Backend Failure-State Honesty (No Fake 0.0%), [Frozen 2026-06-13]
  - `[model-state] docs/specs/ui-model-state-disclosure.md` - UI Honest Model-State Disclosure, [Frozen 2026-06-13]
  - `[backtest-labels] docs/specs/backtest-metric-label-honesty.md` - Backtest Metric Label Honesty, [Frozen 2026-06-13] [EXTENDS backtest-perf]
  - `[docs-sync] docs/specs/docs-reality-sync.md` - Docs ↔ Reality Sync, [Frozen 2026-06-13]
  - `[fe-ci] docs/specs/frontend-ci.md` - Frontend Tests into CI, [Frozen 2026-06-13] [EXTENDS frontend-test]
  - `[data-universe] docs/specs/listed-otc-data-completeness.md` - Listed/OTC Universe & Price-Data Completeness, [Frozen 2026-06-13]
  - `[ml-labels] docs/specs/ml-label-volatility-scaling.md` - ML Label Redesign — Volatility (ATR)-Scaled Triple-Barrier Targets, [Frozen 2026-06-13]
  - `[onboarding-qs] docs/specs/onboarding-quickstart.md` - Frictionless Onboarding — Offline Demo Seed + One-Command Quickstart, [Frozen 2026-06-13]
  - `[ml-oos-eval] docs/specs/ml-label-oos-evaluation.md` - ML Label OOS Evaluation — ATR vs Fixed at Expanded Scale (Honest Findings), [Reference 2026-06-13]
  - `[onboarding-launch] docs/specs/onboarding-single-command-launch.md` - One-Command Launch + Single-Port Served Frontend, [Frozen 2026-06-20] [EXTENDS onboarding-quickstart]
  - `[honest-ux] docs/specs/honest-first-run-ux.md` - Legible Honest First-Run UX, [Frozen 2026-06-20] [EXTENDS frontend-honest-data-states + ui-model-state-disclosure]
  - `[accel-sync] docs/specs/accelerated-universe-sync.md` - Accelerated Full-Universe History Sync (TWSE/TPEX bulk), [Frozen 2026-06-20] [EXTENDS listed-otc-data-completeness]
  - `[real-ai] docs/specs/real-ai-first-run.md` - Real-AI First-Run (opt-in), [Frozen 2026-06-20] [EXTENDS onboarding-quickstart + accelerated-universe-sync]
  - `[docker-seed] docs/specs/docker-self-seed.md` - Docker Self-Seed + .dockerignore, [Frozen 2026-06-20] [EXTENDS onboarding-quickstart]
  - `[strategy-lab] docs/specs/strategy-lab.md` - Strategy Lab — Saveable & Comparable Backtest Workbench, [Frozen 2026-07-02] [EXTENDS backtest-and-performance-opt]
  - `[transparency-panel] docs/specs/transparency-panel.md` - Transparency Panel — "What Does The System Actually Know?", [Frozen 2026-07-02]
  - `[explainable-screening] docs/specs/explainable-screening.md` - Explainable Screening — Why Did This Stock Score?, [Frozen 2026-07-02] [EXTENDS ui-model-state-disclosure]
  - `[novice-entry] docs/specs/novice-entry.md` - Novice Entry — A Good Starting Destination, [Frozen 2026-07-02]
  - `[strategies-csrf-parity] docs/specs/strategies-csrf-parity.md` - Strategies CSRF-Header Parity, [Frozen 2026-07-02] [EXTENDS strategy-lab]
  - `[reproducible-reference] docs/specs/reproducible-reference.md` - Reproducible Reference Layer — the Honest Pipeline in One Command, [Frozen 2026-07-02]
  - `[trusted-proxy] docs/specs/trusted-proxy-client-identity.md` - Trusted-Proxy Client Identity, [Frozen 2026-09-02]
  - `[unknown-not-zero] docs/specs/unknown-is-not-zero-ml-features.md` - Unknown Is Not Zero — ML Features, [Frozen 2026-09-02] [EXTENDS backend-failure-state-honesty + ui-model-state-disclosure]
  - `[temporal-guard] docs/specs/backtest-temporal-guard.md` - Backtest Temporal Guard and Calendar-Aligned Entry, [Frozen 2026-09-02] [EXTENDS backtest-settlement-realism]
  - `[rotation-honesty] docs/specs/model-rotation-ranking-honesty.md` - Model Rotation Ranking Honesty, [Frozen 2026-09-02] [EXTENDS backtest-settlement-realism + backtest-metric-label-honesty]
  - `[oos-lift] docs/specs/oos-metric-attribution-and-lift.md` - OOS Metric Attribution and Baseline Lift, [Frozen 2026-09-02] [EXTENDS ui-model-state-disclosure + transparency-panel]
  - `[docs-truth] docs/specs/docs-reality-alignment.md` - Docs-vs-Reality Alignment, [Frozen 2026-09-02] [EXTENDS docs-reality-sync]
  - `[embargo] docs/specs/date-based-train-test-embargo.md` - Date-Based Train/Test Embargo, [Frozen 2026-09-02] [EXTENDS ml-label-volatility-scaling + ml-label-oos-evaluation]
  - `[backtest-settle] docs/specs/backtest-settlement-realism.md` - Backtest Settlement Realism, [Frozen 2026-09-02] [EXTENDS backtest-and-performance-opt + backtest-metric-label-honesty]
  - `[docs-layout] docs/specs/retire-legacy-docs-layout.md` - Retire the legacy `docs/` framework-documentation layout, [Shipped 2026-07-26]
  - When reading specs: only open files tagged with the current task's module.
- **Canonical Commands**:
  - `/spec-intake`: Import external specs (from other LLMs, documents, or natural language). Handles large product specs via decomposition. Runs before `/bootstrap`.
  - `/bootstrap`: Task initialization & classification freeze.
  - `/plan`: Define target files, steps, risks, and rollback.
  - `/implement`: Execute implementation only when `IMPLEMENTABLE`.
  - `/review`: Check AC alignment & scope creep.
  - `/test`: Report test coverage via Test Skeleton.
  - `/handoff`: Hand unfinished work over (resumable state summary).
  - `/decide`: Record key decisions with reasoning to prevent cross-session re-derivation.
  - `/test-classify`: Auto-select test depth and evidence format based on task classification.
  - `/ship`: Consolidate evidence and update/archive state.
  - `ask-openrouter`: [OPTIONAL] External model delegation (natural language or `/or-*` commands). See `.agent/workflows/ask-openrouter.md`.
  - `codex-cli`: [OPTIONAL] Codex CLI delegation. See `.agent/workflows/codex-cli.md`.
- **References**:
  - `AGENTS.md`
  - `.agent/rules/engineering_guardrails.md`
  - `.agent/rules/state_machine.md`
  - `.agentcortex/docs/CODEX_PLATFORM_GUIDE.md`
  - `.agentcortex/docs/guides/token-governance.md` *(manual-only)*
  - `.agentcortex/docs/guides/context-budget.md` *(manual-only)*

> [!NOTE]
> This file is the Single Source of Truth for global project context only.
> Do not store per-task progress here; write progress to `.agentcortex/context/work/<worklog-key>.md`.

## Global Lessons (AI Error Pattern Registry)
>
> 3-5 high-value patterns max. Reviewed during /bootstrap.

- [Build Mode Strictness]: `tsc --noEmit` may pass while `npm run build` (`tsc -b`) fails on stricter generic type constraints (e.g., Recharts Formatter). Always run full production build as final validation before shipping.
- [Format Safety]: Do not copy line numbers from view tools; they break file edits.
- [E2E Perf Testing]: E2E performance tests must run against production build (`vite preview`), not dev server. React StrictMode double-invocation in dev inflates timing 3-6×, masking true render performance.
- [Work Log Lag]: Evidence must be written to Work Log during each phase (implement/review/test), not accumulated for ship. Stale logs block the ship gate and require recovery before proceeding.
- [Rotation Conflict]: When trainer.py uses timestamp-based rotation and manage_models.py uses quality-based pruning independently, a bad new model can displace a good old one before prune runs. Unify via a shared constant and quality-first sort key.
- [Sidecar Parity]: Whenever a `.pkl` model file is deleted (rotation or prune), also delete matching `.sha256`/`.sig` sidecars. trainer.py rotation and manage_models.py:cmd_delete must stay in sync on this.
- [Stacked-PR Merge]: When merging stacked PRs, retarget each dependent PR's base to mainline BEFORE merging+deleting its base branch. `gh pr merge --delete-branch` on the base auto-CLOSES the dependent PR and GitHub will NOT reopen it once the base branch is gone (cost a #23→#25 recreation). Either retarget-first, or omit `--delete-branch` until dependents are retargeted.
- [Claim vs Real Target]: Verify "it works" against the REAL target scenario, not the local dev state. The onboarding "populated dashboard" claim was false for a fresh clone (gitignored storage.db/model) until a recalc model-gating bug was fixed — local dev had a model so it masked the gap.

## Ship History

### Ship-claude/gracious-galileo-lr1iw3-2026-12-24
- Shipped: Agentic OS 1.8.25 → 1.10.0. A fresh clone now carries every agent, command and setting (`.claude/` was ignored), and `validate.sh` is a blocking CI step.
- Ref: `.agentcortex/context/archive/claude-gracious-galileo-lr1iw3-20261224.md`

### Ship-feature-trusted-proxy-identity-2026-09-02
- Feature shipped: **Unknown Is Not Zero epic #2** (GH #16). `backend/limiter.py` keyed rate limits on `get_remote_address` — the connecting address — so behind any reverse proxy every user shared one bucket and people collected 429s they had not earned, silently: nothing errored, the limiter kept working and counted everyone as one person. **The fix the issue asked for would have been worse than the bug**: `X-Forwarded-For` is set by the client, so preferring it lets anyone send a random address per request and never be limited at all, on the endpoints that run a backtest. `TRUSTED_PROXY_COUNT` (default **0**, byte-identical to before — a default that trusts a client-set header is not a safe default) walks back that many hops from the **right** of the header; entry 0, the value most guides reach for, is the slot a caller controls whenever the chain runs longer than declared and is never read. **Both reviewers returned NOT READY on disjoint briefs and each found what the other did not.** The reviewer found an **exploitable bypass**: `headers.get` returns only the first of repeated lines, and `X-Forwarded-For` is list-typed (RFC 7230 §3.2.2), so a caller sending its own line *ahead* of the proxy's got an identity of its choosing — four requests against a 1/minute budget, all 200, the proxy's entry never read; `headers=` as a dict cannot express repeats, which is exactly why the first round of tests missed it. The tenth-man found **a DoS path this change introduced**: a forwarded identity is chosen by whoever writes the header, and slowapi keeps one in-process counter per identity with an O(total keys) sweep on a 0.01s timer — 2000 requests produced 2000 keys and 2000 200s where the pre-change code produced exactly **one** key behind a proxy (296 B/key, 14.3 ms sweep at 100k keys, one uvicorn process). The forwarded key space is now bounded per window, so a forged chain degrades to the old shared bucket rather than a memory and CPU sink. **And "fails closed / never open" was false** — my sentence, in the code, the spec and two docs: the function checks the chain's **length**, never who wrote it, and the code had the threat backwards (a spoof sends a **long** header). Replaced with the three conditions the design depends on and cannot verify — every counted proxy appends (**nginx does not by default**; it needs `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for`), the origin is unreachable except through them (`docker-compose.yml` publishes 8000 on all interfaces, so this is not free), and the count is right. Since neither error direction produces an error, the effective mode is logged at startup and each failure condition warns once. Also fixed: `<ip>:<port>` entries (Azure App Gateway) parsed as invalid, making the feature a silent no-op there; `int()` read `"1_0"` as 10, over-declaring by typo; `docs/guides/rate-limiting.md` still taught the removed key function; the new test file passed only because its name sorts after `test_backtest.py`, which installs a fake `core.data` and never removes it; and AC6's behavioural proof ran on the fixture's route rather than a real limited endpoint. Corrected en route: the write-up claimed "the documented Nginx/Docker deployment" — **this project documents no proxy deployment at all**.
- Tests: Pass (backend **393 passed / 0 failed**, was 369; `validate.sh` 0 FAIL). Order independence checked alone, in the full suite, and forced after `test_backtest.py` — the order that failed before the guard. **Fourteen mutations each killed**, including both defects above and the exact fix the issue asked for (trust `X-Forwarded-For[0]`). Out of scope by design: verifying **who** wrote the header, which only peer verification could do.

### Ship-feature-unknown-is-not-zero-ml-features-2026-09-02
- Feature shipped: **Unknown Is Not Zero epic #1**, opened from a triage of the 12 GitHub issues untouched since 2026-06-05 (GH #14). A feature the model needs but the history cannot support was filled with `0` — which is not a blank: `dist_sma240 = 0` asserts *the price sits exactly on its 240-day mean* and a slope of `0` asserts *flat*, both among the most ordinary states a stock can be in, which is why nothing downstream could tell anything was missing. Measured on ticker 2330's real last trading day, holding the day fixed and varying only supplied history: full history `dist_sma240 = +0.3429` (34.3% above its annual mean, a pronounced uptrend), 150 rows `0.0` (exactly on it). `predict_prob` now returns `None` when any `FEATURE_COLS` value on the prediction row is not finite — its existing failure contract, so `ai_prob` is `NULL` and the UI shows N/A **with a reason**. The requirement, **250 rows** = the 240-period SMA plus its 10-row slope, was already in the codebase as `MIN_TRAIN_ROWS`' rationale; training used it, inference never did. **Training was never affected** — `trainer.py` drops warm-up rows before the fill, with a comment naming this exact hazard; that line was load-bearing, untested, and is now pinned. Three quieter substitutions went with it: the prediction path no longer forward-fills yesterday's indicator into today's row; a model asking for a column the frame lacks is no longer handed it as `0` via `reindex(fill_value=0)`; and the two request paths that zero-fill the frame for the JSON payload now give the model the **unfilled** frame — without which **the whole feature would have been inert on two of three request paths while every unit test passed**, because with `sma_240 = 0` the finite check sees an astronomical number rather than a NaN, and unit tests build raw OHLCV where the NaN is real. **Both reviewers returned NOT READY on disjoint briefs and converged on the same HIGH**: a 250-row cliff dropped into a codebase whose loaders size their windows in **calendar** days. `RECALC_LOOKBACK_DAYS = 420` yields ~225 trading rows on the shipped panel, so **91 of 92 tickers refused** — the first nightly recalculation would have wiped the AI probability product-wide, with `INSERT OR REPLACE` writing those NULLs over good values the 730-day sync path had just produced. **My CHANGELOG said this was impossible: I had measured rows in the table, not the window each caller loads.** Raised to 730; measured after: 0 of 92, pinned by a test against `MIN_FEATURE_ROWS`. Second HIGH, also from both: `backend/backtest.py` coerced the refusal with `ai_prob = ... or 0.0` and dropped the pick through the **strategy filter** — a refusal booked as "the model said 0%", this epic's defect one layer down in the module producing the headline numbers; it now has an `excluded_unscorable` bucket and the counts survive the no-picks branch, which discarded all three. Also fixed: AC4 unimplemented (no ticker in the refusal log, while `sync.py` predicts across the universe under a thread pool) and `core.ai.predictor`'s bare `getLogger`, so its warnings never reached `logs/app.log` under the server — the one artifact meant to answer "why is everything N/A?" did not contain the answer; a tooltip asserting 「尚未訓練 AI 模型」 while rendering `model_health: ok` eight lines below, in the branch serving most requests; two tests that passed for the wrong reason; and three false or stale claims in text written for this feature, including a new `DATA_INTEGRITY` row about `inf → 0` that is a no-op, and `file:line` citations **my own previous commit had moved**. Deliberately unchanged: short-history stocks become honestly unpredictable rather than predictable, and the remaining substitutions (technical sub-scores, the displayed-score payload fill, four features finite by construction) are named in `docs/DATA_INTEGRITY.md` rather than left for the next audit.
- Tests: Pass (backend **369 passed / 0 failed**, was 344; frontend **92**, was 88; `tsc` clean, build green, `validate.sh` 0 FAIL). Nine guards each falsified by restoring the defect it prevents. Window fix measured per caller: `lookback=420` → rows median 225, refused **91/92**; `lookback=730` → median 429, refused **0/92**. **A pre-existing test was defending the defect**, asserting the invented feature equalled `0.0` with the docstring calling that the requirement — third occurrence in this project.

> _Older Ship History entries (2026-03-18 … 2026-09-02) archived to `.agentcortex/context/archive/ship-history-2026.md`._


## Spec Index Archive

> Oldest shipped specs collapsed out of the live Spec Index on 2026-07-26 to keep it at the 30-entry cap (`ship.md:184`). These are historical: `/bootstrap` does not auto-read them.

- `[audit-doc-test] docs/specs/audit-doc-test-supplement.md` - Audit Doc & Test Supplement, [Frozen 2026-03-21]
- `[visual-upgrade-p1] docs/specs/visual-upgrade-phase1.md` - 視覺衝擊力升級 Phase 1, [Frozen 2026-03-27]
- `[visual-upgrade-p2] docs/specs/visual-upgrade-phase2.md` - 視覺衝擊力升級 Phase 2 — Sparkline 迷你走勢圖, [Frozen 2026-03-28]
- `[onboarding] docs/specs/onboarding-optimization.md` - Onboarding Optimization & Windows Encoding Fix, [Frozen 2026-06-01]
- `[frontend-ai] docs/specs/frontend-ai-optimization.md` - Frontend UI/Performance Optimization & AI Correctness Verification, [Frozen 2026-06-01]
- `[core-ai-opt] docs/specs/ai-pipeline-otc-optimization.md` - AI Pipeline Correctness & OTC Stock Synchronization Optimization, [Frozen 2026-06-02]
- `[backtest-perf] docs/specs/backtest-and-performance-opt.md` - Backtest Financial Metrics Expansion & CandidateTable Virtualization Spec, [Frozen 2026-06-02]
- `[honest-fe] docs/specs/frontend-honest-data-states.md` - Frontend Honest Data States (Remove Mock-as-Live), [Frozen 2026-06-13]
- `[api-perf] docs/specs/api-refactor-perf.md` - API Restructuring & Bulk Performance Optimization, [Frozen 2026-03-17]
- `[backend] docs/specs/backend-refactor-modular.md` - Backend Stock Route Modularization (Services + Repositories), [Frozen 2026-03-17]
- `[frontend-api] docs/specs/frontend-api-opt.md` - Frontend Dashboard API Integration Optimization, [Frozen 2026-03-18]
- `[frontend-test] docs/specs/frontend-testing.md` - Frontend Testing Infrastructure (V4), [Frozen 2026-03-22]
- `[cache] docs/specs/smart-stock-cache.md` - Frontend Aesthetics & Data Cache Optimization, [Frozen 2026-03-17]
- `[ml-rotation] docs/specs/ml-model-rotation.md` - ML Model File Rotation / Prune Strategy Unification, [Frozen 2026-03-18]
- `[fe-lazy] docs/specs/frontend-lazy-loading.md` - Frontend Route-Level Lazy Loading (Recharts Bundle Split), [Frozen 2026-03-18]
- `[meta-norm] docs/specs/meta-normalization.md` - Remove Double Ticker Normalization in /api/v4/meta, [Frozen 2026-03-18]
- `[predictor-ts] docs/specs/predictor-thread-safety.md` - Thread-Safe Model Version Tracking in predictor.py, [Frozen 2026-03-18]
- `[meta-tests] docs/specs/meta-service-tests.md` - V4MetaService Unit Test Coverage, [Frozen 2026-03-18]
- `[api-security] docs/specs/api-security-hardening.md` - API Security Hardening, [Frozen 2026-03-19]