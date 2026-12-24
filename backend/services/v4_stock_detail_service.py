import threading
import time
from datetime import datetime, timedelta
from typing import Any, Optional

from fastapi import HTTPException

from backend.repositories.indicator_repo import IndicatorRepository
from backend.repositories.score_repo import ScoreRepository
from backend.repositories.stock_repo import StockRepository
from backend.repositories.system_repo import SystemRepository
from core.ai import get_model_health, predict_prob, get_model_version
from core.ai.common import MIN_FEATURE_ROWS
from core.utils import finite_or_none, safe_float, to_ai_percent


def technical_summary(
    price: Any, indicators: Any, squeeze: bool, volume_spike: bool, score_gap: Optional[str] = None
) -> str:
    """The technical summary: one true sentence per indicator, and none about a missing one.

    `indicators` is the stored row or the last row of a computed frame. The stored row holds 0 for a
    value that could not be computed; an average of 0 is therefore as missing as None.
    """
    price = finite_or_none(price)
    sma_20 = finite_or_none(indicators.get("sma_20"))
    sma_60 = finite_or_none(indicators.get("sma_60"))
    rsi = finite_or_none(indicators.get("rsi"))

    sentences = []
    if price and sma_20 and sma_60:
        if price > sma_20:
            if sma_20 > sma_60:
                sentences.append("強勢多頭：股價站穩 SMA20 與 SMA60 之上。")
            else:
                sentences.append("回穩：股價於 SMA20 上方蓄積動能。")
        elif price < sma_20 and price < sma_60:
            sentences.append("弱勢：股價位於 SMA20 與 SMA60 之下。")
        elif sma_60 < price < sma_20:
            sentences.append("整理：股價位於 SMA20 與 SMA60 之間。")
    if rsi is not None:
        if 40 <= rsi <= 70:
            sentences.append("動能：RSI 位於多方區間（40–70）。")
        elif rsi > 80:
            sentences.append("過熱：RSI 顯示超買。")
    if squeeze:
        sentences.append("壓縮警示：偵測到低波動，醞釀較大行情。")
    elif volume_spike:
        sentences.append("爆量：偵測到大量交易。")

    if sentences:
        return " ".join(sentences)
    if score_gap == "no_price_movement":
        return "近期價格沒有變動，指標無法計算。"
    if rsi is None:
        return "技術指標資料不足，無法產生摘要。"
    return "目前為中性盤整，留意進場訊號。"


