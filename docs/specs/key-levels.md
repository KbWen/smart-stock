---
status: shipped
title: Key Levels — Where the Price Stands
created: 2026-12-24
primary_domain: frontend
secondary_domains: [api, indicators]
---

# Key Levels — Where the Price Stands

## Goal

The user asked (2026-12-24) for a modest improvement that makes other people feel this project really
helps with stock analysis. The detail view shows a score and, without a trained model, an `N/A`. It
does not answer what a person asks first: where is the price now, which levels are near, how much does
this stock normally move in a day, and what would change the picture.

Key Levels answers those from the stored daily prices alone. It needs no AI model, so it is useful on
the first run with the demo data.

## Rules

1. Every number comes from the daily bars stored in the local database. No network request, no model.
   The panel names the date of the last bar it used.
2. A number that the stored history cannot support is `null` in the API and "資料不足" in the UI, with
   the number of days needed and the number stored. It is never `0` and never computed over a shorter
   window than its label says. A window needs that many stored days, a return one day more. A day
   without a close, high or low above zero is not counted.
3. Moving averages: 20 days (月線), 60 days (季線) and 240 days (年線) of the close, each with the
   distance of the last close from it in percent. Prices are rounded to two decimals before they are
   compared, so that no statement contradicts the numbers on the screen.
4. Ranges: highest high and lowest low of the last 20, 60 and 240 days, each with its date, and the
   position of the last close inside the range (0% = at the low, 100% = at the high). A range whose
   high equals its low has no position (`null`). A price reached on several days carries the latest
   date. The UI calls the 240-day range "近一年".
5. Nearest levels: of the averages of rule 3 and the highs and lows of rule 4, the one closest above
   the last close and the one closest below it. A level equal to the close is neither. Of levels at the
   same price the longest window is named, and a high or low before an average. When there is
   none on a side, that side is `null` and the UI says so (for example, the close is the highest of the
   year).
6. Usual daily move: the 14-day average true range in NT$, in percent of the close, and per lot of
   1,000 shares.
7. Returns over the last 5, 20 and 60 trading days, in percent.
8. Volume of the last day against the 20-day average, by the same definition as the 爆量 signal
   (more than 1.5 times), so that the two never disagree. Without a known volume of the last day, or with
   an average of zero, there is nothing to compare.
9. One sentence states the order of close, 20-day and 60-day average, and the price at which that
   statement stops being true if the averages stay where they are. The price is named only when there is
   one single such price (not between two averages, nor on one). It says only what the numbers of rule 3
   show, and nothing about an average that is missing.
10. The panel gives no advice. The words 買進, 賣出, 停損, 目標價, 支撐 and 壓力 do not appear; levels are
    "past prices" and a note says that they need not hold and that ex-dividend gaps may be in the data.
11. A failed request shows an error state in the panel and leaves the rest of the detail view alone. A
    stock without stored prices is a `404`.
12. Rising is red and falling is green, as in the rest of the product (Taiwan convention).

## Interface

`GET /api/v4/stock/{ticker}/key-levels` — ticker validation and errors as for
`GET /api/v4/stock/{ticker}`; cached for 60 seconds. Every percent is a number such as `3.2`, not `0.032`.

```json
{
  "ticker": "2330",
  "as_of": "2026-06-18",
  "close": 1008.0,
  "bars": 360,
  "moving_averages": [{"window": 20, "value": 985.0, "distance_pct": 2.3}],
  "ranges": [{"window": 60, "high": 1050.0, "high_date": "2026-05-28", "low": 902.0,
              "low_date": "2026-04-09", "position_pct": 71.6}],
  "nearest_above": {"kind": "high", "window": 60, "price": 1050.0, "distance_pct": 4.2},
  "nearest_below": {"kind": "ma", "window": 20, "price": 985.0, "distance_pct": -2.3},
  "daily_move": {"window": 14, "atr": 21.5, "atr_pct": 2.1},
  "returns": [{"days": 5, "pct": 1.2}],
  "volume": {"last": 31250000, "avg_20": 24100000, "ratio": 1.3}
}
```

`moving_averages`, `ranges` and `returns` always hold their three entries, with `null` values where rule 2
applies. `kind` is `ma`, `high` or `low`. `nearest_above`, `nearest_below`, `daily_move` and `volume` are
`null` when there is nothing to show.

UI: a panel in the stock detail view, between the score and the price chart. Design:
`docs/design/stock-detail.md`.

## Not included

- Buy or sell advice, target prices, position sizing.
- Any change to scores, signals, model inputs or stored data.

## Open questions

- Which windows? Default: 20 / 60 / 240 days, the averages the product already computes.
- Correct prices for ex-dividend gaps? Default: no; the sources are mixed (`docs/specs/_product-backlog.md`,
  Batch D), so the panel says it instead.

## Later

- Average lines in the price chart.
- Return compared with the median of all stored stocks.

## Domain Decisions

- **[DECISION]** Levels are past prices and averages with their dates, not "support" or "resistance". The
  data shows where the price has been, not that it will turn there.
- **[DECISION]** The panel shows the usual daily move next to the distances, because 1% away is far for one
  stock and an ordinary day for another.
- **[CONSTRAINT]** The numbers come from stored prices only, so the panel works without a model and without
  a network.
- **[TRADEOFF]** Prices are compared after rounding to two decimals. Text and numbers never contradict each
  other; for very cheap stocks a distance can differ by a few hundredths of a point.
