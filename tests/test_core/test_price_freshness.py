"""When stored prices may stand in for a download, and what is stored at all.

Spec: docs/specs/data-freshness-and-failures.md, rules 7, 12 and 13.
"""
import sqlite3
from datetime import datetime

import pandas as pd
import pytest

import core.config
from core import data

# 2026-12-21 is a Monday.
MONDAY, FRIDAY, SATURDAY = "2026-12-21", "2026-12-18", "2026-12-19"


@pytest.fixture
def db(monkeypatch, tmp_path):
    monkeypatch.setattr(core.config, "DB_PATH", str(tmp_path / "prices.db"))
    return data


@pytest.fixture
def clock(monkeypatch):
    def set_time(day, hhmm):
        now = datetime.fromisoformat(f"{day}T{hhmm}:00").replace(tzinfo=data.TAIPEI)
        monkeypatch.setattr(data, "_taipei_now", lambda: now)
    return set_time


@pytest.fixture
def source(monkeypatch):
    """A price source whose bars the test sets; ``downloads`` counts the requests."""
    class Source:
        bars = pd.DataFrame()
        downloads = 0

    def history(self, **_kwargs):
        Source.downloads += 1
        return Source.bars

    monkeypatch.setattr(data.yf, "Ticker", lambda _t: type("T", (), {"history": history})())
    monkeypatch.setattr(data.time, "sleep", lambda _s: None)
    return Source


def bars(last_day, n=300, close=100.0, column="Date"):
    days = pd.bdate_range(end=last_day, periods=n, tz="Asia/Taipei")
    return pd.DataFrame({
        column: days, "Open": close, "High": close, "Low": close, "Close": close, "Volume": 1000,
    })


def closes(db, ticker="2330"):
    conn = db.get_db_connection()
    try:
        rows = conn.execute(
            "SELECT date, close FROM stock_history WHERE ticker = ? ORDER BY date", (ticker,)
        ).fetchall()
        return {r["date"]: r["close"] for r in rows}
    finally:
        conn.close()


def test_a_bar_taken_during_the_session_is_downloaded_again_after_it(db, clock, source):
    clock(MONDAY, "10:00")
    source.bars = bars(MONDAY, close=90.0)
    db.fetch_stock_data("2330")
    assert closes(db)[MONDAY] == 90.0

    clock(MONDAY, "13:59")
    db.fetch_stock_data("2330")
    assert source.downloads == 1

    clock(MONDAY, "14:00")
    source.bars = bars(MONDAY, close=100.0)
    out = db.fetch_stock_data("2330")
    assert source.downloads == 2
    assert out.iloc[-1]["close"] == 100.0
    assert closes(db)[MONDAY] == 100.0

    # Final from here on: the rest of the day and until the next session has closed.
    clock("2026-12-22", "09:30")
    assert len(db.fetch_stock_data("2330")) == 300
    assert source.downloads == 2


def test_a_bar_taken_during_the_session_is_not_final_on_a_later_day_either(db, clock, source):
    clock(FRIDAY, "10:00")
    source.bars = bars(FRIDAY, close=90.0)
    db.fetch_stock_data("2330")

    clock(SATURDAY, "12:00")
    source.bars = bars(FRIDAY, close=100.0)
    assert db.fetch_stock_data("2330").iloc[-1]["close"] == 100.0


def test_a_download_that_started_before_the_end_of_the_session_is_not_final(db, clock, source, monkeypatch):
    clock(MONDAY, "13:59")
    source.bars = bars(MONDAY)
    save = data.save_to_db
    monkeypatch.setattr(data, "save_to_db", lambda *a, **k: (clock(MONDAY, "14:01"), save(*a, **k))[1])
    db.fetch_stock_data("2330")
    db.fetch_stock_data("2330")
    assert source.downloads == 2


@pytest.mark.parametrize("day, hhmm", [
    (FRIDAY, "18:00"), (SATURDAY, "12:00"), ("2026-12-20", "23:59"), (MONDAY, "08:00"), (MONDAY, "13:59"),
])
def test_prices_of_the_last_session_are_current_until_the_next_one_closes(db, clock, source, day, hhmm):
    clock(FRIDAY, "15:00")
    source.bars = bars(FRIDAY)
    db.fetch_stock_data("2330")

    clock(day, hhmm)
    assert len(db.fetch_stock_data("2330.TW")) == 300
    assert source.downloads == 1