class V4StockDetailService:
    def __init__(
        self,
        score_repo: Optional[ScoreRepository] = None,
        indicator_repo: Optional[IndicatorRepository] = None,
        stock_repo: Optional[StockRepository] = None,
        system_repo: Optional[SystemRepository] = None,
        cache_ttl_seconds: int = 300,  # 5 min: reduces redundant DB reads for repeat ticker lookups
    ) -> None:
        self.score_repo = score_repo or ScoreRepository()
        self.indicator_repo = indicator_repo or IndicatorRepository()
        self.stock_repo = stock_repo or StockRepository()
        self.system_repo = system_repo or SystemRepository()
        self.predict_prob = predict_prob
        self.cache_ttl_seconds = cache_ttl_seconds
        self._cache: dict[str, dict[str, Any]] = {}
        self._cache_lock = threading.Lock()

    @staticmethod
    def _to_bool(value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if value is None:
            return False
        if isinstance(value, (int, float)):
            return value != 0
        if isinstance(value, str):
            return value.strip().lower() in {"1", "true", "yes", "y"}
        return False

    @staticmethod
    def _parse_db_datetime(value: Any) -> Optional[datetime]:
        if isinstance(value, datetime):
            return value
        if not isinstance(value, str) or not value.strip():
            return None

        raw = value.strip()
        for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(raw, fmt)
            except ValueError:
                continue
        try:
            return datetime.fromisoformat(raw)
        except ValueError:
            return None

    @classmethod
    def has_fresh_score(cls, db_score: Optional[dict[str, Any]]) -> bool:
        """Whether the stored score is recent enough to be shown instead of a recomputed one."""
        updated_at = cls._parse_db_datetime(db_score.get("updated_at")) if db_score else None
        return updated_at is not None and datetime.now() - updated_at < timedelta(hours=6)

    def _indicators_from_history(self, ticker: str) -> dict[str, Any]:
        """The indicators of the last stored bar, for a stock with a score but no indicators row."""
        from core.indicators_v2 import compute_v4_indicators

        df = self.stock_repo.load_price_history(ticker)
        return {} if df.empty else compute_v4_indicators(df).iloc[-1].to_dict()

    def _stored_score_gap(self, ticker: str, db_score: dict[str, Any]) -> Optional[str]:
        """Why the stored total score is missing. Only then the price history has to be read."""
        if finite_or_none(db_score.get("total_score")) is not None:
            return None
        from core.indicators_v2 import compute_v4_indicators
        from core.rise_score_v2 import calculate_rise_score_v2, score_unavailable_reason

        df = self.stock_repo.load_price_history(ticker)
        if df.empty:
            return None
        return score_unavailable_reason(calculate_rise_score_v2(compute_v4_indicators(df)))

    def clear_cache(self) -> None:
        with self._cache_lock:
            self._cache.clear()

    def _read_cache(self, key: str):
        now = time.time()
        with self._cache_lock:
            item = self._cache.get(key)
            if not item:
                return None
            if item["expires_at"] <= now:
                self._cache.pop(key, None)
                return None
            return item["value"]

    _HISTORY_CACHE_TTL_SECONDS: int = 60   # spec: visual-upgrade-phase1 AC2
    _SPARKLINE_CACHE_TTL_SECONDS: int = 60  # lightweight close-only history for sparklines

    def _write_cache(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        with self._cache_lock:
            self._cache[key] = {
                "value": value,
                "expires_at": time.time() + (ttl if ttl is not None else self.cache_ttl_seconds),
            }

    def get_sparkline(self, ticker: str, days: int = 30) -> list[dict[str, Any]]:
        """Return last `days` close prices only — no indicator computation (fast DB read)."""
        cache_key = f"sparkline:{ticker}"
        cached = self._read_cache(cache_key)
        if cached is not None:
            return cached

        df = self.stock_repo.load_price_history(ticker)
        if df.empty:
            raise HTTPException(status_code=404, detail="Stock not found")

        df = df.tail(days)
        result = []
        for _, row in df.iterrows():
            date_val = row.get("date")
            if hasattr(date_val, "strftime"):
                date_str = date_val.strftime("%Y-%m-%d")
            else:
                date_str = str(date_val)[:10]
            result.append({
                "date": date_str,
                "close": round(safe_float(row.get("close", 0)), 2),
            })

        self._write_cache(cache_key, result, ttl=self._SPARKLINE_CACHE_TTL_SECONDS)
        return result

    def get_stock_history(self, ticker: str, days: int = 90) -> list[dict[str, Any]]:
        cache_key = f"history:{ticker}"
        cached = self._read_cache(cache_key)
        if cached is not None:
            return cached

        from core.indicators_v2 import compute_v4_indicators
        from core.rise_score_v2 import calculate_rise_score_v2

        df = self.stock_repo.load_price_history(ticker)
        if df.empty:
            df = self.stock_repo.fetch_price_history(ticker)
        if df.empty:
            raise HTTPException(status_code=404, detail="Stock not found")

        df = compute_v4_indicators(df)
        df = calculate_rise_score_v2(df)
        df = df.tail(days)

        result = []
        for _, row in df.iterrows():
            date_val = row.get("date")
            if hasattr(date_val, "strftime"):
                date_str = date_val.strftime("%Y-%m-%d")
            else:
                date_str = str(date_val)[:10]
            result.append({
                "date": date_str,
                "close": round(safe_float(row.get("close", 0)), 2),
                "is_squeeze": self._to_bool(row.get("is_squeeze", False)),
                "golden_cross": self._to_bool(row.get("kd_cross_flag", False)),
                "volume_spike": bool(safe_float(row.get("rel_vol", 1.0)) > 1.5),
            })

        self._write_cache(cache_key, result, ttl=self._HISTORY_CACHE_TTL_SECONDS)
        return result

    def get_stock_detail(self, ticker: str) -> dict[str, Any]:
        cache_version = self.system_repo.get_sync_epoch()
        cache_key = f"v4_stock_detail:{ticker}:sync={cache_version}"
        cached = self._read_cache(cache_key)
        if cached is not None:
            return cached

        db_score = self.score_repo.get_latest_score(ticker)
        cached_indicators = self.indicator_repo.load_for_ticker(ticker)
        # Qualify the AI probability at the point it is shown (epic #3 honesty):
        # cheap (cached version + models_history.json, no model load). Guarded so a
        # corrupt models_history.json can NEVER 500 the primary detail path — a
        # diagnostics helper must degrade honestly, not take down the panel.
        try:
            model_health = get_model_health()
        except Exception:
            model_health = {"status": "unavailable", "version": "unknown",
                            "message": "AI 模型健康資訊暫時無法取得。"}

        if self.has_fresh_score(db_score):
            if not cached_indicators:
                cached_indicators = self._indicators_from_history(ticker)
            price = finite_or_none(db_score.get("last_price"))
            ai_prob = db_score.get("ai_probability")  # keep None when unavailable
            squeeze_flag = self._to_bool(cached_indicators.get("is_squeeze"))
            golden_cross_flag = self._to_bool(cached_indicators.get("kd_cross_flag"))
            volume_spike_flag = safe_float(cached_indicators.get("rel_vol")) > 1.5
            score_gap = self._stored_score_gap(ticker, db_score)

            response = {
                "ticker": ticker,
                "name": self.stock_repo.get_stock_name(ticker),
                "price": price,
                "updated_at": db_score.get("updated_at"),
                "rise_score_breakdown": {
                    "total": finite_or_none(db_score.get("total_score"), 1),
                    "trend": finite_or_none(db_score.get("trend_score"), 1),
                    "momentum": finite_or_none(db_score.get("momentum_score"), 1),
                    "volatility": finite_or_none(db_score.get("volatility_score"), 1),
                },
                "score_unavailable_reason": score_gap,
                "ai_probability": to_ai_percent(ai_prob),
                # This branch does not load the price history of a stock with stored
                # indicators (a test asserts it must not), so the cause of a missing number
                # is unknown here rather than guessed. The recompute branch below names it.
                "ai_unavailable_reason": None,
                "analyst_summary": technical_summary(
                    price, cached_indicators, squeeze_flag, volume_spike_flag, score_gap
                ),
                "signals": {
                    "squeeze": squeeze_flag,
                    "golden_cross": golden_cross_flag,
                    "volume_spike": volume_spike_flag,
                },
                "model_health": model_health,
            }
            self._write_cache(cache_key, response)
            return response

        from core.indicators_v2 import compute_v4_indicators
        from core.rise_score_v2 import calculate_rise_score_v2, score_unavailable_reason

        df = self.stock_repo.load_price_history(ticker)
        if df.empty:
            df = self.stock_repo.fetch_price_history(ticker)
        if df.empty:
            raise HTTPException(status_code=404, detail="Stock not found")

        df = compute_v4_indicators(df)
        df = calculate_rise_score_v2(df)
        latest = df.iloc[-1]
        score_gap = score_unavailable_reason(df)

        ai_result = self.predict_prob(df)
        ai_prob = None  # None = prediction unavailable (rendered as N/A, not a fake 0.0)
        if isinstance(ai_result, dict):
            ai_prob = ai_result.get("prob")
        elif isinstance(ai_result, float):
            ai_prob = ai_result

        # Why there is no number, when it can be attributed to this stock's data. An absent or
        # unloadable model is reported by model_health and is NOT relabelled as a data problem.
        ai_unavailable_reason = None
        if ai_prob is None and len(df) < MIN_FEATURE_ROWS and get_model_version() != "unknown":
            ai_unavailable_reason = "insufficient_history"

        # All from the same bar as the scores: a stored indicators row can be older than this frame.
        squeeze_flag = self._to_bool(latest.get("is_squeeze"))
        golden_cross_flag = self._to_bool(latest.get("kd_cross_flag"))
        volume_spike_flag = safe_float(latest.get("rel_vol")) > 1.5
        price = finite_or_none(latest["close"])

        response = {
            "ticker": ticker,
            "name": self.stock_repo.get_stock_name(ticker),
            "price": price,
            "updated_at": db_score.get("updated_at") if db_score else None,
            "rise_score_breakdown": {
                "total": finite_or_none(latest["total_score_v2"], 1),
                "trend": finite_or_none(latest["trend_score_v2"], 1),
                "momentum": finite_or_none(latest["momentum_score_v2"], 1),
                "volatility": finite_or_none(latest["volatility_score_v2"], 1),
            },
            "score_unavailable_reason": score_gap,
            "ai_probability": to_ai_percent(ai_prob),
            "ai_unavailable_reason": ai_unavailable_reason,
            "analyst_summary": technical_summary(price, latest, squeeze_flag, volume_spike_flag, score_gap),
            "signals": {
                "squeeze": squeeze_flag,
                "golden_cross": golden_cross_flag,
                "volume_spike": volume_spike_flag,
            },
            "model_health": model_health,
        }
        self._write_cache(cache_key, response)
        return response
