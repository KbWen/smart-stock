from typing import Any, Optional

from backend.repositories.indicator_repo import IndicatorRepository
from backend.repositories.score_repo import ScoreRepository
from backend.repositories.stock_repo import StockRepository
from core.ai import get_model_version
from core.data import load_sparklines_from_db
from core.utils import finite_or_none, safe_float


class V4MetaService:
    def __init__(
        self,
        score_repo: Optional[ScoreRepository] = None,
        indicator_repo: Optional[IndicatorRepository] = None,
        stock_repo: Optional[StockRepository] = None,
    ) -> None:
        self.score_repo = score_repo or ScoreRepository()
        self.indicator_repo = indicator_repo or IndicatorRepository()
        self.stock_repo = stock_repo or StockRepository()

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

    def get_meta(
        self,
        requested_pairs: list[tuple[str, str]],
    ) -> dict[str, dict[str, dict[str, Any]]]:
        """
        Build enriched meta payload for a list of tickers.

        Args:
            requested_pairs: Pre-normalized list of (original_ticker, normalized_ticker)
                             tuples produced by the route handler. Caller is responsible
                             for normalization and deduplication (B1 — single-pass).
        """
        # Unique normalized tickers (preserve insertion order for deterministic queries)
        seen: set[str] = set()
        normalized: list[str] = []
        for _, norm in requested_pairs:
            if norm not in seen:
                seen.add(norm)
                normalized.append(norm)

        indicators_map = self.indicator_repo.load_for_tickers(normalized)
        latest_scores = self.score_repo.load_latest_scores_for_tickers(normalized)
        sparklines = load_sparklines_from_db(normalized, days=30)

        data: dict[str, dict[str, Any]] = {}
        for requested_ticker, normalized_ticker in requested_pairs:
            score = latest_scores.get(normalized_ticker, {})
            indicators = indicators_map.get(normalized_ticker, {})

            if score or indicators:
                number = finite_or_none
                macd, macd_signal = number(indicators.get("macd")), number(indicators.get("macd_signal"))
                macd_diff = None if macd is None or macd_signal is None else macd - macd_signal
                rsi, rel_vol = number(indicators.get("rsi")), number(indicators.get("rel_vol"))
            else:
                # Nothing at all is stored: the fixed reply of docs/specs/meta-service-tests.md AC3.
                number = safe_float
                macd_diff, rsi, rel_vol = 0.0, 50.0, 1.0
            ai_prob = score.get("ai_probability")  # keep None when prediction unavailable

            data[requested_ticker] = {
                "total_score": number(score.get("total_score")),
                "trend_score": number(score.get("trend_score")),
                "momentum_score": number(score.get("momentum_score")),
                "volatility_score": number(score.get("volatility_score")),
                "last_price": number(score.get("last_price")),
                "change_percent": number(score.get("change_percent")),
                "ai_prob": ai_prob,
                "signals": {
                    "squeeze": self._to_bool(indicators.get("is_squeeze")),
                    "golden_cross": self._to_bool(indicators.get("kd_cross_flag")),
                    "volume_spike": rel_vol is not None and rel_vol > 1.5,
                    "rsi": rsi,
                    "macd_diff": macd_diff,
                    "rel_vol": rel_vol,
                },
                "updated_at": score.get("updated_at") or indicators.get("updated_at"),
                "model_version": (
                    score.get("model_version")
                    or indicators.get("model_version")
                    or get_model_version()
                ),
                "name": self.stock_repo.get_stock_name(normalized_ticker),
                "sparkline": sparklines.get(normalized_ticker, []),
            }

        return {"data": data}
