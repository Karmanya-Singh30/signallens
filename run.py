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
    data = model.frame(data, settings["volatility_sessions"])
    data = model.walk_forward(data, settings["ridge_alpha"], settings["train_only_sessions"])
    data = model.corrections(model.add_sentiment(data, scored), settings["ridge_alpha"],
                             settings["adjustment_cap_of_volatility"])
    done = data.dropna(subset=["m1", "y"])
    out = root / "results/walk_forward.csv"
    out.parent.mkdir(exist_ok=True)
    done.to_csv(out, index=False)

    print("PROVISIONAL until the final data pull and freeze.")
    for exchange, rows in done.groupby("exchange"):
        low, high = model.day_interval(rows, "m1")
        print(f"\n{exchange} long test, {rows['target'].min()} to {rows['target'].max()}")
        for name in ("m0", "m1"):
            print("  ", show(model.metrics(rows, name)))
        print(f"   M1 minus M0 error, 95% by day: {low:+.1f} to {high:+.1f} bp")
        recent = rows[rows["target"] >= settings["sentiment_test_from"]]
        if recent.empty:
            print("   sentiment test: no rows yet")
            continue
        print(f"{exchange} sentiment test (exploratory): {len(recent)} rows, "
              f"with news {recent['news_score'].notna().sum()}, with social {recent['social_score'].notna().sum()}")
        for name in ("m0", "m1", "m2", "m3", "m4"):
            print("  ", show(model.metrics(recent, name)))
        if recent["social_score"].isna().all():
            print("   no social source: M2 equals M1 and M4 equals M3, so social value is not testable")


def show(m):
    hits = "" if m["hits"] is None else f", direction {m['hits']}/{m['rows']}"
    return (f"{m['model'].upper()}: error {m['mae_bp']:.1f} bp{hits} "
            f"(always up {m['always_up_hits']}/{m['rows']}), {m['rows']} rows, {m['days']} days")


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    for flag in ("--demo", "--validate", "--live", "--score", "--export-demo"):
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
    elif args.export_demo:
        print(f"data/demo: {agent.export_demo(ROOT)} labelled items")
    else:
        agent.run(ROOT, config, "live" if args.live else "demo", now, args.small, args.publish)


if __name__ == "__main__":
    main()