def test_the_session_ends_at_14_in_taiwan_whatever_the_zone_of_the_server(monkeypatch):
    """06:00 UTC is 14:00 in Taiwan; the download time keeps its zone in the database."""
    from datetime import timezone

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            utc = datetime(2026, 12, 21, 6, 0, tzinfo=timezone.utc)
            return utc.astimezone(tz) if tz else utc.replace(tzinfo=None)

    monkeypatch.setattr(data, "datetime", Clock)
    assert data._last_final_session().isoformat() == "2026-12-21T14:00:00+08:00"


def test_an_old_database_loads_and_its_prices_are_checked_once(db, clock, source):
    """No download time is known for bars from before the table existed."""
    conn = sqlite3.connect(core.config.DB_PATH)
    conn.execute("CREATE TABLE stock_history (ticker TEXT, date DATE, open REAL, high REAL, low REAL, "
                 "close REAL, volume INTEGER, PRIMARY KEY (ticker, date))")
    conn.executemany(
        "INSERT INTO stock_history VALUES ('2330', ?, 1, 1, 1, 90, 1)",
        [(d.strftime("%Y-%m-%d"),) for d in pd.bdate_range(end=FRIDAY, periods=300)],
    )
    conn.commit()
    conn.close()

    clock(SATURDAY, "12:00")
    assert len(db.load_from_db("2330")) == 300
    source.bars = bars(FRIDAY)
    db.fetch_stock_data("2330")
    db.fetch_stock_data("2330")
    assert source.downloads == 1


def test_a_short_download_does_not_pass_for_a_long_one(db, clock, source):
    """The verify endpoint loads 30 days; the sync needs two years."""
    clock(FRIDAY, "15:00")
    source.bars = bars(FRIDAY, n=22)
    db.fetch_stock_data("2330", days=30, force_download=True)
    source.bars = bars(FRIDAY)
    assert len(db.fetch_stock_data("2330", days=730)) == 300
    assert len(db.fetch_stock_data("2330", days=30)) < 25
    assert source.downloads == 2


def test_a_missing_session_is_asked_for_again_after_an_hour(db, clock, source):
    """A holiday, a halted stock or a late source: not on every call, but not given up either."""
    clock(MONDAY, "14:05")
    source.bars = bars(FRIDAY)
    db.fetch_stock_data("2330")
    clock(MONDAY, "15:00")
    db.fetch_stock_data("2330")
    assert source.downloads == 1
    clock(MONDAY, "15:06")
    source.bars = bars(MONDAY)
    assert db.fetch_stock_data("2330").iloc[-1]["date"] == pd.Timestamp(MONDAY)


def stored_format(frame):
    out = frame.rename(columns=str.lower)
    return out.assign(date=out["date"].dt.strftime("%Y-%m-%d"))


def test_bulk_history_is_used_when_it_holds_the_last_session(db, clock, source):
    clock(FRIDAY, "18:00")
    db.save_to_db("2330", stored_format(bars(FRIDAY, n=170)))
    clock(SATURDAY, "12:00")
    assert len(db.fetch_stock_data("2330")) == 170
    assert source.downloads == 0


@pytest.mark.parametrize("saves", [
    [("2026-06-12", 485)],                   # the demo data set, loaded today
    [(FRIDAY, 22)],                          # too short to score
    [("2026-06-12", 485), (FRIDAY, 5)],      # a hole of half a year before the newest bars
])
def test_other_saved_bars_do_not_stand_in_for_a_download(db, clock, source, saves):
    clock(FRIDAY, "18:00")
    for last_day, n in saves:
        db.save_to_db("2330", stored_format(bars(last_day, n=n)))
    source.bars = bars(FRIDAY)
    db.fetch_stock_data("2330")
    assert source.downloads == 1


def test_saving_older_bars_does_not_make_todays_bar_final(db, clock, source):
    clock(MONDAY, "10:00")
    source.bars = bars(MONDAY, close=90.0)
    db.fetch_stock_data("2330")
    clock(MONDAY, "15:00")
    db.save_to_db("2330", stored_format(bars("2026-06-12", n=100)))
    source.bars = bars(MONDAY, close=100.0)
    assert db.fetch_stock_data("2330").iloc[-1]["close"] == 100.0


