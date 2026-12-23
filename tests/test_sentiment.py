import csv

import pytest

from src import sentiment


def item(url, market="HK", title="t", text="x", session="2026-12-22", platform="exa"):
    return {"exchange": market, "ticker": "0700.HK" if market == "HK" else "005930.KS", "url": url,
            "title": title, "text": text, "platform": platform, "available_utc": None,
            "window_session": session}


NAMES = {"0700.HK": "Tencent", "005930.KS": "Samsung"}


def test_a_passing_server_error_is_retried(monkeypatch):
    class Reply:
        def __init__(self, status):
            self.status_code = status

        def raise_for_status(self):
            assert self.status_code == 200

        def json(self):
            return {"message": {"content": '{"label": "bullish"}'}}

    replies = [Reply(500), Reply(200)]
    monkeypatch.setattr(sentiment.requests, "post", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr(sentiment.time, "sleep", lambda s: None)
    assert sentiment.ask("m", "Tencent", "0700.HK", item("u")) == "bullish"


def test_cache_means_each_item_is_asked_once(tmp_path):
    calls = []

    def fake(model, name, ticker, one):
        calls.append(one["url"])
        return "bullish"

    cache = tmp_path / "c.jsonl"
    first = [item("a", title="a")]
    sentiment.label_items(first, "m", NAMES, cache, ask=fake)
    rows = sentiment.label_items(first + [item("b", title="b")], "m", NAMES, cache, ask=fake)
    assert calls == ["a", "b"]
    assert [r["label"] for r in rows] == ["bullish", "bullish"]
    assert "text" not in rows[0] and "title" not in rows[0]


def test_scores_average_sources_and_keep_missing_missing():
    def row(label, platform="exa", session="d1"):
        return {"ticker": "A", "window_session": session, "platform": platform, "label": label}

    rows = [row("bullish"), row("bullish"), row("bullish"), row("bearish", "board"),
            row("unclear", session="d2"), row("neutral", session="d3")]
    assert sentiment.daily_scores(rows) == {("A", "d1"): 0.0, ("A", "d3"): 0.0}


def test_sheet_is_blank_per_market_safe_and_never_overwritten(tmp_path):
    items = [item(f"h{i}", title="=1+1") for i in range(4)] + [item(f"k{i}", "KR") for i in range(4)]
    path = tmp_path / "s.csv"
    assert sentiment.write_sheet(items, path, {("0700.HK", "h0")}, per_market=3) == 6
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))[1:]
    assert "h0" not in [r[1] for r in rows]
    assert all(r[4] == "" for r in rows)
    assert all(r[2] == "'=1+1" for r in rows if r[0] == "0700.HK")
    with pytest.raises(FileExistsError):
        sentiment.write_sheet(items, path, set())


def test_filled_sheet_is_scored_against_the_model(tmp_path):
    path = tmp_path / "sheet.csv"
    path.write_text("ticker,url,your_label\nA,1,Bullish\nA,2,bearish\nA,3,bullish\nA,4,\n", encoding="utf-8")
    rows = [{"ticker": "A", "url": u, "label": label} for u, label in
            (("1", "bullish"), ("2", "bearish"), ("3", "bearish"), ("4", "neutral"))]
    n, accuracy, f1 = sentiment.score_sheet(path, rows)
    assert (n, round(accuracy, 3), round(f1, 3)) == (3, 0.667, 0.667)
