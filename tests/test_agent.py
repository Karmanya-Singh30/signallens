import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import requests
import yaml
import yfinance

from src import agent, market_calendar as mc, report

CONFIG = yaml.safe_load((Path(__file__).parents[1] / "config.yaml").read_text(encoding="utf-8"))
TICKERS = agent.tickers_of(CONFIG)
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)   # both exchanges have closed for the 23rd


def fake_prices(tickers=TICKERS, years=2, now=NOW, last=date(2026, 12, 23)):
    rng, frames = np.random.default_rng(1), []
    for ticker in tickers:
        days = mc.sessions(ticker, date(2025, 1, 2), last)
        close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(days))))
        frames.append(pd.DataFrame({"ticker": ticker, "date": days, "open": close, "high": close * 1.01,
                                    "low": close * 0.99, "close": close, "adj_close": close,
                                    "volume": 1000, "missing": False}))
    return pd.concat(frames, ignore_index=True)


def boom(*args, **kwargs):
    raise AssertionError("demo must not use the network")


def demo_root(tmp_path, data=None):
    demo = tmp_path / "data/demo"
    demo.mkdir(parents=True)
    (fake_prices() if data is None else data).to_csv(demo / "prices.csv", index=False)
    agent.write_jsonl(demo / "scored.jsonl", [
        {"ticker": "0700.HK", "url": "https://example.com/a", "platform": "exa_news",
         "available_utc": "2026-12-23T01:00:00+00:00", "window_session": "2026-12-23", "label": "bullish"}])
    return tmp_path


def test_demo_runs_without_keys_or_network(tmp_path, monkeypatch):
    monkeypatch.setattr(requests, "post", boom)
    monkeypatch.setattr(requests, "get", boom)
    monkeypatch.setattr(yfinance, "download", boom)
    result = agent.run(demo_root(tmp_path), CONFIG, "demo", NOW)
    assert [s["ticker"] for s in result["stocks"]] == TICKERS
    assert all(s["status"] == "ready" and s["target"] == "2026-12-24" for s in result["stocks"])
    first = result["stocks"][0]
    assert first["news_in_window"] == 1 and first["news_score"] == 1.0
    assert all(len(s["links"]) == min(15, s["news_in_window"]) for s in result["stocks"])
    assert f"{first['change_pct']:+.2f}%" in first["explanation"]
    saved = json.loads((tmp_path / "reports/report.json").read_text(encoding="utf-8"))
    html = (tmp_path / "reports/index.html").read_text(encoding="utf-8")
    assert saved == result
    assert all(report._money(s["predicted_close"], s["currency"]) in html for s in saved["stocks"])


def test_range_brackets_the_forecast_and_news_does_not_move_it(tmp_path):
    stocks = agent.run(demo_root(tmp_path), CONFIG, "demo", NOW)["stocks"]
    for s in stocks:
        assert s["low_close"] < s["predicted_close"] < s["high_close"]
        assert "adjusted_close" not in s and "80% range" in s["explanation"]


def test_missing_latest_close_leaves_the_forecast_pending(tmp_path):
    data = fake_prices()
    last = (data.ticker == "0700.HK") & (data.date == date(2026, 12, 23))
    data.loc[last, ["close", "adj_close"]] = np.nan
    data.loc[last, "missing"] = True
    first = agent.run(demo_root(tmp_path, data), CONFIG, "demo", NOW)["stocks"][0]
    assert first["status"] == "pending" and first["predicted_close"] is None
    assert "2026-12-23" in first["explanation"]


def test_live_keeps_going_when_news_prices_and_model_all_fail(tmp_path):
    root = demo_root(tmp_path)
    (root / ".env").write_text("EXA_API_KEY=secret-value\n", encoding="utf-8")
    raw = root / "data/raw"
    agent.write_jsonl(raw / "x.posts.jsonl", [
        {"exchange": "HK", "ticker": "0700.HK", "platform": "exa_news", "url": "https://example.com/new",
         "title": "Tencent rises", "text": "Tencent", "published_raw": "2026-12-23T01:00:00Z",
         "published_precision": "exact", "collected_utc": "2026-12-23T02:00:00+00:00"}])

    def capped(*args, **kwargs):
        raise SystemExit("Exa cap 2.5 USD reached at 2.495")

    def offline(*args, **kwargs):
        raise requests.ConnectionError("secret-value")

    result = agent.run(root, CONFIG, "live", NOW, small=True, collector=capped, fetcher=offline, ask=offline)
    status = {s["step"]: s["status"] for s in result["steps"]}
    assert status["collect"] == status["prices"] == status["score"] == "gap"
    assert [s["ticker"] for s in result["stocks"]] == agent.SMALL
    assert "secret-value" not in (root / "reports/report.json").read_text(encoding="utf-8")
    assert result["stocks"][0]["news_total"] == 2   # the demo label and the new unlabelled item


