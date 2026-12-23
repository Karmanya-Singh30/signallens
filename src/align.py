"""Assign each news item to its window session, with no look-ahead.

Window session S holds items after the previous close up to the close of S; they feed the
forecast for the next session after S (plan section 5, rule 6).
"""
import re
from datetime import date, datetime, time, timedelta, timezone

from src.market_calendar import close_utc, sessions

URL_DATE = re.compile(r"(?<![0-9])20[0-9]{6}(?![0-9])")


def _url_dates(url):
    for run in URL_DATE.findall(url or ""):
        try:
            yield datetime.strptime(run, "%Y%m%d").date()
        except ValueError:
            pass


MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
NUMERIC_DATE = re.compile(r"(?<!\d)(20\d\d)\s*[-./年년]\s*(\d{1,2})\s*[-./月월]\s*(\d{1,2})(?!\d)")
MONTH_FIRST = re.compile(MONTH + r"\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d\d)", re.I)
DAY_FIRST = re.compile(r"(?<!\d)(\d{1,2})\s+" + MONTH + r",?\s+(20\d\d)", re.I)


def _text_dates(item):
    """Full dates in the text up to the day it was collected: a later one shows the page was rewritten."""
    collected = item.get("collected_utc")
    if not collected:
        return []
    text = f"{item.get('title') or ''} {item.get('text') or ''}"
    found = NUMERIC_DATE.findall(text)
    found += [(y, MONTHS.index(m.lower()) + 1, d) for m, d, y in MONTH_FIRST.findall(text)]
    found += [(y, MONTHS.index(m.lower()) + 1, d) for d, m, y in DAY_FIRST.findall(text)]
    last = datetime.fromisoformat(collected.replace("Z", "+00:00")).date()
    days = []
    for y, m, d in found:
        try:
            days.append(date(int(y), int(m), int(d)))
        except ValueError:
            pass
    return [day for day in days if day <= last]


def available_utc(item):
    """Earliest aware UTC time the item is safely known to exist, or None."""
    precision, raw = item["published_precision"], item["published_raw"]
    if precision == "none" or not raw:
        return None
    published = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    if precision == "time":
        published = published.astimezone(timezone.utc)
        local = (published + timedelta(hours=9)).date()   # the later of the two exchange offsets
        later = max(_text_dates(item), default=local)
        if later <= local:
            return published
        return datetime.combine(later + timedelta(days=1), time(), timezone.utc)
    # an eight-digit ID can parse as a far-off date, which overflows the calendar later
    in_url = [d for d in _url_dates(item["url"]) if d.year <= published.year + 1]
    day = max([published.date(), *in_url, *_text_dates(item)])
    return datetime.combine(day + timedelta(days=1), time(), timezone.utc)


def window_session(ticker, available):
    """Window session: the first session closing at or after `available`. Not the forecast target."""
    if available is None:
        return None
    day = available.astimezone(timezone.utc).date()
    return next(s for s in sessions(ticker, day, day + timedelta(days=30))
                if close_utc(ticker, s) >= available)
