# Stock Detail — Design

Screen: the right-hand card of the Dashboard and of the Technical Scanner (`SniperCard`). Tokens, colours
and spacing: `docs/style-guide.md`.

Order inside the card: header → score → **key levels** → price chart → technical summary.

## Key levels panel

Rules and values: `docs/specs/key-levels.md`. Texts: `frontend/v4/src/lib/keyLevels.ts`. Inside the card about
307 px are left on a desktop (1440 px wide) and 310 px on a phone (390 px); nothing in the panel scrolls
sideways. The order answers the first questions first: where the price stands, which levels are near, how
much a day usually moves (read next to the distances of the levels), then the wider picture.

```
┌──────────────────────────────────────────────┐
│ ──────────────────────────────────────────── │  a line on top, as above the technical summary
│ 價位重點                     截至 2026-06-18 │  title 14px semibold / date 12px muted
│ 收盤在月線與季線之上，且月線高於季線。       │  the one sentence (rule 9), 14px
│ 均線不變時，收盤跌到 985.25（月線），        │  12px muted, breaks only after punctuation
│ 就會改變目前的排列。                         │
│                                              │
│ 上方最近  1,050     近 60 日高點      +4.2%  │  table: label, price, name, distance
│                     2026-05-28               │  date of a high or low, 11px muted
│ 收盤價    1,008                              │  highlighted row, price in gold
│ 下方最近    985.25  月線              −2.3%  │  prices in mono, decimal points aligned
│                                              │
│ 平均每日波動              約 21.5 元 · 2.1%  │  label 12px muted, value 14px
│                  一張（1,000 股）約 21,500 元 │  12px muted
│ 最近一日成交量           20 日均量的 1.3 倍  │  " · 爆量" above 1.5 times
│                                              │
│ 近一年位置                              71%  │
│ ├───────────────────────●──────────────┤     │  track 6px, marker (gold) = last close
│ 最低 780                          最高 1,100 │
│ 2025-08-12                        2025-11-03 │
│                                              │
│ 收盤價與均線的差距                           │  caption 12px muted
│ ┌ 月線 20 日 ─┬ 季線 60 日 ─┬ 年線 240 日 ┐  │  three equal cells
│ │ 985.25      │ 941.2       │ 資料不足，  │  │
│ │ +2.3%       │ +7.1%       │ 需 240 日， │  │  distances are neutral: they are no rise or fall
│ │             │             │ 現有 180 日 │  │
│ └─────────────┴─────────────┴─────────────┘  │
│ 漲跌幅，以交易日計                           │
│ ┌ 近 5 日 ────┬ 近 20 日 ───┬ 近 60 日 ───┐  │
│ │ +1.2%       │ −3.4%       │ +12.8%      │  │  up red, down green, zero muted
│ └─────────────┴─────────────┴─────────────┘  │
│                                              │
│ 關卡取自過去的高低點與均線，股價可能突破或   │  12px muted
│ 跌破；資料可能含除權息缺口。僅供研究，       │
│ 非買賣建議。                                 │
└──────────────────────────────────────────────┘
```

Numbers: prices with thousands separators and at most two decimals; percents with one decimal, or two where one
would show a real difference as 0.0. The position reads 0% or 100% only at the very low or high.

States:

- Loading: a pulsing block of the panel's height (as the price chart does).
- Failed: "價位重點載入失敗" with a "重試" button; the rest of the card stays.
- Refresh failed while earlier numbers are there: they stay, with "更新失敗，以下是先前載入的資料。" and "重試".
- No level on a side: "沒有，收盤就是近一年最高價" / "沒有，收盤就是近一年最低價". With fewer than 240 days the
  longest stored range is named instead ("近 60 日"). A price that did not move at all: "沒有，近一年價格沒有變動".
- Value missing: "資料不足" plus the days needed and the days stored.
- No volume on the last day: "當天沒有成交量". No average to compare with: "近 20 日沒有可比較的成交量".

Accessibility: the position bar has a text equivalent (`role="img"` with `aria-label`); direction is shown by
the sign, not only by colour.
