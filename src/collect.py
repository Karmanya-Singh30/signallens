"""News through Exa. One request per stock, local day and query. Raw output stays in data/raw/.

python -m src.collect [--from 2026-12-22]
"""
import argparse
import json
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import requests
import yaml

URL = "https://api.exa.ai/search"


def blocked(url, domains):
    host = (urlsplit(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in domains)


def precision(published):
    # Exa gives midnight UTC when it only knows the day
    if not published:
        return "none"
    return "date" if len(published) == 10 or "T00:00:00" in published else "time"


def queries(stock):
    local = next(t for t in stock["search"] if not t.isascii())
    suffix = "주가" if "가" <= local[0] <= "힣" else "股價"
    return [f"{stock['name']} stock", f"{local} {suffix}"]


def spent(raw_dir):
    return sum(json.loads(line)["cost_usd"]
               for f in raw_dir.glob("exa_*.runs.jsonl")
               for line in f.read_text(encoding="utf-8").splitlines())


def collect(config, key, raw_dir, start, end, post=requests.post, now=None, sleep=time.sleep):
    now = now or datetime.now(timezone.utc)
    exa, deny = config["exa"], config["blocked_domains"]
    estimate = exa["cost_per_request_usd"]
    raw_dir.mkdir(parents=True, exist_ok=True)
    total = spent(raw_dir)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    posts_path, runs_path = raw_dir / f"exa_{stamp}.posts.jsonl", raw_dir / f"exa_{stamp}.runs.jsonl"
    seen = set()
    with posts_path.open("x", encoding="utf-8") as posts, runs_path.open("x", encoding="utf-8") as runs:
        for exchange, market in config["markets"].items():
            tz = ZoneInfo(market["timezone"])
            for ticker, stock in market["stocks"].items():
                day = start
                while day <= end:
                    lo = datetime(day.year, day.month, day.day, tzinfo=tz)
                    hi = lo + timedelta(days=1, milliseconds=-1)
                    for query in queries(stock):
                        if total + estimate > exa["cap_usd"]:
                            raise SystemExit(f"Exa cap {exa['cap_usd']} USD reached at {total:.3f}")
                        body = {"query": query, "category": "news", "numResults": exa["results_per_query"],
                                "startPublishedDate": lo.astimezone(timezone.utc).isoformat(timespec="milliseconds"),
                                "endPublishedDate": hi.astimezone(timezone.utc).isoformat(timespec="milliseconds"),
                                "excludeDomains": deny,
                                "contents": {"text": {"maxCharacters": exa["text_chars"]}}}
                        run = {"ticker": ticker, "day": day.isoformat(), "query": query,
                               "status": "not_reached", "returned": 0, "kept": 0, "sampled": False, "cost_usd": estimate}
                        lost = 0
                        try:
                            for attempt in (1, 2):   # one retry: rate limit, server error or dropped connection
                                try:
                                    r = post(URL, headers={"x-api-key": key}, json=body, timeout=60)
                                except (requests.Timeout, requests.ConnectionError):
                                    if attempt == 2:
                                        raise
                                    lost = estimate   # the lost request may still have been billed
                                else:
                                    if r.status_code != 429 and r.status_code < 500:
                                        break
                                if attempt == 1:
                                    sleep(2)
                            if r.status_code in (401, 402, 403):  # bad key or no credit: never carry on
                                raise SystemExit(f"Exa refused the request ({r.status_code}); stopping")
                            if r.status_code != 200:
                                run["http"] = r.status_code
                            else:
                                data = r.json()
                                results = data["results"]
                                run.update(status="ok", returned=len(results),
                                           sampled=len(results) >= exa["results_per_query"],
                                           cost_usd=(data.get("costDollars") or {}).get("total", estimate))
                                for x in results:
                                    url = x.get("url") or ""
                                    if not url or blocked(url, deny) or (ticker, url) in seen:
                                        continue
                                    seen.add((ticker, url))
                                    run["kept"] += 1
                                    posts.write(json.dumps({
                                        "exchange": exchange, "ticker": ticker, "platform": "exa_news",
                                        "post_id": url, "url": url, "title": x.get("title"), "text": x.get("text"),
                                        "published_raw": x.get("publishedDate"),
                                        "published_precision": precision(x.get("publishedDate")),
                                        "collected_utc": now.isoformat(), "query": query,
                                        "query_day": day.isoformat()}, ensure_ascii=False) + "\n")
                        except (requests.RequestException, ValueError, KeyError) as error:
                            run["error"] = type(error).__name__
                        run["cost_usd"] += lost
                        total += run["cost_usd"]
                        runs.write(json.dumps(run, ensure_ascii=False) + "\n")
                        runs.flush()
                        posts.flush()
                    day += timedelta(days=1)
    return posts_path, runs_path


def main():
    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    window = config["window"]
    parser = argparse.ArgumentParser()
    parser.add_argument("--from", dest="start", type=date.fromisoformat, default=window["start"])
    args = parser.parse_args()
    key = next(line.split("=", 1)[1].strip() for line in Path(".env").read_text(encoding="utf-8-sig").splitlines()
               if line.startswith("EXA_API_KEY="))
    posts_path, runs_path = collect(config, key, Path("data/raw"), args.start, window["end"])
    runs = [json.loads(line) for line in runs_path.read_text(encoding="utf-8").splitlines()]
    print(f"{posts_path}: {sum(r['kept'] for r in runs)} items, {len(runs)} requests, "
          f"{sum(r['status'] != 'ok' for r in runs)} not reached, {spent(Path('data/raw')):.3f} USD spent in all")


if __name__ == "__main__":
    main()
