---
status: shipped
title: Unknown Is Not Zero — Technical Indicators
source: external
source_doc: _product-backlog.md #3 (2026-09-02 issue triage, GH #8)
created: 2026-12-24
primary_domain: indicators
secondary_domains: [api, frontend, ml]
---

# Unknown Is Not Zero — Technical Indicators

Item **#3**, the last one, of the epic in `_product-backlog.md`. Extends `unknown-is-not-zero-ml-features.md`.

## Goal

A stock whose price does not move (suspended, no trades, locked at its limit for days) gives indicators
nothing to measure. The product shows a number all the same, and the number looks like a signal.

Measured on the demo data for 2330, whose real last day scores 60, by adding days on which nothing
trades:

| days without a price change | K | squeeze signal | total score |
|---|---|---|---|
| 0 (real data) | 81.4 | no | 60 |
| 15 | 5.2 — "extremely oversold" | **yes** | **70** |
| 20 | 0.7 | **yes** | 50 |
| 20, then one trade at +2% | 33.8 | **yes** | **82** |

A stock nobody can trade climbs in the ranking and is announced as "low volatility, a larger move is
brewing". An indicator that cannot be computed must stay empty, and nothing may be scored from it.

## Rules

1. A day "without movement" has high equal to low and a close equal to the previous close.
2. K and D are `null` on a day whose last 9 days have one single price (highest high equals lowest low).
   They are not 0, not 50, and not carried over from an earlier day. After such a stretch they go on from
   their last real values.
3. RSI is `null` when the close did not change in the last 14 days. An RSI of 0 or 100 from real, one-sided
   moves stays.
4. The position inside the Bollinger bands is `null` when the bands have no width (20 equal closes). The
   position in the 52-week range is `null` when that range has no width.
5. There is no squeeze signal, and there are no squeeze points, on a day when more than half of the 20 days
   behind the bands are days without movement: the bands are narrow because nobody traded.
6. The momentum score is `null` when RSI, K or D is `null`; the volatility score is `null` when the position in
   the bands is `null` or rule 5 applies; the total is `null` when one of its parts is. They are never a partial
   sum that looks like a full one.
7. On every day without such a gap all indicators, signals and scores keep the exact values they had before
   this change. (The first 19 days of a stock's history are a gap as well: RSI and the bands do not exist
   yet. No view and no training row uses them.)
8. `null` is stored as `NULL`, returned as `null` and shown as "—" or "無法計算". In the lists such stocks come
   after all others. The detail view says why: "近期價格沒有變動，指標無法計算", or with fewer than 20 stored
   days that the history is too short. The market breadth leaves them out of its count.
9. The AI model refuses such a stock, as it already does for any input that cannot be computed. In training,
   a day whose indicators cannot be computed is dropped and not filled with the values of an earlier day.

## Interface

- `GET /api/v4/stock/{ticker}`: the numbers in `rise_score_breakdown` are `number | null`. New
  `score_unavailable_reason`: `"no_price_movement"`, `"insufficient_history"` or `null`.
- `GET /api/v4/sniper/candidates`, `GET /api/v4/meta`, `GET /api/stock/{ticker}`, `GET /api/top_picks`: scores
  and `rsi` are `number | null`.
- No schema change: the columns are nullable.

## Not included

- Short history. A stock with too few days for the 60-day average still gets no trend points and a shown score
  (`unknown-is-not-zero-ml-features.md`, Non-goals); `docs/DATA_INTEGRITY.md` names it.
- Other formulas, windows and weights.
- Scores already stored: the next calculation replaces them; `python backend/recalculate.py --all` does it
  at once.

## Open questions

- From how many days without movement on is a squeeze not one? Default: more than half of the 20 days.

## Domain Decisions

- **[DECISION]** An indicator without a value makes the score it belongs to `null`. A partial sum looks like a
  full score, and the reader cannot see which part is missing.
- **[DECISION]** A stock that hardly trades has narrow bands for another reason than a squeeze, so it gets no
  squeeze signal. Before this rule, 15 days without a trade raised the total of 2330 from 60 to 70 and showed
  the signal.
- **[CONSTRAINT]** On every day with movement the numbers are exactly the old ones, so stored scores, the
  training set and older backtests stay comparable.
- **[TRADEOFF]** These stocks leave the market breadth. It then says something about fewer stocks, but only
  about stocks that moved.
