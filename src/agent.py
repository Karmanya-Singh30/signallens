"""The controller: collect, clean, score, predict, explain, report.

It picks the next step from what is available and logs each step's status, cost and reason.
A missing key, network or local model never stops a run: it falls back to saved data and says so.
Reasons hold error type names only, never response bodies or keys.
"""
import hashlib
import json
import shutil
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

from src import clean, collect, levels, market_calendar as mc, model, prices, report, sentiment

SMALL = ["0700.HK", "005930.KS"]   # one stock per market
DEMO_FIELDS = ("ticker", "url", "platform", "available_utc", "window_session", "label")


def read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def read_prices(path):
    saved = pd.read_csv(path)
    saved["date"] = pd.to_datetime(saved["date"]).dt.date
    return saved


def tickers_of(config):
    return [t for m in config["markets"].values() for t in m["stocks"]]


def step(log, name, status, reason="", cost=0.0):
    log.append({"step": name, "status": status, "cost_usd": round(cost, 3), "reason": reason})
    print(f"[{name}] {status} {reason}".rstrip() + (f" ({cost:.3f} USD)" if cost else ""))


def export_demo(root):
    """Saved data a fresh clone can run from: prices and labels, no article text, titles or authors."""
    raw, demo = root / "data/raw", root / "data/demo"
    posts, scored = read_jsonl(raw / "clean/posts.jsonl"), read_jsonl(raw / "clean/scored.jsonl")
    if len(scored) < len(posts):
        raise SystemExit(f"only {len(scored)} of {len(posts)} items are labelled; run `python -m src.sentiment` first")
    write_jsonl(demo / "scored.jsonl", [{k: r.get(k) for k in DEMO_FIELDS} for r in scored])
    read_prices(raw / "prices.csv").to_csv(demo / "prices.csv", index=False)
    return len(scored)


