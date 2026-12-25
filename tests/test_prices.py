from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import pytest

from src import market_calendar as mc
from src import prices


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


def raw(rows):
    """rows: (date, close); shape matches yfinance output with auto_adjust=False."""
    return pd.DataFrame(
        [{"Adj Close": c, "Close": c, "High": 2.0, "Low": 1.0, "Open": 1.5, "Volume": 10} for _, c in rows],
        index=pd.to_datetime([d for d, _ in rows]))


def test_calendar():
    assert mc.close_utc("0700.HK", date(2026, 12, 24)) == utc(2026, 12, 24, 4)
    assert mc.next_session("005930.KS", date(2026, 12, 30)) == date(2027, 1, 4)
    with pytest.raises(ValueError):
        mc.exchange_for("AAPL")


@pytest.mark.parametrize("ticker, last", [("0700.HK", np.nan), ("005930.KS", None)])
def test_missing_close_or_row_is_flagged(ticker, last):
    rows = [("2026-12-22", 100.0)] + ([] if last is None else [("2026-12-23", last)])
    out = prices.clean(raw(rows), ticker, utc(2026, 12, 23, 9))
    assert list(out["date"]) == [date(2026, 12, 22), date(2026, 12, 23)]
    assert list(out["missing"]) == [False, True]
    assert prices.log_returns(out).isna().all()


@pytest.mark.parametrize("stamp, filled", [
    ("2026-12-23 16:08:07+08:00", True),
    ("2026-12-23 15:00:00+08:00", False),   # before the close
    ("2026-12-24 12:08:00+08:00", False),   # a later session's quote
])
def test_quote_fills_only_a_close_of_that_session(stamp, filled):
    df = pd.DataFrame({"date": [date(2026, 12, 23)], "close": [None], "adj_close": [None], "missing": [True]})
    out = prices.fill_from_quote(df, "0700.HK", {"regularMarketPrice": 360.6, "regularMarketTime": stamp})
    assert bool(out["missing"].iloc[0]) is not filled
    assert (out["close"].iloc[0] == 360.6) is filled


def test_quote_confirms_a_zero_volume_close():
    df = pd.DataFrame({"date": [date(2026, 12, 23)], "close": [360.0], "adj_close": [360.0],
                       "missing": [False], "source": ["yahoo_daily"]})
    quote = {"regularMarketPrice": 360.6, "regularMarketTime": "2026-12-23 16:08:00+08:00"}
    out = prices.confirm_last(df, "0700.HK", quote)
    assert out["close"].iloc[0] == 360.6 and out["source"].iloc[0] == "yahoo_quote"
    assert prices.confirm_last(df, "0700.HK", {})["close"].iloc[0] == 360.0


def test_unfinished_bar_is_dropped():
    out = prices.clean(raw([("2026-12-22", 100.0), ("2026-12-23", 101.0)]), "0700.HK", utc(2026, 12, 23, 7, 59))
    assert list(out["date"]) == [date(2026, 12, 22)]


def test_korea_is_closed_on_constitution_day_2026():
    from src import market_calendar as mc
    assert date(2026, 7, 17) not in mc.sessions("005930.KS", "2026-07-15", "2026-07-21")
    assert mc.next_session("005930.KS", "2026-07-16") == date(2026, 7, 20)
