from typing import Any

from backend.routes.sync import get_sync_status_snapshot
from core.data import get_db_connection
from core.logger import setup_logger

logger = setup_logger("backend.system")


class SystemRepository:
    def get_sync_status(self) -> dict[str, Any]:
        return get_sync_status_snapshot()

    def get_sync_epoch(self) -> int:
        return int(self.get_sync_status().get("sync_epoch", 0))

    def check_db_health(self) -> tuple[str, str]:
        conn = None
        try:
            conn = get_db_connection()
            conn.execute("SELECT 1")
            return "ok", "connected"
        except Exception as e:
            logger.error("Database health check failed: %s", e)
            return "error", "disconnected"
        finally:
            if conn:
                conn.close()