def test_publish_writes_once_and_never_after_the_open(tmp_path):
    root = demo_root(tmp_path)
    keep = lambda *a, **k: fake_prices()
    agent.run(root, CONFIG, "live", NOW, publishing=True, fetcher=keep)
    path = root / "forecasts/2026-12-24.json"
    frozen = path.read_text(encoding="utf-8")
    one = json.loads(frozen)["forecasts"][0]
    meta = json.loads(frozen)
    kept = path.with_suffix(".prices.csv")
    assert meta["prices_sha256"] == hashlib.sha256(kept.read_bytes()).hexdigest()
    assert one["model"] == "M1 (price only)" and {"low_close", "high_close", "news_score"} <= set(one) and "adjusted_close" not in one
    result = agent.run(root, CONFIG, "live", NOW, publishing=True, fetcher=keep)
    assert path.read_text(encoding="utf-8") == frozen
    assert any(s["step"] == "publish" and s["status"] == "refused" for s in result["steps"])
    path.unlink()
    agent.run(root, CONFIG, "live", datetime(2026, 12, 24, 3, 0, tzinfo=timezone.utc),
              publishing=True, fetcher=keep)
    assert not path.exists()
    with pytest.raises(SystemExit):
        agent.run(root, CONFIG, "demo", NOW, publishing=True)


def test_publish_holds_back_only_the_stock_with_a_missing_close(tmp_path):
    data = fake_prices()
    data.loc[(data.ticker == "0700.HK") & (data.date == date(2026, 12, 23)), ["close", "adj_close"]] = None
    root = demo_root(tmp_path)
    result = agent.run(root, CONFIG, "live", NOW, publishing=True, fetcher=lambda *a: data)
    sent = [r["ticker"] for p in (root / "forecasts").glob("*.json") for r in json.loads(p.read_text())["forecasts"]]
    assert sent and "0700.HK" not in sent
    assert any(s["step"] == "publish" and s["status"] == "gap" and "0700.HK" in s["reason"] for s in result["steps"])
    # the close arrives: the held stock goes into a late file, the first file is untouched
    first = (root / "forecasts/2026-12-24.json").read_text()
    agent.run(root, CONFIG, "live", NOW, publishing=True, fetcher=keep_all)
    assert (root / "forecasts/2026-12-24.json").read_text() == first
    late = json.loads((root / "forecasts/2026-12-24-late.json").read_text())["forecasts"]
    assert [r["ticker"] for r in late] == ["0700.HK"]


def keep_all(*a, **k):
    return fake_prices()


def test_a_failed_query_is_bought_again(tmp_path):
    rows = [("2026-12-20", "ok"), ("2026-12-21", "ok"), ("2026-12-21", "not_reached"), ("2026-12-22", "ok")]
    (tmp_path / "exa_20261224T100000Z.runs.jsonl").write_text("".join(
        json.dumps({"ticker": "0700.HK", "day": d, "status": s}) + "\n" for d, s in rows))
    assert agent.resume_day(tmp_path, CONFIG, ["0700.HK"], date(2026, 12, 24)) == date(2026, 12, 21)


def test_news_is_only_bought_up_to_the_latest_close(tmp_path):
    (tmp_path / ".env").write_text("EXA_API_KEY=x\n")
    raw = tmp_path / "data/raw"
    raw.mkdir(parents=True)
    (raw / "exa_20261224T160000Z.runs.jsonl").write_text("".join(
        json.dumps({"ticker": t, "day": "2026-12-24", "status": "ok", "cost_usd": 0}) + "\n" for t in TICKERS))
    asked = []

    def collector(config, key, raw_dir, start, end):
        asked.append((start, end))
        return None, raw_dir / "none.jsonl"

    for day, hour in ((27, 15), (28, 12)):
        agent.collect_news(tmp_path, CONFIG, TICKERS, datetime(2026, 12, day, hour, tzinfo=timezone.utc),
                           [], collector)
    assert asked == [(date(2026, 12, 25), date(2026, 12, 28))]


