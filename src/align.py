"""Assign each news item to its window session, with no look-ahead.

Window session S holds items after the previous close up to the close of S; they feed the
forecast for the next session after S (plan section 5, rule 6).
"""
import re
from datetime import datetime, time, timedelta, timezone

from src.market_calendar import close_utc, sessions

URL_DATE = re.compile(r"(?<![0-9])20[0-9]{6}(?![0-9])")


def _url_dates(url):
    for run in URL_DATE.findall(url or ""):
        try:
            yield datetime.strptime(run, "%Y%m%d").date()
        except ValueError:
            pass


def available_utc(item):
    """Earliest aware UTC time the item is safely known to exist, or None."""
    precision, raw = item["published_precision"], item["published_raw"]
    if precision == "none" or not raw:
        return None
    published = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    if precision == "time":
        return published.astimezone(timezone.utc)
    day = max([published.date(), *_url_dates(item["url"])])
    return datetime.combine(day + timedelta(days=1), time(), timezone.utc)


def window_session(ticker, available):
    """Window session: the first session closing at or after `available`. Not the forecast target."""
    if available is None:
        return None
    day = available.astimezone(timezone.utc).date()
    return next(s for s in sessions(ticker, day, day + timedelta(days=30))
                if close_utc(ticker, s) >= available)
