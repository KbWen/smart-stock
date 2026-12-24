# Smart Stock — Frontend V4

台灣股市 AI 分析儀表板的現代化前端，使用 React + TypeScript + Vite + Tailwind CSS 打造。

## Tech Stack

- **React 19** + **TypeScript**
- **Vite** (開發/打包)
- **Tailwind CSS** (玻璃擬態深色主題)
- **Recharts 3** (PriceSignalChart — ComposedChart + ReferenceDot)
- **React Router** (頁面路由)
- **Vitest** + **@testing-library/react** (單元測試)

## 主要元件

| 元件 | 說明 |
| :--- | :--- |
| `SniperCard` | 每支股票的主卡片，整合 ScoreBreakdown + PriceSignalChart + AIAnalyst |
| `PriceSignalChart` | 90 天收盤價折線 + 訊號 ReferenceDot（⚡Squeeze / ✦KD 偏多 / ▲Vol Spike） |
| `ScoreBreakdown` | Rise Score 細項 + AI Probability count-up 動畫 (useCountUp hook) |
| `ErrorBoundary` | 全站 Suspense 錯誤邊界，防止單一元件爆炸影響整頁 |
| `useCachedApi` | SWR 風格快取 hook，含 generation counter 防競態 |

## 開發

需要 Node.js 20.19+ 或 22.12+。

```bash
# 安裝依賴（依照 package-lock.json）
npm ci

# 啟動開發伺服器 (需後端 API 運行在 localhost:8000)
npm run dev

# 執行單元測試一次（不加 -- run 則持續監看）
npm run test:unit -- run

# 程式碼檢查
npm run lint

# Production 建置 (包含 tsc -b 嚴格型別檢查)
npm run build
```

## 測試

```bash
# 執行所有單元測試
npm run test:unit -- run

# 覆蓋率 (目標 ≥80% statements)
npm run test:coverage

# Playwright 端對端測試（需先啟動後端與 npm run dev）
npx playwright install chromium
npm run test:e2e
```

## API 端點

前端透過 `useCachedApi` 消費以下後端端點：

| 端點 | 說明 | 快取 TTL |
| :--- | :--- | :---: |
| `GET /api/v4/sniper/candidates` | 排名候選股票列表 | 30s |
| `GET /api/v4/stock/{ticker}` | 單股詳細分析 | 20s |
| `GET /api/v4/stock/{ticker}/history` | 90 天 OHLC + 訊號陣列 | 60s |
| `GET /api/v4/meta` | 清單中各股的訊號與 sparkline | 30s |
