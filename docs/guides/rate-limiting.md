# Rate Limiting Guide

> **Feature**: Per-IP rate limiting via SlowAPI
> **Added**: v4 security hardening (PR#4, 2026-03-19)
> **Relevant files**: `backend/limiter.py`, `backend/routes/*.py`, `backend/main.py`

---

## Overview

Smart Stock 使用 [SlowAPI](https://github.com/laurentS/slowapi)（基於 `limits` 套件）對高成本的 API 端點實施 per-IP rate limiting，防止資料爬取與 DoS 攻擊。限制以 `@limiter.limit` 裝飾器逐一宣告在端點上，沒有使用 middleware：**沒有裝飾器的端點就沒有限制**。

---

## Rate Limit 設定

| 端點 | 方法 | 限制 | 變數 |
|------|------|------|------|
| `/api/v4/sniper/candidates` | GET | 60 次/分鐘 | `_RATE_CANDIDATES` |
| `/api/v4/meta` | GET | 30 次/分鐘 | `_RATE_META` |
| `/api/backtest` | GET | 20 次/分鐘 | `_RATE_BACKTEST` |
| `/api/sync` | POST | 5 次/分鐘 | （直接寫在裝飾器） |
| `/api/transparency` | GET | 10 次/分鐘 | `_RATE_TRANSPARENCY` |
| `/api/strategies` 的讀取與寫入 | 全部 | 各 30 次/分鐘 | `_RATE_STRATEGY` |
| `/api/strategies/compare` | GET | 5 次/分鐘 | `_RATE_COMPARE` |

設定位置：各端點所在的 `backend/routes/*.py`，例如 `backend/routes/stock.py`

```python
_RATE_CANDIDATES = "60/minute"
_RATE_META       = "30/minute"
_RATE_BACKTEST   = "20/minute"
```

---

## 架構

### limiter.py

```python
# backend/limiter.py
from slowapi import Limiter

limiter = Limiter(key_func=client_identity)
```

- `key_func=client_identity`：以**客戶端位址**為限速金鑰。直連部署時就是連線位址；
  設定 `TRUSTED_PROXY_COUNT > 0` 時，改從 `X-Forwarded-For` **由右往左**數該跳數取值。
  預設 `0`，行為與加入此設定前完全相同。
- **反向代理後面務必設定 `TRUSTED_PROXY_COUNT`**，否則所有使用者共用同一個限速桶，
  正常使用者會拿到別人用掉的 `429`；但**設得比實際代理數多更危險** —— 那會讓呼叫端
  自己挑選身分。兩個方向都寫在 `docs/CONFIGURATION.md` §Deployment Behind a Reverse Proxy。
- 計數器存於 in-memory（單機部署）

### main.py 掛載

```python
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from backend.limiter import limiter

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
```

### 端點宣告

```python
@router.get("/api/v4/sniper/candidates")
@limiter.limit(_RATE_CANDIDATES)
def get_v4_candidates(request: Request, ...):
    ...
```

> **注意**：`request: Request` 參數是 SlowAPI 運作的必要條件，缺少時 rate limiting 不會生效。

---

## 限速觸發行為

超過限制時，回傳：

```
HTTP/1.1 429 Too Many Requests
Content-Type: application/json

{"error": "Rate limit exceeded: 60 per 1 minute"}
```

回應沒有 `Retry-After` 標頭；最多等一分鐘就會恢復。

---

## 測試

### 手動測試（curl 壓測）

```bash
# 快速發送超過限制的請求，確認 429 觸發
for i in $(seq 1 65); do
  curl -s -o /dev/null -w "%{http_code}\n" \
    http://localhost:8000/api/v4/sniper/candidates
done
# 前 60 個應回傳 200，第 61 個起回傳 429
```

```bash
# backtest 端點（限制 20/min）
for i in $(seq 1 25); do
  curl -s -o /dev/null -w "%{http_code}\n" \
    "http://localhost:8000/api/backtest?days=7"
done
```

### 單元測試（FastAPI TestClient）

所有 `TestClient` 請求共用同一個 key，計數也會跨測試累積；測試前後呼叫 `limiter.reset()` 即可歸零。驗證限制本身，就送出超過上限的請求：

```python
from fastapi.testclient import TestClient
from backend.limiter import limiter
from backend.main import app

def test_transparency_is_rate_limited():
    limiter.reset()
    client = TestClient(app)
    codes = [client.get("/api/transparency").status_code for _ in range(11)]
    assert codes == [200] * 10 + [429]
    limiter.reset()
```

### pytest 中停用 rate limiting

若測試需要高頻呼叫，把 limiter 關掉即可。（裝飾器在 import 時就已套用，事後 patch `limiter.limit` 沒有作用。）

```python
@pytest.fixture
def no_rate_limit(monkeypatch):
    from backend.limiter import limiter
    monkeypatch.setattr(limiter, "enabled", False)
```

---

## 調整限制

修改 `backend/routes/stock.py` 中的常數：

```python
_RATE_CANDIDATES = "120/minute"  # 放寬候選股列表
_RATE_META       = "60/minute"   # 放寬 meta 查詢
_RATE_BACKTEST   = "10/minute"   # 收緊回測（高成本）
```

> **注意**：目前 rate limit 狀態存於 in-memory。若要橫向擴展（多 instance），需切換至 Redis backend：
> ```python
> Limiter(key_func=client_identity, storage_uri="redis://localhost:6379")
> ```

---

## 相關文件

- [SlowAPI 官方文件](https://github.com/laurentS/slowapi)
- `backend/limiter.py` — limiter 實例
- `backend/routes/*.py` — rate limit 裝飾器使用
- `docs/API_CONTRACT.md` — 完整 API 規格
