from copy import deepcopy
from datetime import date, datetime, timezone

from src.align import available_utc, window_session
from src.clean import clean
from src.market_calendar import next_session

TERMS = {"0700.HK": ["Tencent", "騰訊"]}
PATTERNS = [r"(?i)\bsponsored\b"]


def item(url, title="Tencent news", raw="2026-12-22T00:00:00.000Z", precision="time",
         text=None, collected="2026-12-23T00:00:00+00:00"):
    return {"exchange": "HK", "ticker": "0700.HK", "post_id": url, "url": url, "title": title,
            "text": text, "published_raw": raw, "published_precision": precision,
            "collected_utc": collected}


def test_half_day_close_boundary():
    at = datetime(2026, 12, 24, 4, 0, tzinfo=timezone.utc)
    assert window_session("0700.HK", at) == date(2026, 12, 24)
    assert window_session("0700.HK", at.replace(second=1)) == date(2026, 12, 28)
    assert window_session("0700.HK", None) is None


def test_items_after_24_dec_close_do_not_feed_28_dec():
    close = datetime(2026, 12, 24, 4, 0, tzinfo=timezone.utc)
    assert next_session("0700.HK", window_session("0700.HK", close)) == date(2026, 12, 28)
    assert next_session("0700.HK", window_session("0700.HK", close.replace(second=1))) == date(2026, 12, 29)


def test_date_only_is_next_midnight_and_url_date_can_push_later():
    def got(url):
        return available_utc(item(url, precision="date"))

    assert got("u") == datetime(2026, 12, 23, tzinfo=timezone.utc)
    assert got("x/20261224/a") == datetime(2026, 12, 25, tzinfo=timezone.utc)
    # invalid date and a 9-digit run are ignored
    assert got("x/20261399/202612240") == datetime(2026, 12, 23, tzinfo=timezone.utc)
    assert available_utc(item("u", precision="none", raw=None)) is None


def test_removal_reasons_and_no_mutation():
    items = [
        item("ad", "Sponsored: Tencent"),
        item("ad", "Tencent fine"),
        item("other", "Weather today"),
        item("late", "Tencent: Up!"),
        item("early", "tencent up", raw="2026-12-21T00:00:00.000Z",
             collected="2026-12-23T01:00:00+00:00"),
        item("undated", "TENCENT UP", raw=None, precision="none"),
        item("body", None, text="騰訊"),
    ]
    before = deepcopy(items)
    kept, removed = clean(items, TERMS, PATTERNS)
    assert items == before
    assert [(r["url"], r["reason"]) for r in removed] == [
        ("ad", "ad_or_alert"), ("ad", "duplicate_url"), ("other", "unrelated"),
        ("late", "copied_headline"), ("undated", "copied_headline")]
    assert [k["url"] for k in kept] == ["body", "early"]
    assert kept[1]["available_utc"] == "2026-12-21T00:00:00+00:00"
    assert kept[1]["window_session"] == "2026-12-21"