def resume_day(raw, config, tickers, end):
    """First day that still needs news: an earlier day with a failed query, else the day after the last
    one collected after it had ended."""
    zones = {t: ZoneInfo(m["timezone"]) for m in config["markets"].values() for t in m["stocks"]}
    done, failed = {}, {}
    for path in raw.glob("exa_*.runs.jsonl"):
        stamp = datetime.strptime(path.name.split("_")[1].split(".")[0], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        answered = {}
        for run in read_jsonl(path):
            key = run["ticker"], date.fromisoformat(run["day"])
            answered[key] = answered.get(key, True) and run["status"] == "ok"
        for (ticker, day), ok in answered.items():
            next_day = day + timedelta(days=1)
            if not ok:
                failed.setdefault(ticker, set()).add(day)
            elif ticker in zones and stamp >= datetime(next_day.year, next_day.month, next_day.day,
                                                       tzinfo=zones[ticker]):
                done.setdefault(ticker, set()).add(day)
    # shortcut: with nothing saved, only the last 3 days are collected, so a fresh key spends little
    def first(ticker):
        complete = done.get(ticker, set())
        missing = failed.get(ticker, set()) - complete
        return min(missing) if missing else max(complete, default=end - timedelta(days=4)) + timedelta(days=1)

    return min(first(t) for t in tickers)


def collect_news(root, config, tickers, now, log, collector):
    raw = root / "data/raw"
    env = root / ".env"
    lines = env.read_text(encoding="utf-8-sig").splitlines() if env.exists() else []
    key = next((line.split("=", 1)[1].strip() for line in lines if line.startswith("EXA_API_KEY=")), "")
    if not key:
        return step(log, "collect", "skipped", "no EXA_API_KEY in .env; using saved data")
    # news after the latest close cannot reach a forecast yet, so it is not bought yet
    end = max(d for t in tickers for d in mc.sessions(t, now.date() - timedelta(days=14), now.date())
              if mc.close_utc(t, d) <= now)
    start = resume_day(raw, config, tickers, end)
    if start > end:
        return step(log, "collect", "skipped", "saved news is already current")
    markets = {code: {**m, "stocks": {t: s for t, s in m["stocks"].items() if t in tickers}}
               for code, m in config["markets"].items()}
    before = collect.spent(raw)
    status, reason = "ok", f"{start} to {end}"
    try:
        _, runs = collector({**config, "markets": markets}, key, raw, start, end)
        missed = sum(r["status"] != "ok" for r in read_jsonl(runs))
        if missed:
            status, reason = "gap", f"{reason}: {missed} requests failed"
    except SystemExit as error:   # spending cap or refused key: our own message, safe to show
        status, reason = "gap", f"{error}; continuing on saved data"
    except Exception as error:
        status, reason = "gap", f"{type(error).__name__}; continuing on saved data"
    step(log, "collect", status, reason, collect.spent(raw) - before)


def keep_quoted(data, saved):
    """A quote is only served until the next open, so keep a close taken from it."""
    if "source" not in saved:
        return
    for _, row in saved[saved["source"] == "yahoo_quote"].iterrows():
        unconfirmed = data["close"].isna() | (data["volume"] == 0 if "volume" in data else False)
        gap = (data["ticker"] == row["ticker"]) & (data["date"] == row["date"]) & unconfirmed
        if not gap.any():
            continue
        earlier = data[(data["ticker"] == row["ticker"]) & (data["date"] < row["date"])].dropna(subset=["close"])
        ratio = earlier["adj_close"].iloc[-1] / earlier["close"].iloc[-1] if len(earlier) else 1.0
        data.loc[gap, ["close", "adj_close", "missing", "source"]] = [
            row["close"], row["close"] * ratio, False, "yahoo_quote"]


def fetch_prices(root, config, now, log, fetcher):
    """All stocks, even for a small run: the market-wide feature needs every one of them."""
    path = root / "data/raw/prices.csv"
    try:
        data = fetcher(tickers_of(config), config["model"]["price_history_years"], now)
    except Exception as error:
        saved = path if path.exists() else root / "data/demo/prices.csv"
        step(log, "prices", "gap", f"{type(error).__name__}; using saved prices")
        return read_prices(saved)
    if "source" in data:   # a quote taken before the final bar settled is not a close: never save it
        early = (data["source"] == "yahoo_quote") & data.apply(
            lambda r: now < mc.close_utc(r["ticker"], r["date"]) + SETTLE, axis=1)
        data.loc[early, ["close", "adj_close", "missing"]] = [float("nan"), float("nan"), True]
    if path.exists():
        keep_quoted(data, read_prices(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(path, index=False)
    step(log, "prices", "ok", f"up to {data['date'].max()}")
    return data


def clean_and_score(root, config, log, ask):
    """Clean saved raw items and label new ones. Returns (cleaned items, labelled rows)."""
    raw = root / "data/raw"
    saved = {(r["ticker"], r["url"]): r for r in read_jsonl(root / "data/demo/scored.jsonl")}
    items = [item for path in sorted(raw.glob("*.posts.jsonl")) for item in read_jsonl(path)]
    if not items:
        step(log, "clean", "skipped", "no raw items")
        saved.update({(r["ticker"], r["url"]): r for r in read_jsonl(raw / "clean/scored.jsonl")})
        return [], list(saved.values())
    names = {t: s["name"] for m in config["markets"].values() for t, s in m["stocks"].items()}
    terms = {t: s["search"] for m in config["markets"].values() for t, s in m["stocks"].items()}
    kept, removed = clean.clean(items, terms, config["alert_patterns"], config["boilerplate_patterns"])
    write_jsonl(raw / "clean/posts.jsonl", kept)
    write_jsonl(raw / "clean/removed.jsonl", removed)
    step(log, "clean", "ok", f"{len(kept)} kept, {len(removed)} removed")

    name, cache = config["sentiment"]["model"], raw / "clean/sentiment_cache.jsonl"
    try:
        rows = sentiment.label_items(kept, name, names, cache, ask=ask)
        step(log, "score", "ok", f"{len(rows)} items labelled")
    except (requests.RequestException, ValueError, KeyError) as error:
        done = {key for key, _ in read_jsonl(cache)}
        rows = sentiment.label_items([i for i in kept if sentiment.cache_key(name, i) in done], name, names, cache)
        step(log, "score", "gap", f"{type(error).__name__}: local model unavailable; "
                                  f"{len(kept) - len(rows)} items have no sentiment")
    keep = {(i["ticker"], i["url"]) for i in kept}
    for r in removed:   # an item the cleaner now rejects must not come back from the saved demo labels
        if (r["ticker"], r["url"]) not in keep:
            saved.pop((r["ticker"], r["url"]), None)
    saved.update({(r["ticker"], r["url"]): r for r in rows})
    write_jsonl(raw / "clean/scored.jsonl", saved.values())
    return kept, list(saved.values())


def forecast_table(data, scored, config):
    """Every stock-session row with the M1-M4 predictions."""
    settings = config["model"]
    table = model.frame(data, settings["volatility_sessions"])
    table = model.walk_forward(table, settings["ridge_alpha"], settings["train_only_sessions"])
    table = model.corrections(model.add_sentiment(table, scored), settings["ridge_alpha"],
                              settings["adjustment_cap_of_volatility"])
    return model.intervals(table)


SETTLE = timedelta(minutes=30)   # the final bar of a session is not trusted until this long after the close


def predict(table, tickers, now=None):
    """One forecast per ticker, for the session after its latest finished one."""
    out = {}
    for ticker in tickers:
        row = table[table["ticker"] == ticker].sort_values("origin").iloc[-1]
        entry = {"origin": str(row["origin"]), "target": str(row["target"]), "status": "pending",
                 "reason": None, "model": None, "base_close": None, "predicted_close": None,
                 "change_pct": None, "low_close": None, "high_close": None, "news_score": None}
        settles = mc.close_utc(ticker, row["origin"]) + SETTLE
        if now is not None and now < settles:
            entry["reason"] = f"the {row['origin']} final bar is not settled until {settles:%H:%M} UTC"
        elif pd.isna(row["close"]):
            entry["reason"] = f"no close yet from the price source for {row['origin']}"
        elif pd.isna(row["m1"]):
            entry["reason"] = "not enough price history"
        else:
            entry.update(status="ready", model="M1 (price only)", base_close=round(float(row["close"]), 2),
                         predicted_close=round(float(row["close"] * np.exp(row["m1"])), 2),
                         change_pct=round(float(np.expm1(row["m1"]) * 100), 6))
            if pd.notna(row["lo"]):
                entry.update(low_close=round(float(row["close"] * np.exp(row["lo"])), 2),
                             high_close=round(float(row["close"] * np.exp(row["hi"])), 2))
        if pd.notna(row["news_score"]):
            entry["news_score"] = round(float(row["news_score"]), 3)
        out[ticker] = entry
    return out


def explain(entry, in_window):
    """Fixed template, so every number in the text comes from the data."""
    if entry["status"] != "ready":
        return f"Forecast pending: {entry['reason']}."
    tone = ("no news sentiment" if entry["news_score"] is None
            else f"news sentiment {entry['news_score']:+.2f} on a -1 to +1 scale")
    low, high, base = entry["low_close"], entry["high_close"], entry["base_close"]
    if low is None:
        beside = "No range yet: too few past misses to measure one."
    else:
        beside = (f"The 80% range is {(low / base - 1) * 100:+.1f}% to {(high / base - 1) * 100:+.1f}%, "
                  + ("which includes the last close, so there is no clear direction."
                     if low <= base <= high else "which does not include the last close."))
    return (f"The forecast, from prices only, puts the {entry['target']} close {entry['change_pct']:+.2f}% "
            f"from the {entry['origin']} close. {beside} {in_window} news items in the window, {tone}; "
            "news does not change the forecast. This is a model estimate, not a reason to trade.")


def quoted(data, ticker, origin):
    if "source" not in data:
        return ""
    used = data[(data["ticker"] == ticker) & (data["date"].astype(str) == origin)]["source"]
    return (" The last close is from Yahoo's quote data: its daily bar had none or was unconfirmed."
            if (used == "yahoo_quote").any() else "")


def stock_extras(data, items, posts, ticker, origin, last_close):
    """Chart levels, what social posters said, and how the news in the window splits by source."""
    social = [p for p in posts if p["platform"] not in levels.NEWS_PLATFORMS]
    chart = levels.chart_levels(data, ticker)
    position = None
    if social:
        position = {"long": 0, "short": 0, "sold": 0, "unknown": 0}
        for p in social:
            if p["ticker"] == ticker:
                position[levels.position(f"{p.get('title') or ''}\n{p.get('text') or ''}")] += 1
    sources = {}
    for i in items:
        if i.get("window_session") == origin:
            counts = sources.setdefault(i.get("platform") or "unknown",
                                        {"items": 0, "bullish": 0, "neutral": 0, "bearish": 0})
            counts["items"] += 1
            if i.get("label") in counts:
                counts[i["label"]] += 1
    return {"support": chart and round(chart[0], 2), "resistance": chart and round(chart[1], 2),
            "position": position, "sources": sources,
            "stated_levels": levels.crowd_levels(social, ticker, last_close) if social else None,
            "coverage": "social and news" if social else "news only; no social source"}


def outcomes(root):
    """Latest scored published forecast per ticker, from `--score`."""
    path = root / "results/scores.json"
    rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    return {r["ticker"]: r for r in sorted(rows, key=lambda r: r["target"]) if r["status"] == "scored"}


def use_frozen(root, result, data):
    """Where a forecast was already published for a target date, show that file's numbers, not a rerun's."""
    for s in result["stocks"]:
        for path in sorted((root / "forecasts").glob(f"{s['target']}*.json")):
            saved = json.loads(path.read_text(encoding="utf-8"))
            row = next((r for r in saved["forecasts"] if r["ticker"] == s["ticker"]), None)
            if row:
                s.update(row, frozen=saved.get("published_utc"))
                s["explanation"] = explain(s, s["news_in_window"]) + quoted(data, s["ticker"], s["origin"])


def build_report(data, scored, posts, config, tickers, forecasts, log, now, source):
    items = {(r["ticker"], r["url"]): r for r in scored}
    for post in posts:   # titles and unlabelled items come from the cleaned posts
        key = (post["ticker"], post["url"])
        items[key] = {**items.get(key, {}), **{k: post.get(k) for k in ("ticker", "url", "title",
                                                                       "available_utc", "window_session",
                                                                       "platform")}}
    stocks = []
    for market in config["markets"].values():
        for ticker, stock in market["stocks"].items():
            if ticker not in tickers:
                continue
            have = data[(data["ticker"] == ticker) & ~data["missing"]].sort_values("date")
            mine = sorted((i for i in items.values() if i["ticker"] == ticker),
                          key=lambda i: i.get("available_utc") or "", reverse=True)
            entry = forecasts[ticker]
            used = [i for i in mine if i.get("window_session") == entry["origin"]]
            in_window = len(used)
            last_close = round(float(have["close"].iloc[-1]), 2)
            stocks.append({"ticker": ticker, "name": stock["name"], "currency": market["currency"], **entry,
                           **stock_extras(data, mine, posts, ticker, entry["origin"], last_close),
                           "frozen": None,
                           "last_date": str(have["date"].iloc[-1]),
                           "last_close": last_close,
                           "closes": [round(float(c), 2) for c in have["close"].tail(60)],
                           "news_total": len(mine), "news_in_window": in_window,
                           "explanation": explain(entry, in_window) + quoted(data, ticker, entry["origin"]),
                           "links": [{k: i.get(k) for k in ("url", "title", "available_utc")} for i in used[:15]]})
    return {"generated": now.isoformat(timespec="minutes"), "data": source, "stocks": stocks, "steps": log}


def write_report(root, result):
    out = root / "reports"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "index.html").write_text(report.render(result), encoding="utf-8")


def publish(root, result, now, log):
    """Freeze one file per target date. Published files are never overwritten."""
    folder = root / "forecasts"
    folder.mkdir(exist_ok=True)
    frozen = {(r["ticker"], r["target"]) for p in folder.glob("*.json")
              for r in json.loads(p.read_text(encoding="utf-8"))["forecasts"]}
    by_target = {}
    for s in result["stocks"]:   # one stock with a missing close is held back, never blocks the rest
        if s["status"] == "ready" and (s["ticker"], s["target"]) not in frozen:
            by_target.setdefault(s["target"], []).append(
                {k: s[k] for k in ("ticker", "origin", "target", "status", "reason", "model",
                                   "base_close", "predicted_close", "change_pct", "low_close", "high_close",
                                   "news_score")})
    held = [s["ticker"] for s in result["stocks"] if s["status"] != "ready"]
    if held:
        step(log, "publish", "gap", f"held back, not ready: {', '.join(held)}; run again when their close arrives")
    if not by_target and not held:
        step(log, "publish", "refused", "every forecast is already published")
    for target, rows in sorted(by_target.items()):
        opened = [r["ticker"] for r in rows if mc.open_utc(r["ticker"], target) <= now]
        path = next((q for q in (folder / f"{target}.json", folder / f"{target}-late.json") if not q.exists()), None)
        if opened:
            step(log, "publish", "refused", f"{target} has already opened")
        elif path is None:
            step(log, "publish", "refused", f"{target} already has its late file")
        else:
            with path.open("x", encoding="utf-8") as out:
                gaps = [f"{s['step']}: {s['reason']}" for s in log if s["status"] == "gap"]
                snapshot = root / "data/raw/prices.csv"   # kept beside the forecast: Yahoo can revise old prices
                shutil.copyfile(snapshot, path.with_suffix(".prices.csv"))
                json.dump({"published_utc": now.isoformat(timespec="seconds"), "gaps": gaps,
                           "prices_sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest(),
                           "range": {"level": model.RANGE_LEVEL,
                                     "past_coverage": {x: p["range"] for x, p in result["comparison"].items()}},
                           "forecasts": rows}, out, indent=1)
            step(log, "publish", "ok", f"wrote {path.name}; commit and push it")


def preflight(root, now, get=requests.get):
    """Checks to pass before a live run or a publish: (name, ok, detail). Never prints a key."""
    env = root / ".env"
    has_key = env.exists() and any(l.startswith("EXA_API_KEY=") and l.split("=", 1)[1].strip()
                                   for l in env.read_text(encoding="utf-8-sig").splitlines())
    try:
        get(sentiment.OLLAMA.replace("/api/chat", "/api/tags"), timeout=5).raise_for_status()
        up = True
    except requests.RequestException:
        up = False
    # news does not change the forecast, so a missing key is a warning, not a failure
    out = [("EXA_API_KEY in .env", True, "set" if has_key else "not set: saved news is used, no new news collected"),
           ("local model (ollama serve)", up, "reachable" if up else "not running: run `ollama serve`")]
    for target in sorted({p.stem.removesuffix("-late") for p in (root / "forecasts").glob("*.json")}):
        out.append((f"{target} published", True, "already frozen"))
    return out


def run(root, config, mode, now, small=False, publishing=False,
        collector=collect.collect, fetcher=prices.fetch, ask=sentiment.ask, clock=None):
    """mode "demo" uses data/demo only and never the network; "live" refreshes everything."""
    if publishing and (mode != "live" or small):
        raise SystemExit("--publish needs a full --live run")
    log, tickers = [], SMALL if small else tickers_of(config)
    if mode == "demo":
        demo = root / "data/demo"
        if not (demo / "prices.csv").exists():
            raise SystemExit("no saved demo data in data/demo")
        data, scored, posts = read_prices(demo / "prices.csv"), read_jsonl(demo / "scored.jsonl"), []
        step(log, "collect", "skipped", "demo: saved data, no network")
    else:
        collect_news(root, config, tickers, now, log, collector)
        data = fetch_prices(root, config, now, log, fetcher)
        posts, scored = clean_and_score(root, config, log, ask)
    table = forecast_table(data, scored, config)
    forecasts = predict(table, tickers, now)
    pending = sum(f["status"] != "ready" for f in forecasts.values())
    step(log, "predict", "gap" if pending else "ok", f"{len(forecasts) - pending} ready, {pending} pending")
    result = build_report(data, scored, posts, config, tickers, forecasts, log, now, mode)
    step(log, "explain", "ok", "template text only")
    raw = root / "data/raw"
    days = {}
    for item in scored:
        key = ((item.get("available_utc") or "undated")[:10], item.get("platform") or "unknown")
        days[key] = days.get(key, 0) + 1
    result.update(
        comparison=model.compare(table, config["model"]["sentiment_test_from"]),
        coverage=[{"day": d, "source": s, "items": n} for (d, s), n in sorted(days.items())],
        spend={"usd": round(collect.spent(raw), 3), "cap": config["exa"]["cap_usd"]}
        if list(raw.glob("exa_*.runs.jsonl")) else None,
        scores=outcomes(root))
    if publishing:
        publish(root, result, clock() if clock else now, log)   # a long run must not stamp or check a stale time
    use_frozen(root, result, data)
    step(log, "report", "ok", "reports/index.html and reports/report.json")
    write_report(root, result)
    return result


def score(root, config, now, fetcher=prices.fetch):
    """Compare published forecasts with actual closes. Reads forecasts/, never writes there."""
    log = []
    data = fetch_prices(root, config, now, log, fetcher)
    closes = {(t, str(d)): c for t, d, c in zip(data["ticker"], data["date"], data["close"]) if pd.notna(c)}
    out = root / "results/scores.json"
    old = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
    scored = {(r["ticker"], r["target"]): r for r in old if r["status"] == "scored"}
    rows = []
    for path in sorted((root / "forecasts").glob("*.json")):
        for f in json.loads(path.read_text(encoding="utf-8"))["forecasts"]:
            actual = closes.get((f["ticker"], f["target"]))
            row = {**f, "status": "pending", "actual_close": None, "error_bp": None, "direction_hit": None}
            if f["status"] == "ready" and actual is not None:
                base, predicted = f["base_close"], f["predicted_close"]
                row.update(status="scored", actual_close=round(float(actual), 2),
                           error_bp=round(float(abs(np.log(actual / predicted)) * 1e4), 1),
                           direction_hit=bool(np.sign(predicted - base) == np.sign(actual - base)),
                           m0_error_bp=round(float(abs(np.log(actual / base)) * 1e4), 1))
                if f.get("low_close") is not None:
                    row["in_range"] = bool(f["low_close"] <= actual <= f["high_close"])
            # a later price outage must not undo a score already taken
            rows.append(scored.get((f["ticker"], f["target"]), row) if row["status"] == "pending" else row)
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    done = sum(r["status"] == "scored" for r in rows)
    step(log, "score forecasts", "ok", f"{done} scored, {len(rows) - done} pending, in results/scores.json")
    return rows
