# Smart Stock 智慧選股 🎯

台股技術分析工具，整理個股的均線位置、關鍵價位、每日波動與技術分數，並提供策略回測與比較。

免費開源，在自己的電腦上執行。內建 15 檔示範股票，安裝後可離線使用。

[English](README.en.md) · [快速開始](#快速開始) · [更新股價](#更新股價) · [訓練 AI 模型](#訓練-ai-模型) · [使用限制](#使用限制) · [文件](#文件)

> 本專案供研究與學習使用，不構成投資建議。

## 主要功能

| 頁面 | 功能 |
| :--- | :--- |
| **儀表板** | 依技術分數排序股票，顯示趨勢、動能、波動三項分數與個股的價位重點 |
| **選股雷達** | 以表格比較候選股，標示每檔股票出現的技術訊號 |
| **市場廣度** | 顯示多頭股票的比例與近期變化 |
| **AI 回測** | 設定停利、停損與持有天數，以歷史資料計算報酬；已扣除手續費、證交稅與滑價 |
| **策略實驗室** | 儲存策略參數，並排比較 2 到 4 組策略 |
| **系統透明度** | 顯示資料涵蓋範圍與模型狀態 |

AI 回測與策略實驗室需要先[訓練 AI 模型](#訓練-ai-模型)，其他功能安裝後即可使用。

![儀表板：左側是依技術分數排序的股票清單，右側是台積電的分數與價位重點](docs/screenshots/dashboard.png)

### 個股價位重點

點選一檔股票後，頁面會顯示以下資訊。範例為示範資料中的台積電（2330），日期為 2026-06-18：

| 項目 | 範例 |
| :--- | :--- |
| 均線位置 | 收盤價 2,410 元，高於月線與季線 |
| 上方最近價位 | 2,433.51 元（+1.0%） |
| 下方最近價位 | 2,329.67 元（−3.3%） |
| 平均每日波動 | 約 56.7 元，每張約 56,700 元 |

另外也包含近一年的股價位置、成交量，以及近 5、20、60 日的漲跌幅。所有數字皆由歷史股價計算。

<img src="docs/screenshots/key-levels.png" alt="價位重點：台積電的收盤價、上下最近價位、平均每日波動、近一年位置、均線與漲跌幅" width="340">

<details>
<summary>更多畫面：系統透明度、策略實驗室</summary>

以下畫面使用完整的開發資料庫拍攝。

![系統透明度](docs/screenshots/transparency.png)

![策略實驗室](docs/screenshots/strategy-lab.png)

</details>

## 快速開始

**1. 準備環境**：Python 3.11+，以及 Node.js 20.19+ 或 22.12+。

**2. 執行安裝腳本**：安裝套件、載入示範股票、計算技術分數並建置網頁。

```bash
# macOS / Linux
./quickstart.sh

# Windows (PowerShell)
.\quickstart.ps1
```

**3. 啟動程式**：

```bash
python3 backend/main.py
```

**4. 開啟網頁**：<http://localhost:8000>

也可以用 `./start.sh`（Windows 為 `start.bat`）啟動，程式會自動開啟瀏覽器。

## 更新股價

示範資料的日期為 2026-06-18。需要最新行情時，可同步上市與上櫃約 1,800+ 檔股票。這是選用步驟，所需時間較長，請選擇其中一種方式：

| 方式 | 操作 | 說明 |
| :--- | :--- | :--- |
| 網頁 | 在儀表板點選「同步資料庫」 | 於背景執行，預設同時下載 5 檔（`ThreadPoolExecutor`），首次約 10–15 分鐘 |
| 命令列 | `python backend/main.py --sync` | 與網頁同步相同，適合搭配排程 |
| 快速回補 | `python scripts/fast_backfill.py --days 180`，再執行 `python backend/recalculate.py` | 使用證交所與櫃買中心的每日資料，速度較快；股價未還原除權息 |

每日更新可執行 `./daily_run.sh`（Windows 為 `daily_run.bat`），依序完成三個步驟：

1. 同步股價
2. 重新訓練模型
3. 更新技術分數與 AI 機率

## 訓練 AI 模型

AI 機率需要先在本機訓練模型，訓練前顯示為 N/A。執行以下指令即可完成下載、訓練與計算：

```bash
python scripts/setup_real_ai.py
```

1. 下載全市場歷史股價（未還原除權息），需要網路，約需數分鐘以上。
2. 檢查資料量，達到最低需求後開始訓練；資料不足時略過訓練，維持 N/A。
3. 重新計算所有股票的分數與 AI 機率。模型評估結果偏弱時，頁面會顯示提示。

模型取 Gradient Boosting、Random Forest 與 MLP 三種演算法的平均結果。訓練目標預設依個股波動度（ATR）計算停利與停損距離；將 `LABEL_MODE` 設為 `fixed` 並重新訓練，即改用固定的 +15%、+10% 與 −5%。

完整的訓練與評估流程可執行 `python scripts/reproduce_pipeline.py`，說明見 [docs/REPRODUCE.md](docs/REPRODUCE.md)。

## 使用限制

* **回測結果可能高於實際表現**：模型的訓練期間可能與回測期間重疊。訓練與測試資料依時間切分為 80/20，兩者相隔 `PRED_DAYS` 個交易日。
* **不包含已下市股票**：回測結果會受存活者偏差影響。
* **股價來源不同**：逐檔同步使用還原股價，快速回補使用未還原股價；兩者混用時，除權息日的漲跌幅會失真。減資與增資尚未調整。

詳細說明與驗證方法見 [docs/DATA_INTEGRITY.md](docs/DATA_INTEGRITY.md)。

## 技術架構

後端是 FastAPI 與 SQLite，前端是 React、TypeScript、Vite 與 Tailwind CSS，指標計算使用 pandas 與 NumPy，模型使用 scikit-learn。

```mermaid
graph LR
    A[逐檔下載<br>yfinance / twstock] --> C[(storage.db)]
    B[逐日批次<br>TWSE / TPEX] --> C
    C --> D[技術分析]
    C --> E[AI 模型]
    D --> F[FastAPI]
    E --> F
    F --> G[網頁]
```

## 文件

| 主題 | 文件 |
| :--- | :--- |
| 每日更新、重新訓練、切換模型版本 | [WORKFLOW](docs/WORKFLOW.md) |
| 環境變數與設定 | [CONFIGURATION](docs/CONFIGURATION.md) |
| 啟動與同步問題排解 | [Troubleshooting](docs/guides/troubleshooting.md) |
| 系統架構與模組 | [ARCHITECTURE](docs/ARCHITECTURE.md)、[MODULE_GUIDE](docs/MODULE_GUIDE.md) |
| API | [API_CONTRACT](docs/API_CONTRACT.md) |
| 名詞解釋 | [GLOSSARY](docs/GLOSSARY.md) |
| 更新紀錄 | [CHANGELOG](CHANGELOG.md) |

## 參與開發

歡迎提出 issue 與 PR，流程見 [CONTRIBUTING.md](CONTRIBUTING.md)。修改前端時可以開啟熱重載：先啟動後端，再到 `frontend/v4` 執行 `npm run dev`，網址是 <http://localhost:5173>。

本專案以 agentic-os 治理框架與 AI 協作開發，規範見 [AGENTS.md](AGENTS.md)。

## 授權

[MIT License](LICENSE)
