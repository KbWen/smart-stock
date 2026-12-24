# Whitepaper: Smart Stock Selector AI Sniper

## Executive Summary

The **Smart Stock Selector** is a specialized quantitative tool designed for the Taiwan Stock Market. It bridges the gap between traditional technical analysis and modern machine learning by focusing on asymmetric risk-reward profiles rather than simple price forecasts.

## 1. Technical Indicators (Rule-Based Engine)

The system calculates a multi-factor "Rise Score" (0-100) based on three pillars:

### A. Trend (40%)

Utilizes Moving Average ribbons (SMA20, SMA60). Full points are awarded when the price exhibits a perfect bullish alignment (Price > SMA20 > SMA60).

### B. Momentum (30%)

* **RSI (14)**: 採用標準的 **Wilder's Smoothing (EWMA)** 方法計算，捕捉更穩健的強弱訊號。
* **KD (Stochastics)**: Uses momentum-zone KD condition where **K > D** and **K < 80** to confirm bullish pressure without overheating.
* **MACD**: Confirms directional strength via signal line divergence.

### C. Volatility & Setup (30%)

* **Bollinger Squeeze**: Detects periods of abnormally low volatility, often preceding explosive moves.
* **Volume Breakout**: Filters for price moves supported by heavy institutional-grade volume (>1.5x MA20).

## 2. The AI Sniper Model (Machine Learning V4 - Ensemble)

The V4 engine moves beyond a single classifier to an **Ensemble Voting** architecture, increasing stability and reducing prediction variance.

The model is trained against an explicit exit rule (see the labels below), so what it learns can be stated in one sentence. It also incorporates the heuristic **Rise Score** (Trend, Momentum, Volatility) as direct features to guide the ensemble with technical expertise.

### Target Labeling (3-Class System)

We label outcomes into three categories (within **20 trading days**). By default (`LABEL_MODE=atr`) the
three barriers are multiples of the stock's own ATR(14); `LABEL_MODE=fixed` uses fixed percentages:

1. **Strong Buy (Class 2)**: Price reaches the upper barrier (**3.0x ATR**, fixed: +15%) BEFORE the stop (**1.5x ATR**, fixed: -5%).
2. **Buy (Class 1)**: Price reaches the lower barrier (**1.8x ATR**, fixed: +10%) BEFORE the stop, but not the upper one.
3. **Hold/Loss (Class 0)**: Any other scenario (hits the stop first, or reaches no barrier within 20 days).

* **Ensemble Learning (V4)**: 結合三種異質模型，採 **等權重投票法 (Equal Weighting 1/3 each)**：
  * **GradientBoosting**: 專注於殘差學習，捕捉複雜的非線性趨勢。
  * **RandomForest**: 採用 200 棵決策樹，增加模型魯棒性。
  * **MLP (Multi-Layer Perceptron)**: (128, 64) 雙層神經網路，挖掘深層特徵關聯。
* **Expert Feature Engineering**: 加入並向量化「Rise Score」 heuristic 分數作為核心輸入。
* **Feature Normalization**: MACD、MACD Hist、ATR% 皆經過價格標準化 (`Indicator / Price`)。
* **Class Weighting**: 針對獲利樣本稀缺 (15.58%) 的特性優化。

### Model Version Control

To ensure strategy consistency and reproducibility, the system implements a strict versioning protocol:

* **Version Tagging**: Every trained model is saved with a timestamped tag (e.g., `v4.1.20231027`).
* **Database Partitioning**: The `stock_scores` table uses a composite primary key `(ticker, model_version)`, allowing multiple model versions to coexist.
* **User Selection**: The frontend includes a "Version Switcher" that allows traders to toggle between the "Latest" model and historical versions to verify performance stability over time.

### AI Sniper Strategy Visualization

```mermaid
graph LR
    subgraph "Sniper Conditions (20 Days, default labels)"
    Price[Current Price] --> Strong["Strong Buy: 3.0x ATR"]
    Price --> Buy["Buy: 1.8x ATR"]
    Price --> Stop["Stop: 1.5x ATR (Loss/Hold)"]
    end
    
    subgraph "Ensemble V4 Consensus"
    GB[Gradient Boosting]
    RF[Random Forest]
    MLP[Neural Network]
    end
    
    GB & RF & MLP --> Vote{Voting & Averaging}
    Vote --> Result[Class 0, 1, 2]
```

## 3. AI 虛擬分析師 (Heuristic Explanation)

To solve the "black box" problem of AI, the system includes an explanation layer that maps technical scores to natural language insights:

* **Trend Analysis**: Interprets SMA slopes to detect "Strong Uptrends" or "Support Tests".
* **Momentum Logic**: Correlates RSI and KD to flag "Overheating" or "Fresh Bounce" scenarios.
* **Form Patterns**: Detects Bollinger Squeezes and Volume spikes to explain the AI's "Signal Strength".

## 4. Data Integrity & "No Look-ahead" Policy

Against overfitting and temporal leakage — **survivorship bias is NOT among these; it is a known unmitigated limitation**, see `docs/DATA_INTEGRITY.md`:

* **Time-Series Splitting**: training uses a chronological split with an embargo of `PRED_DAYS` **trading days** taken from the panel's own calendar (`core/ai/trainer.py:chronological_split`), so a training row's forward-looking label window cannot reach the test set. Until 2026-09-02 that embargo was measured in pooled rows and separated the two sides by 0 trading days on this project's panel.
* **OHLC adjustment basis — a known open issue, not a guarantee**: the per-ticker yfinance path
  (`core/data.py:622,628`) fetches with `auto_adjust=True`, but the bulk path (`core/bulk_history.py:9-11,190`) writes
  **raw** TWSE/TPEX closes, and `stock_history` has no `source` column to distinguish them (`core/data.py:120-131`). A single
  ticker's series can therefore mix both bases, and each splice point turns a dividend or split into
  a fake overnight return that feeds `return_1d`, ATR and the triple-barrier labels. Corporate actions
  specific to Taiwan (減資, rights issues) are not handled at all. Until 2026-09-02 this line asserted
  `auto_adjust=True` as a system-wide property, which has been false since the bulk path shipped.
* **Chronological Sanitization**: Downloaded OHLCV is re-sorted by date and de-duplicated per trading day before persistence.
* **Normalized Features**: All price-based features are relative (percentages) to ensure the model generalizes across different stock price ranges (e.g., a $10 penny stock vs a $1000 blue chip).

### Backtest Result Semantics

* **Candidate Ranking**: Top picks are selected by AI probability at entry (`ai_prob_at_entry`).
* **Best Pick Reporting**: `best_stock` and `best_return` are computed from the **highest realized return** among selected picks, not merely the highest AI rank.

## 5. Conclusion

The Smart Stock Selector shows where a stock stands and makes the rules behind its scores visible. It does not claim an edge: no trained model ships with it, a weak model is labelled as weak on the page, and section 4 names the biases that remain. It is a tool for research and learning, not investment advice.