# --- Bars without a close ---------------------------------------------------

def test_a_bar_without_a_close_is_neither_saved_nor_returned(db, clock, source):
    clock(MONDAY, "15:00")
    frame = bars(MONDAY)
    frame.loc[frame.index[-1], "Close"] = float("nan")
    source.bars = frame
    out = db.fetch_stock_data("2330")
    assert out["close"].notna().all()
    assert out.iloc[-1]["date"] == pd.Timestamp(FRIDAY)
    assert MONDAY not in closes(db)


def test_save_to_db_counts_only_bars_with_a_close(db):
    frame = stored_format(bars(FRIDAY, n=3))
    frame.loc[1, "close"] = None
    assert db.save_to_db("2330", frame) == 2
    assert None not in closes(db).values()
    assert db.save_to_db("2317", frame.assign(close=None)) == 0


def test_a_source_with_only_empty_bars_returned_no_prices(db, clock, source):
    clock(MONDAY, "15:00")
    source.bars = bars(MONDAY).assign(Close=float("nan"))
    assert db.fetch_stock_data("2330").empty


def test_bars_without_a_close_from_older_versions_are_not_loaded(db):
    db.save_to_db("2330", stored_format(bars(pd.Timestamp.now().normalize(), n=3)))
    conn = db.get_db_connection()
    conn.execute("UPDATE stock_history SET close = NULL WHERE date = (SELECT MAX(date) FROM stock_history)")
    conn.commit()
    conn.close()
    assert len(db.load_from_db("2330")) == 2


def test_the_live_quote_of_today_does_not_add_a_second_bar(db, clock, source):
    """Two rows for one day would make the change of the day 0%."""
    clock(MONDAY, "14:30")
    frame = bars(MONDAY)
    live = frame.iloc[[-1]].assign(Date=pd.Timestamp(f"{MONDAY} 13:30", tz="Asia/Taipei"), Close=101.0)
    source.bars = pd.concat([frame, live], ignore_index=True)
    out = db.fetch_stock_data("2330")
    assert len(out) == 300
    assert out.iloc[-1]["close"] == 101.0
    assert out["date"].equals(db.load_from_db("2330")["date"])


# --- Database errors --------------------------------------------------------

READS = [
    lambda d: d.load_from_db("2330"),
    lambda d: d.fetch_stock_data("2330"),
    lambda d: d.load_indicators_from_db("2330"),
    lambda d: d.load_indicators_for_tickers(["2330"]),
    lambda d: d.load_sparklines_from_db(["2330"]),
    lambda d: d.get_top_scores_from_db(),
    lambda d: d.get_latest_score_for_ticker("2330"),
    lambda d: d.get_display_model_version(),
    lambda d: d.report_history_coverage(["2330"]),
]


@pytest.mark.parametrize("read", READS)
def test_a_file_that_is_no_database_is_not_an_empty_one(monkeypatch, tmp_path, read):
    broken = tmp_path / "broken.db"
    broken.write_bytes(b"this is not a database" * 100)
    monkeypatch.setattr(core.config, "DB_PATH", str(broken))
    with pytest.raises(data.DatabaseUnavailable):
        read(data)


@pytest.mark.parametrize("read", READS)
def test_a_failing_query_is_not_an_empty_result(db, read):
    conn = db.get_db_connection()
    for table in ("stock_history", "stock_scores", "stock_indicators"):
        conn.execute(f"DROP TABLE {table}")
    conn.commit()
    conn.close()
    with pytest.raises(data.DatabaseUnavailable):
        read(data)


def test_a_forced_download_reports_a_broken_database_at_once(db, source, tmp_path):
    (tmp_path / "prices.db").write_bytes(b"this is not a database" * 100)
    source.bars = bars(FRIDAY)
    with pytest.raises(data.DatabaseUnavailable):
        db.fetch_stock_data("2330", force_download=True)
    assert source.downloads == 1


def test_a_stock_without_rows_is_an_empty_frame(db):
    assert db.load_from_db("2330").empty
    assert db.load_indicators_from_db("2330") is None
