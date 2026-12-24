from typing import Any, Optional

from core.data import (
    get_db_connection,
    get_display_model_version,
    get_latest_score_for_ticker,
    get_top_scores_from_db,
    save_score_to_db,
)


def requested_version(version: Optional[str]) -> Optional[str]:
    """The version to filter by. "latest" and an empty one are no version: no row is stored under them."""
    return None if not version or version == "latest" else version


class ScoreRepository:
    def get_top_scores(self, limit: int, sort_by: str, version: Optional[str] = None) -> list[dict[str, Any]]:
        return get_top_scores_from_db(limit=limit, sort_by=sort_by, version=requested_version(version))

    def get_latest_score(self, ticker: str, model_version: Optional[str] = None) -> Optional[dict[str, Any]]:
        return get_latest_score_for_ticker(ticker, model_version=model_version)

    def save_score(
        self,
        ticker: str,
        score_payload: dict[str, Any],
        ai_prob: Optional[float] = None,
        model_version: Optional[str] = None,
    ) -> None:
        save_score_to_db(ticker, score_payload, ai_prob=ai_prob, model_version=model_version)

    def load_latest_scores_for_tickers(self, tickers: list[str]) -> dict[str, dict[str, Any]]:
        """The stored scores of each ticker, from the set that lists and market status show."""
        if not tickers:
            return {}

        conn = get_db_connection()
        try:
            placeholders = ",".join(["?"] * len(tickers))
            # The candidate list merges these parts into its own rows, so they have to come from the
            # set of scores the list shows. A stock that set does not hold gets its newest row.
            query = f"""
            SELECT * FROM stock_scores
            WHERE ticker IN ({placeholders})
            ORDER BY (model_version = ?) DESC, updated_at DESC, rowid DESC
        """
            rows = conn.execute(query, [*tickers, get_display_model_version(conn)]).fetchall()
            result: dict[str, dict[str, Any]] = {}
            for row in rows:
                row_dict = dict(row)
                ticker = row_dict.get("ticker")
                if ticker and ticker not in result:
                    result[ticker] = row_dict
            return result
        finally:
            conn.close()
