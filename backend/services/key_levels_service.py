import threading
import time
from typing import Any, Optional

from fastapi import HTTPException

from backend.repositories.stock_repo import StockRepository
from backend.repositories.system_repo import SystemRepository
from core.key_levels import compute_key_levels


class KeyLevelsService:
    _CACHE_MAX_ENTRIES: int = 256

    def __init__(
        self,
        stock_repo: Optional[StockRepository] = None,
        system_repo: Optional[SystemRepository] = None,
        cache_ttl_seconds: int = 60,  # spec: key-levels, Interface
    ) -> None:
        self.stock_repo = stock_repo or StockRepository()
        self.system_repo = system_repo or SystemRepository()
        self.cache_ttl_seconds = cache_ttl_seconds
        self._cache: dict[str, dict[str, Any]] = {}
        self._cache_lock = threading.Lock()

    def clear_cache(self) -> None:
        with self._cache_lock:
            self._cache.clear()

    def _read_cache(self, key: str) -> Optional[dict[str, Any]]:
        with self._cache_lock:
            item = self._cache.get(key)
            if not item or item["expires_at"] <= time.time():
                return None
            return item["value"]

    def _write_cache(self, key: str, value: dict[str, Any]) -> None:
        with self._cache_lock:
            # Every entry has the same lifetime, so the first key is always the oldest.
            self._cache.pop(key, None)
            while len(self._cache) >= self._CACHE_MAX_ENTRIES:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = {"value": value, "expires_at": time.time() + self.cache_ttl_seconds}

    def get_key_levels(self, ticker: str) -> dict[str, Any]:
        """Key levels from stored prices only; unlike the detail endpoint it never fetches."""
        cache_key = f"key_levels:{ticker}:sync={self.system_repo.get_sync_epoch()}"
        cached = self._read_cache(cache_key)
        if cached is not None:
            return cached

        levels = compute_key_levels(self.stock_repo.load_price_history(ticker))
        if levels is None:
            raise HTTPException(status_code=404, detail="Stock not found")

        response = {"ticker": ticker, **levels}
        self._write_cache(cache_key, response)
        return response
