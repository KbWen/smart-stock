# Data Dictionary & API Contract

## 1. Database Schema (`storage.db`)

### Table: `stock_history` (Daily OHLCV)

Stores raw daily price data fetched from Yahoo Finance (TW/TWO).

| Column | Type | Description |
| :--- | :--- | :--- |
| `ticker` | TEXT (PK) | Stock symbol (e.g., `2330.TW`) |
| `date` | DATE (PK) | Trading date (YYYY-MM-DD) |
| `open` | REAL | Opening price |
| `high` | REAL | Highest price |
| `low` | REAL | Lowest price |
| `close` | REAL | Closing price (Adjusted Close) |
| `volume` | INTEGER | Trading volume |

### Table: `stock_scores` (Analysis Results)

Stores the latest analysis scores, AI predictions, and strategy signals.

| Column | Type | Description |
| :--- | :--- | :--- |
| `ticker` | TEXT (PK) | Stock symbol |
| `total_score` | REAL | Composite Rise Score (0-100) |
| `trend_score` | REAL | Trend component (max 40) |
| `momentum_score` | REAL | Momentum component (max 30) |
| `volatility_score` | REAL | Volatility/Setup component (max 30) |
| `last_price` | REAL | Latest closing price |
| `change_percent` | REAL | Daily percentage change |
| `ai_probability` | REAL | Ensemble AI Win Probability (0.0 - 1.0) |
| `model_version` | TEXT (PK) | Version of the model used (Part of Composite PK) |
| `updated_at` | TIMESTAMP | Last calculation timestamp |

### Table: `stock_indicators` (Cached Features)

Stores the latest calculated technical indicators to speed up scanning.

| Column | Type | Description |
| :--- | :--- | :--- |
| `ticker` | TEXT (PK) | Stock symbol |
| `rsi` | REAL | Relative Strength Index (14) |
| `macd` | REAL | MACD Line (12, 26) |
| `macd_signal` | REAL | MACD Signal Line (9) |
| `ema_20` | REAL | 20-day Exponential Moving Average |
| `ema_50` | REAL | 50-day Exponential Moving Average |
| `sma_20` | REAL | 20-day Simple Moving Average |
| `sma_60` | REAL | 60-day Simple Moving Average |
| `k_val` | REAL | Stochastic K (9, 3) |
| `d_val` | REAL | Stochastic D (9, 3) |
| `atr` | REAL | Average True Range (14) |
| `bb_width` | REAL | Bollinger Band Width |
| `rel_vol` | REAL | Volume divided by its 20-day average |
| `is_squeeze` | INTEGER | 1 when `bb_width` is in the lowest 20% of the last 60 days |
| `kd_cross_flag` | INTEGER | 1 when K > D and K < 80 ("KD bullish") |
| `model_version` | TEXT | Version of the model used |
| `updated_at` | TIMESTAMP | Last calculation timestamp |

---

## 2. Technical Indicators & Rise Score

### Indicators

- **RSI**: 14-period Relative Strength Index. >75 Overbought, <25 Oversold.
- **MACD**: EMA(12) - EMA(26). Bullish when MACD > Signal.
- **KD**: Stochastic Oscillator (9,3,3). "KD bullish" (KD 偏多, `kd_cross_flag`) on every day with K > D and K < 80: a state, not a crossing.
- **Bollinger Bands**: 20-period SMA +/- 2 STD.
  - `bb_width`: (Upper - Lower) / SMA. Squeeze when it is in the lowest 20% of the last 60 days.
  - `bb_percent`: Position within bands (0=Lower, 1=Upper).
- **ATR**: 14-period Average True Range. Volatility measure.
- **Vol MA**: 20-period Volume Moving Average.

### Rise Score (0-100)

A heuristic score combining three factors:

1. **Trend (40pts)**
    - Price > SMA20 > SMA60 (+20)
    - SMA20 Sloping Up (+10)
    - SMA60 Sloping Up (+10)
2. **Momentum (30pts)**
    - RSI 40-70 (+15), RSI 70-80 (+7)
    - MACD above its signal line (+5)
    - KD bullish (+10)
3. **Volatility (30pts)**
    - BB Width in the lowest 20% of the last 60 days (+15)
    - Volume > 1.5x MA20 (+10)
    - Price in the lowest 30% of the bands (+5)

---

## 3. API Metrics & Contracts

### Enpoints

#### `GET /api/top_picks?sort=score|ai`

Returns sorted list of stocks.

**Response JSON:**

```json
[
  {
    "ticker": "2330.TW",
    "name": "台積電",
    "total_score": 85.5,
    "ai_probability": 0.72,
    "last_price": 580.0,
    "change_percent": 1.5,
    "last_sync": "2023-10-27 13:30:00"
  }
]
```

#### `GET /api/stock/{ticker}`

Returns detailed analysis.

**Response JSON:**

```json
{
  "ticker": "2330.TW",
  "name": "台積電",
  "price": 580.0,
  "change": 1.5,
  "score": {
      "total_score": 85,
      "trend_score": 40,
      "momentum_score": 30,
      "analysis": { "trend": "...", "setup": "..." }
  },
  "ai_probability": 0.72,
  "indicators": {
      "rsi": 65.4,
      "macd": 2.1,
      "k": 78,
      "d": 72
  }
}
```

#### `POST /api/smart_scan`

Body: `["high_ai", "vol_surge"]`

**Response JSON:**

```json
[
  {
    "ticker": "2330.TW",
    "name": "台積電",
    "ai_probability": 0.75,
    "matches": ["high_ai"]
  }
]
```
