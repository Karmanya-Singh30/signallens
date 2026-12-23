"""Stated positions and price levels in social posts, and the chart levels they are compared with.

News is never read here: an analyst target in a news item is not what posters call.
"""
import re

import numpy as np

NEWS_PLATFORMS = {"exa_news"}

# shortcut: first-person phrase lists only, so unusual wording is "unknown"; extend once social posts exist.
POSITION = {
    "long": r"\bI(?:'m| am) long\b|\bI(?:'m| am)? (?:still )?holding\b|\bI (?:just )?bought\b|"
            r"我(?:还|還)?持有|我(?:刚|剛)?(?:买入|買入)了|(?:매수|보유) ?중|매수했",
    "short": r"\bI(?:'m| am) short\b|\bI (?:just )?shorted\b|我(?:做空|沽空)了|공매도 ?(?:쳤|들어갔)",
    "sold": r"\bI (?:just )?sold\b|我(?:已经|已經)?(?:卖了|賣了|清仓|清倉)|매도했|팔았",
}
KINDS = {
    "target": r"price target|target price|target|목표가|目標價|目标价",
    "support": r"support|지지선|支持位|支撐位|支撑位",
    "resistance": r"resistance|저항선|阻力位",
}
NUMBER = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(\s?만)?(?![\d.]*\s?%)"


def position(text):
    """"long", "short" or "sold" (exited, not short); "unknown" if none or more than one is stated."""
    found = [name for name, pattern in POSITION.items() if re.search(pattern, text or "", re.IGNORECASE)]
    return found[0] if len(found) == 1 else "unknown"


def price_calls(text):
    """{(kind, price)} for numbers that directly follow a level word."""
    calls = set()
    for kind, words in KINDS.items():
        pattern = rf"(?:{words})(?:\s?(?:is|at|of|:|：|은|는|가|在|为|為))?\s?(?:HK\$|\$|₩)?\s?{NUMBER}"
        for number, man in re.findall(pattern, text or "", re.IGNORECASE):
            calls.add((kind, float(number.replace(",", "")) * (10_000 if man else 1)))
    return calls


def crowd_levels(posts, ticker, last_close):
    """[(kind, price, people)] from social posts, most named first.

    Prices more than 2x away from the last close are dropped as dates, counts or another stock.
    """
    people = {}
    for post in posts:
        if post["ticker"] != ticker or post["platform"] in NEWS_PLATFORMS:
            continue
        # shortcut: without an author key one post counts as one person; key on the author once a source has it.
        person = post.get("author_key") or post["url"]
        for call in price_calls(f"{post.get('title') or ''}\n{post.get('text') or ''}"):
            if last_close / 2 <= call[1] <= last_close * 2:
                people.setdefault(call, set()).add(person)
    return sorted(((kind, price, len(who)) for (kind, price), who in people.items()),
                  key=lambda row: (-row[2], row[0], row[1]))


def chart_levels(prices, ticker, sessions=20):
    """(low, high) of the last `sessions` finished sessions that have data, or None if there are too few."""
    df = prices[(prices["ticker"] == ticker) & ~prices["missing"]].sort_values("date").tail(sessions)
    low, high = df["low"].min(), df["high"].max()
    if len(df) < sessions or np.isnan(low) or np.isnan(high):
        return None
    return float(low), float(high)
