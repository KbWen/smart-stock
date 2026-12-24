# Stock Detail — Design

Screen: the right-hand card of the Dashboard and of the Technical Scanner (`SniperCard`). Tokens, colours
and spacing: `docs/style-guide.md`.

Order inside the card: header → score → **key levels** → price chart → technical summary.

## Key levels panel

Rules and values: `docs/specs/key-levels.md`. The card is about 360–420 px wide on a desktop and full width on
a phone; nothing in the panel scrolls sideways.

```
┌──────────────────────────────────────────────┐
│ 價位重點                     截至 2026-06-18 │  title 14px semibold / date 12px muted
│                                              │
│ 收盤在月線與季線之上，且月線高於季線。       │  the one sentence (rule 9), 14px
│ 收盤低於 985.0（月線）時，這個排列就不成立。 │
│                                              │
│ 上方最近   1,050.0   60 日高點        +4.2%  │  three rows, prices in mono,
│ 目前收盤   1,008.0                           │  right-aligned columns
│ 下方最近     985.0   月線             −2.3%  │
│                                              │
│ 近一年位置                              72%  │
│ 780.0 ├───────────────●──────┤ 1,100.0       │  track 6px, marker = last close
│                                              │
│ ┌ 月線 ───────┬ 季線 ───────┬ 年線 ───────┐  │  three equal cells
│ │ 985.0       │ 941.2       │ 資料不足     │  │
│ │ +2.3%       │ +7.1%       │ 需 240 日，  │  │
│ │             │             │ 現有 180 日  │  │
│ └─────────────┴─────────────┴─────────────┘  │
│ ┌ 近 5 日 ────┬ 近 20 日 ───┬ 近 60 日 ───┐  │
│ │ +1.2%       │ −3.4%       │ +12.8%      │  │  up red, down green, zero muted
│ └─────────────┴─────────────┴─────────────┘  │
│                                              │
│ 平常一天波動   約 21.5 元（2.1%），一張約 21,500 元 │
│ 最近一日成交量 20 日均量的 1.3 倍            │
│                                              │
│ 關卡是過去的價位與均線，不保證守得住；資料   │  12px muted
│ 可能含除權息缺口。僅供研究，非買賣建議。     │
└──────────────────────────────────────────────┘
```

States:

- Loading: a pulsing block of the panel's height (as the price chart does).
- Failed: "價位重點載入失敗" with a "重試" button; the rest of the card stays.
- No level on a side: "近一年新高，上方沒有關卡" / "近一年新低，下方沒有關卡" when 240 days are stored,
  otherwise "已存資料中沒有更高的關卡" / "已存資料中沒有更低的關卡".
- Value missing: "資料不足" plus the days needed and the days stored.

Accessibility: the position bar has a text equivalent (`role="img"` with `aria-label`); direction is shown by
the sign, not only by colour.
