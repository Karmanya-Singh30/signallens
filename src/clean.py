"""Clean collected news items: python -m src.clean"""
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import yaml

from src.align import available_utc, window_session

ROOT = Path(__file__).resolve().parents[1]
REASONS = ("duplicate_url", "author_link", "ad_or_alert", "unrelated", "copied_headline")


def clean(items, terms, patterns, boilerplate=()):
    """Return (kept, removed); inputs are not mutated."""
    survivors, removed, seen = [], [], set()
    for item in sorted(items, key=lambda i: datetime.fromisoformat(i["collected_utc"].replace("Z", "+00:00"))):
        key = (item["ticker"], item["url"])
        title = item["title"] or ""
        body = item["text"] or ""
        for pattern in boilerplate:   # publisher footers name Naver/Kakao without being about them
            body = re.sub(pattern, " ", body)
        haystack = f"{title} {body}".casefold()
        if key in seen:
            removed.append({**item, "reason": "duplicate_url"})
        elif "/@" in item["url"]:   # links are published, and /@name is a person's handle. shortcut: drops the item; a social source with such links needs the link hidden instead
            removed.append({**item, "reason": "author_link"})
        elif any(re.search(p, title) for p in patterns):
            removed.append({**item, "reason": "ad_or_alert"})
        elif not any(t.casefold() in haystack for t in terms[item["ticker"]]):
            removed.append({**item, "reason": "unrelated"})
        else:
            survivors.append((item, available_utc(item)))
        seen.add(key)

    def headline(item):
        norm = "".join(c for c in (item["title"] or "").casefold() if c.isalnum())
        return (item["ticker"], norm) if norm else None

    latest = datetime.max.replace(tzinfo=timezone.utc)
    winners = {}
    for index, (item, available) in enumerate(survivors):
        key = headline(item)
        if key and (key not in winners or (available or latest) < winners[key][0]):
            winners[key] = (available or latest, index)

    kept = []
    for index, (item, available) in enumerate(survivors):
        key = headline(item)
        if key and winners[key][1] != index:
            removed.append({**item, "reason": "copied_headline"})
            continue
        session = window_session(item["ticker"], available)
        kept.append({**item,
                     "available_utc": available and available.isoformat(),
                     "window_session": session and session.isoformat()})
    return kept, removed


def main():
    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    terms = {ticker: [stock["name"], *stock["search"]]
             for market in config["markets"].values()
             for ticker, stock in market["stocks"].items()}
    items = []
    for path in sorted((ROOT / "data/raw").glob("*.posts.jsonl")):
        with path.open(encoding="utf-8") as f:
            items += [json.loads(line) for line in f if line.strip()]
    kept, removed = clean(items, terms, config["alert_patterns"], config["boilerplate_patterns"])

    out = ROOT / "data/raw/clean"
    out.mkdir(parents=True, exist_ok=True)
    trimmed = [{k: r[k] for k in ("ticker", "url", "reason")} for r in removed]
    for name, rows in (("posts.jsonl", kept), ("removed.jsonl", trimmed)):
        with (out / name).open("w", encoding="utf-8") as f:
            f.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)

    counts = Counter(r["reason"] for r in removed)
    print(f"read {len(items)}, kept {len(kept)}, removed {len(removed)}")
    for reason in REASONS:
        print(f"  {reason}: {counts[reason]}")


if __name__ == "__main__":
    main()
