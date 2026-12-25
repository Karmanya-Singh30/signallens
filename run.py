"""python run.py                  same as --demo
python run.py --demo           report from saved data in data/demo; no keys, no network
python run.py --validate       model errors and row counts
python run.py --live [--small] refresh news, prices and sentiment, then report (--small: one stock per market)
python run.py --live --publish also freeze the forecasts in forecasts/
python run.py --score          compare frozen forecasts with actual closes
python run.py --export-demo    rebuild data/demo from data/raw

Reports go to reports/index.html and reports/report.json.
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path

import yaml

from src import agent, model, prices

ROOT = Path(__file__).resolve().parent


def validate(config, now, root=ROOT):
    settings = config["model"]
    raw, demo = root / "data/raw", root / "data/demo"
    if (raw / "clean/scored.jsonl").exists():
        scored = agent.read_jsonl(raw / "clean/scored.jsonl")
        posts = agent.read_jsonl(raw / "clean/posts.jsonl")
        if len(scored) < len(posts):   # unlabelled news would silently count as unavailable
            raise SystemExit(f"only {len(scored)} of {len(posts)} items are labelled; run `python -m src.sentiment` first")
        if not (raw / "prices.csv").exists():   # saved on first use so a rerun gives the same numbers
            data = prices.fetch(agent.tickers_of(config), settings["price_history_years"], now)
            data.to_csv(raw / "prices.csv", index=False)
        data = agent.read_prices(raw / "prices.csv")
    else:
        scored = agent.read_jsonl(demo / "scored.jsonl")
        data = agent.read_prices(demo / "prices.csv")
    data = agent.forecast_table(data, scored, config)
    done = data.dropna(subset=["m1", "y"])
    out = root / "results/walk_forward.csv"
    out.parent.mkdir(exist_ok=True)
    done.to_csv(out, index=False)

    print("PROVISIONAL until the final data pull and freeze.")
    for exchange, part in model.compare(data, settings["sentiment_test_from"]).items():
        low, high = part["interval"]
        print(f"\n{exchange} long test, {part['from']} to {part['to']}")
        for m in part["long"]:
            print("  ", show(m))
        print(f"   M1 minus M0 error, 95% by day: {low:+.1f} to {high:+.1f} bp")
        if not part["recent"]:
            print("   sentiment test: no rows yet")
            continue
        print(f"{exchange} sentiment test (exploratory): {part['recent'][0]['rows']} rows, "
              f"with news {part['recent_with_news']}, with social {part['recent_with_social']}")
        for m in part["recent"]:
            print("  ", show(m))
        if not part["recent_with_social"]:
            print("   no social source: M2 equals M1 and M4 equals M3, so social value is not testable")


def show(m):
    hits = "" if m["hits"] is None else f", direction {m['hits']}/{m['rows']}"
    return (f"{m['model'].upper()}: error {m['mae_bp']:.1f} bp{hits} "
            f"(always up {m['always_up_hits']}/{m['rows']}), {m['rows']} rows, {m['days']} days")


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    for flag in ("--demo", "--validate", "--live", "--score", "--export-demo", "--preflight"):
        mode.add_argument(flag, action="store_true")
    parser.add_argument("--small", action="store_true")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    if args.validate:
        validate(config, now)
    elif args.score:
        agent.score(ROOT, config, now)
    elif args.preflight:
        checks = agent.preflight(ROOT, now)
        for name, ok, detail in checks:
            print(f"{'ok  ' if ok else 'FAIL'} {name}: {detail}")
        raise SystemExit(0 if all(ok for _, ok, _ in checks) else 1)
    elif args.export_demo:
        print(f"data/demo: {agent.export_demo(ROOT)} labelled items")
    else:
        agent.run(ROOT, config, "live" if args.live else "demo", now, args.small, args.publish,
                  clock=lambda: datetime.now(timezone.utc))


if __name__ == "__main__":
    main()
