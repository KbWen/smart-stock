from core.logger import setup_logger
from core.utils import to_ai_percent
from core.data import get_db_connection, get_display_model_version, get_price_date

logger = setup_logger(__name__)

def get_market_status():
    """
    Derives market insights purely from existing stock_scores.
    No new data sources.

    Uses SQL aggregates instead of loading the full table into Pandas, and the
    model version of get_display_model_version, as the candidate list does.
    Stocks without a score (the price does not move) are not counted.
    ``ai_sentiment`` is None when no stock has an AI probability.
    """
    conn = get_db_connection()
    try:
        price_date = get_price_date(conn)
        model_version = get_display_model_version(conn)
        empty = {
            "bull_ratio": 0,
            "market_temp": 0,
            "ai_sentiment": None,
            "breadth_level": "UNKNOWN",
            "total_stocks": 0,
            "price_date": price_date,
        }
        if model_version is None:
            return empty

        # Aggregate metrics in SQL — avoids loading ~1000 rows into Python.
        agg = conn.execute(
            """
            SELECT
                COUNT(*)                                    AS total_stocks,
                SUM(CASE WHEN trend_score > 20 THEN 1 ELSE 0 END) AS bull_count,
                (SELECT AVG(momentum_score)
                 FROM (SELECT momentum_score FROM stock_scores
                       WHERE model_version = ?
                       ORDER BY momentum_score DESC LIMIT 100))  AS market_temp,
                (SELECT AVG(ai_probability)
                 FROM (SELECT ai_probability FROM stock_scores
                       WHERE model_version = ?
                       ORDER BY ai_probability DESC LIMIT 50))   AS ai_sentiment
            FROM stock_scores
            WHERE model_version = ? AND total_score IS NOT NULL
            """,
            (model_version, model_version, model_version),
        ).fetchone()

        total_stocks = agg[0]
        if total_stocks == 0:
            return empty
        bull_count = agg[1] or 0
        market_temp = agg[2] or 0.0
        ai_sentiment = agg[3]
        bull_ratio = bull_count / total_stocks

        # Market BREADTH, not risk. This is purely the share of tracked tickers whose trend score
        # exceeds 20 -- no volatility, no index level, no drawdown, no correlation. Calling it a
        # "risk level" claimed an assessment that does not exist. The value is a stable machine
        # token; the display label lives in the frontend, so wording changes cannot silently break
        # colour logic the way substring matching on "HIGH"/"LOW" did.
        breadth_level = "NEUTRAL"
        if bull_ratio < 0.30:
            breadth_level = "BEARISH"
        elif bull_ratio > 0.60:
            breadth_level = "BULLISH"

        return {
            "bull_ratio": round(bull_ratio * 100, 1),
            "market_temp": round(market_temp, 1),
            "ai_sentiment": to_ai_percent(ai_sentiment),
            "breadth_level": breadth_level,
            "total_stocks": total_stocks,
            "price_date": price_date,
        }

    finally:
        conn.close()

def save_market_history(status):
    """
    Saves a snapshot of market status to market_history.json for charting.
    Keeps last 30 entries.
    """
    import os
    import json
    from datetime import datetime
    from core import config
    
    history_path = os.path.join(config.BASE_DIR, "market_history.json")
    history = []
    
    if os.path.exists(history_path):
        try:
            with open(history_path, 'r') as f:
                history = json.load(f)
        except Exception:
            history = []
            
    # Append current
    entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d"),
        "bull_ratio": status.get("bull_ratio", 0),
        "market_temp": status.get("market_temp", 0),
        "ai_sentiment": status.get("ai_sentiment")
    }
    
    # Check if we already have today's entry (to avoid duplicates on same-day runs)
    if history and history[-1]["timestamp"] == entry["timestamp"]:
        history[-1] = entry # Update
    else:
        history.append(entry)
        
    # Rotate (keep 30)
    if len(history) > 30:
        history = history[-30:]
        
    try:
        import tempfile
        dir_name = os.path.dirname(history_path)
        fd, tmp_path = tempfile.mkstemp(dir=dir_name, suffix='.tmp')
        try:
            with os.fdopen(fd, 'w') as f:
                json.dump(history, f, indent=2)
            os.replace(tmp_path, history_path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
    except Exception as e:
        logger.error("Failed to save market history: %s", e)

def get_market_history():
    """Returns the market history from JSON."""
    import os
    import json
    from core import config
    history_path = os.path.join(config.BASE_DIR, "market_history.json")
    if os.path.exists(history_path):
        try:
            with open(history_path, 'r') as f:
                return json.load(f)
        except Exception:
            return []
    return []
