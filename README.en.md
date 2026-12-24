# Smart Stock 🎯

A technical analysis tool for Taiwan stocks. It shows moving averages, key price levels, average daily move and technical scores for each stock, and it can backtest and compare strategies.

Free and open source, running on your own computer. 15 demo stocks are included, so it works offline after installation. The user interface is in Traditional Chinese.

[繁體中文](README.md) · [Quickstart](#quickstart) · [Update prices](#update-prices) · [Train the AI model](#train-the-ai-model) · [Limitations](#limitations) · [Documentation](#documentation)

> For research and learning only. Not investment advice.

## Features

| Page | What it does |
| :--- | :--- |
| **Dashboard** (儀表板) | Ranks stocks by technical score, with the trend, momentum and volatility parts and the key levels of each stock |
| **Stock radar** (選股雷達) | Compares the candidates in a table and marks the technical signals of each stock |
| **Market breadth** (市場廣度) | Shows the share of stocks in an uptrend and its recent changes |
| **AI backtest** (AI 回測) | Calculates returns on past data for your take-profit, stop-loss and holding period, net of fees, tax and slippage |
| **Strategy lab** (策略實驗室) | Saves strategy settings and compares 2 to 4 strategies side by side |
| **Transparency** (系統透明度) | Shows the data coverage and the state of the model |

The AI backtest and the strategy lab need a [trained AI model](#train-the-ai-model). Everything else works right after installation.

![Dashboard: stocks ranked by technical score on the left, the score and key levels of TSMC on the right](docs/screenshots/dashboard.png)

### Key levels of a stock

Select a stock to see the following. The example is TSMC (2330) in the demo data, on 2026-06-18:

| Item | Example |
| :--- | :--- |
| Moving averages | Closed at NT$2,410, above the 20-day and 60-day averages |
| Nearest level above | NT$2,433.51 (+1.0%) |
| Nearest level below | NT$2,329.67 (−3.3%) |
| Average daily move | About NT$56.7, or NT$56,700 per lot of 1,000 shares |

The panel also shows the position in the one-year range, the volume, and the returns over 5, 20 and 60 days. All numbers are calculated from past prices.

<img src="docs/screenshots/key-levels.png" alt="Key levels of TSMC: close, nearest levels, average daily move, one-year position, averages and returns" width="340">

<details>
<summary>More screens: Transparency, Strategy lab</summary>

These were taken with the full development database.

![System transparency](docs/screenshots/transparency.png)

![Strategy lab](docs/screenshots/strategy-lab.png)

</details>

## Quickstart

**1. Requirements**: Python 3.11+ and Node.js 20.19+ or 22.12+.

**2. Run the install script.** It installs the packages, loads the demo stocks, calculates the technical scores and builds the web page.

```bash
# macOS / Linux
./quickstart.sh

# Windows (PowerShell)
.\quickstart.ps1
```

**3. Start the app**:

```bash
python3 backend/main.py
```

**4. Open the page**: <http://localhost:8000>

You can also start it with `./start.sh` (`start.bat` on Windows), which opens the browser for you.

## Update prices

The demo data is from 2026-06-18. For current prices, sync about 1,800+ listed and OTC stocks. This step is optional and takes longer. Choose one way:

| Way | How | Notes |
| :--- | :--- | :--- |
| Web page | Click 同步資料庫 on the dashboard | Runs in the background, 5 downloads at a time by default (`ThreadPoolExecutor`); the first sync takes about 10–15 minutes |
| Command line | `python backend/main.py --sync` | Same as the web page, suitable for a scheduler |
| Fast backfill | `python scripts/fast_backfill.py --days 180`, then `python backend/recalculate.py` | Uses the daily files of TWSE and TPEX and is faster; prices are not adjusted for dividends |

For daily updates, run `./daily_run.sh` (`daily_run.bat` on Windows). It does three steps in order:

1. Sync the prices
2. Retrain the model
3. Update the technical scores and AI probabilities

## Train the AI model

The AI probability needs a model trained on your computer and shows N/A until then. One command does the download, the training and the calculation:

```bash
python scripts/setup_real_ai.py
```

1. Downloads the price history of the whole market (not adjusted for dividends). This needs a network and takes several minutes or more.
2. Checks the amount of data and trains the model once there is enough. With too little data it skips the training and keeps N/A.
3. Calculates the scores and AI probabilities of all stocks. If the model evaluates as weak, the page shows a notice.

The model averages Gradient Boosting, Random Forest and an MLP. By default the training target sets the take-profit and stop-loss distances from the volatility (ATR) of each stock. Set `LABEL_MODE` to `fixed` and retrain to use +15%, +10% and −5% instead.

To run the full training and evaluation pipeline, use `python scripts/reproduce_pipeline.py`; see [docs/REPRODUCE.md](docs/REPRODUCE.md).

## Limitations

* **Backtests can show better results than real trading**: the training period of the model can overlap the tested period. Training and test data are split 80/20 by time, with a gap of `PRED_DAYS` trading days.
* **Delisted stocks are not included**, so backtests are affected by survivorship bias.
* **Price sources differ**: the sync uses dividend-adjusted prices and the fast backfill uses unadjusted ones. When both are mixed, returns on ex-dividend days are distorted. Capital reductions and rights issues are not adjusted.

See [docs/DATA_INTEGRITY.md](docs/DATA_INTEGRITY.md) for details and how to verify them.

## Architecture

FastAPI and SQLite on the server; React, TypeScript, Vite and Tailwind CSS on the page; pandas and NumPy for the indicators; scikit-learn for the model. Everything runs locally. The only outside services are the sources of the prices.

## Documentation

| Topic | Document |
| :--- | :--- |
| Daily update, training, switching models | [WORKFLOW](docs/WORKFLOW.md) |
| Environment variables and settings | [CONFIGURATION](docs/CONFIGURATION.md) |
| Troubleshooting for start and sync | [Troubleshooting](docs/guides/troubleshooting.md) |
| Architecture and modules | [ARCHITECTURE](docs/ARCHITECTURE.md), [MODULE_GUIDE](docs/MODULE_GUIDE.md) |
| API | [API_CONTRACT](docs/API_CONTRACT.md) |
| Terms | [GLOSSARY](docs/GLOSSARY.md) |
| Changes | [CHANGELOG](CHANGELOG.md) |

## Contributing

Issues and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). For hot reload of the page, start the backend and run `npm run dev` in `frontend/v4`; the address is <http://localhost:5173>.

The project is developed together with AI under the agentic-os governance framework; the rules are in [AGENTS.md](AGENTS.md).

## License

[MIT License](LICENSE)
