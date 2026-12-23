import json
from datetime import date, datetime, timezone

import pytest

from src.collect import collect, precision

CONFIG = {"exa": {"cap_usd": 1.0, "cost_per_request_usd": 0.007, "results_per_query": 10, "text_chars": 100},
          "blocked_domains": ["naver.com"],
          "markets": {"KR": {"timezone": "Asia/Seoul",
                             "stocks": {"005930.KS": {"name": "Samsung", "search": ["005930", "삼성전자"]}}}}}
DAY, NOW = date(2026, 12, 22), datetime(2026, 12, 24, tzinfo=timezone.utc)


class Response:
    def __init__(self, status, urls=()):
        self.status_code, self.urls = status, urls

    def json(self):
        return {"results": [{"url": u, "publishedDate": "2026-12-22T00:00:00.000Z", "author": "A"} for u in self.urls],
                "costDollars": {"total": 0.007}}


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_blocked_sites_and_authors_dropped(tmp_path):
    post = lambda *a, **k: Response(200, ["https://n.news.naver.com/a", "https://ok.kr/b"])
    posts, runs = collect(CONFIG, "k", tmp_path, DAY, DAY, post=post, now=NOW)
    assert [p["url"] for p in rows(posts)] == ["https://ok.kr/b"]
    assert "author" not in rows(posts)[0]
    assert len(rows(runs)) == 2


def test_failed_query_is_not_reached(tmp_path):
    _, runs = collect(CONFIG, "k", tmp_path, DAY, DAY, post=lambda *a, **k: Response(500), now=NOW)
    assert {r["status"] for r in rows(runs)} == {"not_reached"}


def test_cap_stops_and_counts_earlier_runs(tmp_path):
    ok = lambda *a, **k: Response(200)
    collect(CONFIG, "k", tmp_path, DAY, DAY, post=ok, now=NOW)
    config = {**CONFIG, "exa": {**CONFIG["exa"], "cap_usd": 0.015}}
    with pytest.raises(SystemExit, match="cap"):
        collect(config, "k", tmp_path, DAY, DAY, post=ok, now=NOW.replace(hour=1))


def test_no_credit_stops(tmp_path):
    with pytest.raises(SystemExit, match="402"):
        collect(CONFIG, "k", tmp_path, DAY, DAY, post=lambda *a, **k: Response(402), now=NOW)


def test_precision():
    assert precision("2026-12-22T00:00:00.000Z") == "date"
    assert precision("2026-12-22T07:31:00.000Z") == "time"
    assert precision(None) == "none"
