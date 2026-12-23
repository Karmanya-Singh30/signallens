from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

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


def test_url_date_after_collection_is_ignored():
    one = {**item("https://x.com/a/99991231", precision="date"), "collected_utc": "2026-12-23T20:00:00+00:00"}
    assert available_utc(one).date() == date(2026, 12, 23)


def test_date_only_is_next_midnight_and_url_date_can_push_later():
    def got(url):
        return available_utc(item(url, precision="date"))

    assert got("u") == datetime(2026, 12, 23, tzinfo=timezone.utc)
    assert got("x/20261224/a") == datetime(2026, 12, 25, tzinfo=timezone.utc)
    # invalid date and a 9-digit run are ignored
    assert got("x/20261399/202612240") == datetime(2026, 12, 23, tzinfo=timezone.utc)
    assert available_utc(item("u", precision="none", raw=None)) is None


def test_a_later_date_in_the_text_delays_the_item():
    def got(text):
        return available_utc({**item("u", text=text), "collected_utc": "2026-12-23T20:00:00+00:00"})

    stamp = datetime(2026, 12, 22, tzinfo=timezone.utc)
    for text in ("2026-12-23 04:06", "December 23, 2026", "23 Dec 2026", "2026년 12월 23일"):
        assert got(text) == datetime(2026, 12, 24, tzinfo=timezone.utc), text
    assert got("December 22, 2026") == stamp
    assert got("results due 30 December 2026") == stamp   # after collection: a scheduled event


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


def test_a_link_with_an_author_handle_is_dropped():
    kept, removed = clean([item("https://blog.example/@someone/post", "Tencent")], TERMS, PATTERNS)
    assert not kept and removed[0]["reason"] == "author_link"


def test_publisher_boilerplate_is_not_a_mention():
    patterns = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))["boilerplate_patterns"]
    terms = {"0700.HK": ["네이버", "카카오"]}
    footers = ["네이버에서 뉴시스 구독하기", "네이버페이증권 검색 상위", "제보는 카카오톡 okjebo",
               "카카오톡 앱에서 'jebo23' 친구 추가"]
    items = [item(str(i), f"날씨 {i}", text=f) for i, f in enumerate(footers)]
    items += [item("both", "시황", text="네이버 주가 상승. 네이버에서 뉴시스 구독하기"),
              item("product", "신제품", text="카카오톡 새 기능 출시")]
    kept, removed = clean(items, terms, [], patterns)
    assert sorted(k["url"] for k in kept) == ["both", "product"]
    assert [r["reason"] for r in removed] == ["unrelated"] * 4
    assert kept[0]["text"] == items[4]["text"]
