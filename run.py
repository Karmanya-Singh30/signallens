"""python run.py             ->  reports/rough.html (one stock per market)
python run.py --validate  ->  model errors and row counts

Both need `python -m src.clean` first; --validate also needs `python -m src.sentiment`.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

from src import model, prices, report

STOCKS = ["0700.HK", "005930.KS"]


def load_prices(config, now):
    """All stocks, saved on first use so a rerun gives the same numbers."""
    path = Path("data/raw/prices.csv")
    if path.exists():
        saved = pd.read_csv(path)
        saved["date"] = pd.to_datetime(saved["date"]).dt.date
        return saved
    tickers = [t for m in config["markets"].values() for t in m["stocks"]]
    data = prices.fetch(tickers, config["model"]["price_history_years"], now)
    path.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(path, index=False)
    return data


def validate(config, now):
    settings = config["model"]
    scored = [json.loads(line) for line in
              Path("data/raw/clean/scored.jsonl").read_text(encoding="utf-8").splitlines()]
    data = model.frame(load_prices(config, now), settings["volatility_sessions"])
    data = model.walk_forward(data, settings["ridge_alpha"], settings["train_only_sessions"])
    data = model.corrections(model.add_sentiment(data, scored), settings["ridge_alpha"],
                             settings["adjustment_cap_of_volatility"])
    done = data.dropna(subset=["m1", "y"])
    out = Path("results/walk_forward.csv")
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
    args = argparse.ArgumentParser()
    args.add_argument("--validate", action="store_true")
    args = args.parse_args()
    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    if args.validate:
        validate(config, now)
        return
    data = prices.fetch(STOCKS, config["model"]["price_history_years"], now)
    items = [json.loads(line) for line in Path("data/raw/clean/posts.jsonl").read_text(encoding="utf-8").splitlines()]
    sections = []
    for market in config["markets"].values():
        for ticker, stock in market["stocks"].items():
            if ticker in STOCKS:
                sections.append(report.stock_section(ticker, stock["name"], market["currency"], data, items))
    out = Path("reports/rough.html")
    out.parent.mkdir(exist_ok=True)
    out.write_text(report.page(sections, now.isoformat(timespec="minutes")), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
