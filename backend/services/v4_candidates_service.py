import threading
import time
from typing import Any, Optional

from backend.repositories.indicator_repo import IndicatorRepository
from backend.repositories.score_repo import ScoreRepository, requested_version
from backend.repositories.stock_repo import StockRepository
from backend.repositories.system_repo import SystemRepository
from core.ai import predict_prob
from core.logger import setup_logger
from core.utils import finite_or_none, safe_float, to_ai_percent


def _signals(squeeze: Any, golden_cross: Any, rel_vol: Any) -> dict[str, bool]:
    return {
        "squeeze": bool(safe_float(squeeze)),
        "golden_cross": bool(safe_float(golden_cross)),
        "volume_spike": safe_float(rel_vol) > 1.5,
    }


def _has_v2_scores(row: dict[str, Any]) -> bool:
    """Whether the stored scores come from the current formula. "unknown" is what a sync without a
    trained model writes: the same scores, only without an AI probability."""
    version = row.get("model_version") or ""
    return version.startswith("v4") or version == "unknown"


class V4CandidatesService:
    def __init__(
        self,
        score_repo: Optional[ScoreRepository] = None,
        indicator_repo: Optional[IndicatorRepository] = None,
        stock_repo: Optional[StockRepository] = None,
        system_repo: Optional[SystemRepository] = None,
        cache_ttl_seconds: int = 60,
    ) -> None:
        self.score_repo = score_repo or ScoreRepository()
        self.indicator_repo = indicator_repo or IndicatorRepository()
        self.stock_repo = stock_repo or StockRepository()
        self.system_repo = system_repo or SystemRepository()
        self.cache_ttl_seconds = cache_ttl_seconds
        self.logger = setup_logger("backend.stock")
        self._cache: dict[str, dict[str, Any]] = {}
        self._cache_lock = threading.Lock()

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

    def _write_cache(self, key: str, value: Any) -> None:
        now = time.time()
        with self._cache_lock:
            # Entries that are never asked for again would otherwise stay for good.
            for old_key in [k for k, item in self._cache.items() if item["expires_at"] <= now]:
                del self._cache[old_key]
            self._cache[key] = {
                "value": value,
                "expires_at": now + self.cache_ttl_seconds,
            }

    def get_candidates(self, limit: int = 50, sort: str = "score", version: Optional[str] = None) -> list[dict[str, Any]]:
        version = requested_version(version)
        cache_version = self.system_repo.get_sync_epoch()
        cache_key = f"v4_candidates:limit={limit}:sort={sort}:version={version or 'latest'}:sync={cache_version}"
        cached = self._read_cache(cache_key)
        if cached is not None:
            return cached

        start_ts = time.time()
        raw_candidates = self.score_repo.get_top_scores(limit=limit * 2, sort_by=sort, version=version)
        indicators_map = self.indicator_repo.load_for_tickers([c["ticker"] for c in raw_candidates])

        results: list[dict[str, Any]] = []
        fallback_errors = 0
        for c in raw_candidates:
            ticker = c["ticker"]

            if _has_v2_scores(c):
                indicators = indicators_map.get(ticker)
                stored = indicators or {}
                macd, macd_signal = finite_or_none(stored.get("macd")), finite_or_none(stored.get("macd_signal"))
                results.append(
                    {
                        "ticker": ticker,
                        "name": self.stock_repo.get_stock_name(ticker),
                        "price": finite_or_none(c.get("last_price"), 2),
                        "change_percent": finite_or_none(c.get("change_percent"), 2),
                        "rise_score": finite_or_none(c["total_score"], 1),
                        "ai_prob": to_ai_percent(c.get("ai_probability")),
                        "trend": finite_or_none(c["trend_score"], 1),
                        "momentum": finite_or_none(c["momentum_score"], 1),
                        "volatility": finite_or_none(c["volatility_score"], 1),
                        "rsi_14": finite_or_none(stored.get("rsi"), 1),
                        "macd_diff": None if macd is None or macd_signal is None else round(macd - macd_signal, 2),
                        "volume_ratio": finite_or_none(stored.get("rel_vol"), 2),
                        "signals": _signals(
                            stored.get("is_squeeze"), stored.get("kd_cross_flag"), stored.get("rel_vol")
                        ) if indicators else None,
                        "updated_at": c.get("updated_at"),
                    }
                )
                if len(results) >= limit:
                    break
                continue

            df = self.stock_repo.load_price_history(ticker)
            if df.empty or len(df) < 60:
                continue
            try:
                from core.indicators_v2 import compute_v4_indicators
                from core.rise_score_v2 import calculate_rise_score_v2

                df = compute_v4_indicators(df)
                df = calculate_rise_score_v2(df)
                latest = df.iloc[-1]
                ai_result = predict_prob(df, version=version)
                ai_prob = ai_result.get("prob") if isinstance(ai_result, dict) else ai_result

                results.append(
                    {
                        "ticker": ticker,
                        "name": self.stock_repo.get_stock_name(ticker),
                        "price": finite_or_none(latest["close"], 2),
                        "change_percent": finite_or_none(
                            (latest["close"] - df.iloc[-2]["close"]) / df.iloc[-2]["close"] * 100, 2
                        ),
                        "rise_score": finite_or_none(latest["total_score_v2"], 1),
                        "ai_prob": to_ai_percent(ai_prob),
                        "trend": finite_or_none(latest["trend_score_v2"], 1),
                        "momentum": finite_or_none(latest["momentum_score_v2"], 1),
                        "volatility": finite_or_none(latest["volatility_score_v2"], 1),
                        "rsi_14": finite_or_none(latest.get("rsi"), 1),
                        "macd_diff": finite_or_none(latest.get("macd_hist"), 2),
                        "volume_ratio": finite_or_none(latest.get("rel_vol"), 2),
                        "signals": _signals(
                            latest.get("is_squeeze"), latest.get("kd_cross_flag"), latest.get("rel_vol")
                        ),
                        "updated_at": c.get("updated_at"),
                    }
                )
            except Exception as e:
                fallback_errors += 1
                if fallback_errors <= 10:
                    self.logger.warning("Fallback candidate recompute failed", extra={"ticker": ticker, "error": str(e)})
                continue
            if len(results) >= limit:
                break

        elapsed_ms = round((time.time() - start_ts) * 1000, 2)
        self.logger.info(
            "Built v4 candidates payload",
            extra={
                "requested_limit": limit,
                "selected": len(results),
                "raw_count": len(raw_candidates),
                "elapsed_ms": elapsed_ms,
            },
        )
        self._write_cache(cache_key, results)
        return results
