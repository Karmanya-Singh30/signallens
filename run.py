"""python run.py  ->  reports/rough.html (one stock per market). Needs `python -m src.clean` first."""
import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

from src import prices, report

STOCKS = ["0700.HK", "005930.KS"]


def main():
    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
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
