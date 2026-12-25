import datetime as dt

import numpy as np
import pandas as pd

from src import market_calendar as mc
from src import model


def make_prices(n=90, seed=1):
    frames = []
    for ticker in ("0700.HK", "9988.HK"):
        days = mc.sessions(ticker, dt.date(2025, 1, 2), dt.date(2025, 8, 1))[:n]
        close = 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0, 0.02, n)))
        frames.append(pd.DataFrame({"ticker": ticker, "date": days, "close": close,
                                    "adj_close": close, "missing": False}))
        seed += 1
    return pd.concat(frames, ignore_index=True)


def news(data, label="bullish", days=40):
    origins = sorted(data["origin"].unique())[-days:]
    return [{"ticker": t, "window_session": str(d), "platform": "exa_news", "label": label if i % 3 else "bearish"}
            for t in ("0700.HK", "9988.HK") for i, d in enumerate(origins)]


def test_target_is_the_next_session_and_first_sessions_only_train():
    data = model.walk_forward(model.frame(make_prices()), alpha=1.0, train_only_sessions=30)
    one = data[data["ticker"] == "0700.HK"].reset_index(drop=True)
    assert one.loc[5, "target"] == one.loc[6, "origin"]
    assert np.isclose(one.loc[5, "y"], one.loc[6, "r0"])
    usable = data.dropna(subset=model.FEATURES)
    first = sorted(usable["target"].unique())[30]
    assert usable[usable["target"] < first]["m1"].isna().all()
    assert usable[usable["target"] >= first]["m1"].notna().all()


def test_without_social_m2_is_m1_and_m4_is_m3_and_correction_is_capped():
    data = model.walk_forward(model.frame(make_prices()), 1.0, 30)
    data = model.corrections(model.add_sentiment(data, news(data)), 1.0, cap=0.25).dropna(subset=["m1"])
    assert data["m2"].equals(data["m1"]) and data["m4"].equals(data["m3"])
    moved = (data["m3"] - data["m1"]).abs()
    assert moved.max() > 0
    assert (moved <= 0.25 * data["vol"] + 1e-12).all()


def test_missing_sentiment_keeps_the_row_on_m1():
    data = model.walk_forward(model.frame(make_prices()), 1.0, 30)
    out = model.corrections(model.add_sentiment(data, news(data, days=20)), 1.0, 0.25)
    assert len(out) == len(data)
    without = out[out["news_score"].isna() & out["m1"].notna()]
    assert len(without) and without["m3"].equals(without["m1"])


def test_metrics_and_day_interval():
    rows = pd.DataFrame({"y": [0.01, -0.02, 0.01, 0.0], "m1": [0.01, -0.02, -0.01, 0.0], "target": [1, 1, 2, 2]})
    m = model.metrics(rows, "m1")
    assert (m["rows"], m["days"], m["hits"], m["always_up_hits"]) == (4, 2, 3, 2)
    assert m["always_down_hits"] == 1
    assert np.isclose(m["mae_bp"], 50.0) and np.isclose(model.metrics(rows, "m0")["mae_bp"], 100.0)
    low, high = model.day_interval(rows, "m1")
    assert low <= -50.0 <= high


def test_range_uses_only_past_misses_and_covers_about_its_level():
    data = model.intervals(model.walk_forward(model.frame(make_prices(n=130)), 1.0, 30), minimum=15)
    ranged = data.dropna(subset=["lo", "hi", "y"])
    assert len(ranged) and (ranged["lo"] < ranged["m1"]).all()
    assert 0.6 <= ((ranged["y"] >= ranged["lo"]) & (ranged["y"] <= ranged["hi"])).mean() <= 0.95
    first = ranged["target"].min()
    assert data[data["target"] <= first].dropna(subset=["lo"])["target"].min() == first   # none before enough past misses
