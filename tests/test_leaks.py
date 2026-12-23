"""No forecast may move when something it could not have known changes."""
import datetime as dt

import numpy as np
import pandas as pd

from src import align, model
from src import market_calendar as mc
from tests.test_model import make_prices, news

FORECASTS = ["m1", "m2", "m3", "m4"]


def run(prices, rows):
    data = model.walk_forward(model.frame(prices), alpha=1.0, train_only_sessions=30)
    return model.corrections(model.add_sentiment(data, rows), 1.0, cap=10.0)   # wide cap so nothing is hidden


def unchanged_up_to(a, b, day):
    keep = a["target"] <= day
    pd.testing.assert_frame_equal(a.loc[keep, FORECASTS], b.loc[keep, FORECASTS])


def setup():
    prices = make_prices()
    rows = news(model.frame(prices))
    day = sorted(prices["date"].unique())[-15]
    return prices, rows, day


def test_prices_from_the_target_day_on_cannot_move_its_forecast():
    prices, rows, day = setup()
    later = prices.copy()
    mask = later["date"] >= day
    later.loc[mask, ["close", "adj_close"]] *= np.random.default_rng(9).uniform(0.5, 1.5, (mask.sum(), 1))
    before, after = run(prices, rows), run(later, rows)
    assert before["m3"].notna().any() and not before["y"].equals(after["y"])
    unchanged_up_to(before, after, day)


def test_news_from_the_target_session_on_cannot_move_its_forecast():
    prices, rows, day = setup()
    flip = {"bullish": "bearish", "bearish": "bullish"}
    later = [r | {"label": flip[r["label"]]} if r["window_session"] >= str(day) else r for r in rows]
    before, after = run(prices, rows), run(prices, later)
    assert not before["m3"].equals(after["m3"])
    unchanged_up_to(before, after, day)


def test_an_item_after_the_close_waits_for_the_next_session():
    day = dt.date(2025, 3, 3)
    close = mc.close_utc("0700.HK", day)
    assert align.window_session("0700.HK", close) == day
    assert align.window_session("0700.HK", close + dt.timedelta(seconds=1)) == mc.next_session("0700.HK", day)


def test_a_date_only_item_is_not_usable_on_its_own_date():
    item = {"published_precision": "date", "published_raw": "2025-03-03", "url": "https://x.test/a"}
    assert align.window_session("0700.HK", align.available_utc(item)) > dt.date(2025, 3, 3)
