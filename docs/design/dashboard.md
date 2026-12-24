# Dashboard: Freshness, Sync Result and Unknown Values

What the page `/` shows for the rules 5, 6, 10, 11 and 15 of
[`data-freshness-and-failures.md`](../specs/data-freshness-and-failures.md).
Colours, spacing and type come from [`style-guide.md`](../style-guide.md); nothing new is added to them.

## Layout

```
┌ 精選候選 [示範模式 · AI 未訓練] ───────────────────────┐ ┌ 2330 ─────────── 1,000.00 ┐
│ 股價日期 2026-12-23  分數計算於 2026-12-24 07:27        │ │ 台積電         [AI 尚未訓練] │
│                                          [↻ 同步資料庫] │ │        股價日期 2026-12-23   │
│ (sync line: running, ended or refused)                  │ │  分數計算於 2026-12-24 07:27 │
│ (old-price line, yellow)                                │ │ (old-price line, yellow)     │
├──────────┬────────┬────────┬────────┬──────────────────┤ │ scores, signals, chart,      │
│ 代號/名稱 │ 價格   │ 漲跌   │ 評分   │ AI 機率           │ │ technical summary            │
│ [KD 偏多] │   —    │   —    │   —    │ N/A               │ │                              │
└──────────┴────────┴────────┴────────┴──────────────────┘ └──────────────────────────────┘
```

On a wide screen the list shows up to 10 rows and is as high as its rows; the detail card beside it is longer.

At 390 px the list is 460 px high, the two dates stand under each other, the button stays on the right, and the detail card
follows below the list.

## Freshness

| State | Shown |
| :--- | :--- |
| Price date known | `股價日期 2026-12-23` |
| Price date missing (old server, empty database) | `股價日期 —`, and no judgement about old data |
| A newer weekday session has closed (14:00 Taiwan time) | yellow line: 股價更新至 …，之後已有新的交易日 |
| Scores calculated today from old prices | still old: only the price date decides |
| Reload failed, earlier values on screen | red line: 重新載入失敗，畫面上是先前的資料 |

The detail card uses the date of the last bar of that one stock, because a single stock can be behind
the market.

## Sync line

One line, from the end of a sync until the next one starts. A page reload keeps it.

| State | Colour | Text |
| :--- | :--- | :--- |
| Running | green | 正在同步資料 + progress + failed count so far |
| `ok` | green | 上次同步完成，共 N 檔 |
| `partial` | yellow | 上次同步部分完成：N 檔中有 M 檔失敗，那些股票仍是舊資料 |
| `failed` | red | 上次同步失敗 + failed count when there is one |
| Ended, but the server reports no result | grey | 同步已結束，伺服器沒有回報結果 |
| Start refused | red | 同步沒有開始 + reason (`429` has its own text); the line of the last sync stays |
| No sync yet (`null`) | none | nothing |

## Unknown values

- A number that is `null` is `—` (AI probability: `N/A` with the reason in the tooltip). Never `0.0`.
- Unknown values sort last in both directions.
- The signal line of a stock without stored indicators says 指標資料不足, not "no signal".
- Signal names are the same everywhere: 低波壓縮, KD 偏多, 爆量.
- Without a trained model the badge says AI 尚未訓練; 資料不足 is for a stock the model cannot score.
