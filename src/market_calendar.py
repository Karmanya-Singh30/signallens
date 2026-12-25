"""Trading sessions and close times for Hong Kong (.HK) and Korea (.KS) tickers."""
from functools import lru_cache

import exchange_calendars as xcals
import pandas as pd
from exchange_calendars.exchange_calendar_xkrx import XKRXExchangeCalendar

EXCHANGES = {".HK": "XHKG", ".KS": "XKRX"}


def exchange_for(ticker):
    for suffix, code in EXCHANGES.items():
        if ticker.endswith(suffix):
            return code
    raise ValueError(f"unsupported ticker: {ticker}")


class _Korea(XKRXExchangeCalendar):
    """The pinned calendar misses Constitution Day, a holiday again from 2026 (KRX closed 2026-07-17)."""
    @property
    def adhoc_holidays(self):
        return list(super().adhoc_holidays) + [pd.Timestamp("2026-07-17")]


@lru_cache(maxsize=None)
def _calendar(code):
    return _Korea() if code == "XKRX" else xcals.get_calendar(code)


def sessions(ticker, start, end):
    return [s.date() for s in _calendar(exchange_for(ticker)).sessions_in_range(str(start), str(end))]


def close_utc(ticker, session):
    """Aware UTC close time; half days close early."""
    return _calendar(exchange_for(ticker)).session_close(str(session)).to_pydatetime()


def open_utc(ticker, session):
    return _calendar(exchange_for(ticker)).session_open(str(session)).to_pydatetime()


def next_session(ticker, session):
    return _calendar(exchange_for(ticker)).next_session(str(session)).date()