def test_score_reads_published_forecasts_and_never_edits_them(tmp_path):
    folder = tmp_path / "forecasts"
    folder.mkdir()
    one = {"ticker": "0700.HK", "target": "2026-12-23", "status": "ready", "base_close": 100.0,
           "predicted_close": 101.0, "low_close": 99.0, "high_close": 103.0}
    path = folder / "2026-12-23.json"
    path.write_text(json.dumps({"forecasts": [one, {**one, "ticker": "9988.HK", "target": "2026-12-28"}]}))
    before = path.read_text()
    data = fake_prices()
    data.loc[(data.ticker == "0700.HK") & (data.date == date(2026, 12, 23)), "close"] = 101.0
    rows = agent.score(tmp_path, CONFIG, NOW, fetcher=lambda *a: data)
    assert rows[0]["status"] == "scored" and rows[0]["error_bp"] == 0.0 and rows[0]["direction_hit"]
    assert rows[0]["in_range"] is True
    assert rows[1]["status"] == "pending" and rows[1]["actual_close"] is None
    data["close"] = None
    assert agent.score(tmp_path, CONFIG, NOW, fetcher=lambda *a: data)[0]["status"] == "scored"
    assert path.read_text() == before


def test_resume_starts_after_the_last_day_collected_when_it_was_over(tmp_path):
    runs = [{"ticker": "0700.HK", "day": d, "status": "ok", "cost_usd": 0} for d in ("2026-12-21", "2026-12-22")]
    agent.write_jsonl(tmp_path / "exa_20261222T100000Z.runs.jsonl", runs)   # the 22nd was still running
    assert agent.resume_day(tmp_path, CONFIG, ["0700.HK"], date(2026, 12, 24)) == date(2026, 12, 22)


def test_demo_export_keeps_listed_fields_only(tmp_path):
    raw = tmp_path / "data/raw"
    row = {"ticker": "0700.HK", "url": "u", "platform": "exa_news", "available_utc": None,
           "window_session": None, "label": "neutral"}
    agent.write_jsonl(raw / "clean/posts.jsonl", [{**row, "text": "body", "author": "someone"}])
    agent.write_jsonl(raw / "clean/scored.jsonl", [{**row, "text": "body", "author": "someone"}])
    fake_prices(["0700.HK"]).to_csv(raw / "prices.csv", index=False)
    assert agent.export_demo(tmp_path) == 1
    saved = agent.read_jsonl(tmp_path / "data/demo/scored.jsonl")
    assert set(saved[0]) == set(agent.DEMO_FIELDS)
    agent.write_jsonl(raw / "clean/posts.jsonl", [row, row])
    with pytest.raises(SystemExit):
        agent.export_demo(tmp_path)


def test_final_bar_is_pending_until_30_minutes_after_the_close():
    table = pd.DataFrame([{"ticker": "0700.HK", "origin": "2026-12-24", "target": "2026-12-28",
                           "close": 100.0, "m1": 0.01, "lo": None, "hi": None, "news_score": None}])
    close = agent.mc.close_utc("0700.HK", "2026-12-24")
    early = agent.predict(table, ["0700.HK"], close + timedelta(minutes=29))["0700.HK"]
    late = agent.predict(table, ["0700.HK"], close + timedelta(minutes=30))["0700.HK"]
    assert early["status"] == "pending" and "not settled" in early["reason"]
    assert late["status"] == "ready"


def test_preflight_passes_without_a_key_but_fails_on_a_dead_model(tmp_path):
    def down(*a, **k):
        raise agent.requests.ConnectionError()
    (tmp_path / "forecasts").mkdir()
    bad = {n: ok for n, ok, _ in agent.preflight(tmp_path, None, get=down)}
    assert bad["EXA_API_KEY in .env"] and not bad["local model (ollama serve)"]
