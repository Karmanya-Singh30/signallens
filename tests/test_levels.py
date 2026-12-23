import pandas as pd

from src import levels


def post(url, text, platform="board", author=None):
    return {"ticker": "0700.HK", "platform": platform, "url": url, "title": "", "text": text,
            "author_key": author}


def test_sold_is_exited_and_vague_or_mixed_is_unknown():
    assert levels.position("I sold this morning") == "sold"
    assert levels.position("我做空了") == "short"
    assert levels.position("삼성 보유중") == "long"
    assert levels.position("Funds sold the stock") == "unknown"
    assert levels.position("I sold half, I'm still holding") == "unknown"


def test_price_calls_read_units_and_skip_percentages():
    assert levels.price_calls("목표가 30만원, support at 450.5") == {("target", 300000.0), ("support", 450.5)}
    assert levels.price_calls("target 20% upside, resistance: 1,200") == {("resistance", 1200.0)}


def test_levels_count_distinct_people_and_ignore_news():
    posts = [post("a", "support 400", author="x"), post("b", "support 400", author="x"),
             post("c", "support 400", author="y"), post("d", "target 500", author="y"),
             post("e", "target 999", platform="exa_news"), post("f", "target 5")]
    assert levels.crowd_levels(posts, "0700.HK", 420) == [("support", 400.0, 2), ("target", 500.0, 1)]


def test_chart_levels_skip_missing_sessions_and_need_enough():
    df = pd.DataFrame({"ticker": "A", "date": range(22), "low": [1.0] * 22, "high": [2.0] * 22,
                       "missing": False})
    df.loc[21, ["low", "high", "missing"]] = [0.0, 9.0, True]
    df.loc[0, ["low", "high"]] = [0.5, 8.0]   # older than the 20 sessions used
    assert levels.chart_levels(df, "A") == (1.0, 2.0)
    assert levels.chart_levels(df.head(10), "A") is None
