"""Next-session log-return models, fitted per market and tested walk-forward.

M0  last close (return 0)
M1  ridge on price history
M2  M1 + correction from social sentiment
M3  M1 + correction from news sentiment
M4  M1 + correction from both

A row is one stock at the close of `origin`; `y` is the log return to `target`, the next session.
Nothing fitted for a target date sees that date or a later one.
"""
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from src import market_calendar as mc
from src import prices as price_data

FEATURES = ["r0", "r1", "r2", "mean5", "mean20", "vol", "market_r0"]
NEWS = ["news_score", "news_count"]
SOCIAL = ["social_score", "social_count"]
MIN_CORRECTION_ROWS = 10   # fewer sentiment rows than this and the forecast stays M1


def frame(prices, volatility_sessions=20):
    """One row per ticker and origin session."""
    parts = []
    for ticker, df in prices.groupby("ticker", sort=True):
        df = df.sort_values("date").reset_index(drop=True)
        r = price_data.log_returns(df)
        enough = volatility_sessions * 3 // 4   # one gap must not blank the next 20 rows
        parts.append(pd.DataFrame({
            "ticker": ticker, "exchange": mc.exchange_for(ticker), "origin": df["date"],
            "target": list(df["date"].iloc[1:]) + [mc.next_session(ticker, df["date"].iloc[-1])],
            "close": df["close"], "r0": r, "r1": r.shift(1), "r2": r.shift(2),
            "mean5": r.rolling(5, min_periods=4).mean(),
            "mean20": r.rolling(volatility_sessions, min_periods=enough).mean(),
            "vol": r.rolling(volatility_sessions, min_periods=enough).std(),
            "y": r.shift(-1)}))
    out = pd.concat(parts, ignore_index=True)
    out["market_r0"] = out.groupby(["exchange", "origin"])["r0"].transform("mean")
    return out


def _fit_predict(train, rows, columns, target, alpha, intercept=True):
    scaler = StandardScaler().fit(train[columns])   # scaled inside the training window only
    fitted = Ridge(alpha=alpha, fit_intercept=intercept).fit(scaler.transform(train[columns]), train[target])
    return fitted.predict(scaler.transform(rows[columns]))


def walk_forward(data, alpha, train_only_sessions):
    """Add `m1`, refitted for each target date on earlier dates only; all of a day's stocks move together."""
    data = data.assign(m1=np.nan)
    usable = data.dropna(subset=FEATURES)
    for _, market in usable.groupby("exchange"):
        known = market.dropna(subset=["y"])
        for day in sorted(market["target"].unique())[train_only_sessions:]:
            train = known[known["target"] < day]
            rows = market[market["target"] == day]
            data.loc[rows.index, "m1"] = _fit_predict(train, rows, FEATURES, "y", alpha)
    return data


def add_sentiment(data, rows):
    """Join daily news and social scores on (ticker, origin). Items in window S feed the forecast after S."""
    from src.levels import NEWS_PLATFORMS
    from src.sentiment import VALUE, daily_scores

    data = data.copy()
    keys = list(zip(data["ticker"], data["origin"].astype(str)))
    for prefix, is_news in (("news", True), ("social", False)):
        chosen = [r for r in rows if (r["platform"] in NEWS_PLATFORMS) == is_news]
        scores = daily_scores(chosen)
        counts = pd.Series([(r["ticker"], r["window_session"]) for r in chosen
                            if r["label"] in VALUE and r["window_session"]], dtype=object).value_counts()
        data[f"{prefix}_score"] = [scores.get(k, np.nan) for k in keys]
        data[f"{prefix}_count"] = [np.log1p(counts[k]) if k in scores else np.nan for k in keys]
    return data


def corrections(data, alpha, cap):
    """Add `m2`, `m3`, `m4`: M1 plus a second ridge on M1's walk-forward errors.

    A row without the inputs falls back (M4 to M3, then M1), so every model keeps the same rows.
    The correction is capped at `cap` times the stock's recent daily volatility.
    """
    data = data.assign(error=data["y"] - data["m1"])
    data = data.assign(m2=data["m1"], m3=data["m1"], m4=data["m1"])
    seen = data.dropna(subset=["error"])
    for name, columns, fallback in (("m2", SOCIAL, "m1"), ("m3", NEWS, "m1"), ("m4", NEWS + SOCIAL, "m3")):
        data[name] = data[fallback]
        inputs = data.dropna(subset=columns + ["m1"])
        for (exchange, day), rows in inputs.groupby(["exchange", "target"]):
            train = seen[(seen["exchange"] == exchange) & (seen["target"] < day)].dropna(subset=columns)
            if len(train) < MIN_CORRECTION_ROWS:
                continue
            limit = cap * rows["vol"]
            adjustment = _fit_predict(train, rows, columns, "error", alpha,
                                      intercept=False)   # or M3 could "win" by copying M1's recent mean error
            data.loc[rows.index, name] = rows["m1"] + np.clip(adjustment, -limit, limit)
    return data


RANGE_LEVEL = 0.8
MIN_RANGE_ERRORS = 30   # fewer past misses than this and there is no range


def intervals(data, level=RANGE_LEVEL, minimum=MIN_RANGE_ERRORS):
    """Add `lo`, `hi`: M1's log-return range. Width is the `level` quantile of past misses in units of
    each stock's volatility, from targets before the forecast's own target only."""
    data = data.assign(lo=np.nan, hi=np.nan)
    miss = ((data["y"] - data["m1"]) / data["vol"]).abs()
    for exchange, market in data.dropna(subset=["m1", "vol"]).groupby("exchange"):
        mine = data["exchange"] == exchange
        for day in sorted(market["target"].unique()):
            past = miss[mine & (data["target"] < day)].dropna()
            if len(past) < minimum:
                continue
            rows = market[market["target"] == day]
            width = np.quantile(past, level) * rows["vol"]
            data.loc[rows.index, "lo"], data.loc[rows.index, "hi"] = rows["m1"] - width, rows["m1"] + width
    return data


def metrics(rows, model):
    """Errors in basis points of return and direction hits; `model` "m0" is the last close."""
    predicted = 0.0 if model == "m0" else rows[model]
    return {"model": model, "rows": len(rows), "days": rows["target"].nunique(),
            "mae_bp": float((rows["y"] - predicted).abs().mean() * 1e4),
            "hits": None if model == "m0" else int((np.sign(predicted) == np.sign(rows["y"])).sum()),
            "always_up_hits": int((rows["y"] > 0).sum()),
            "always_down_hits": int((rows["y"] < 0).sum())}


def compare(table, recent_from):
    """Per exchange: the long test (M0, M1) and the recent sentiment test (M0-M4) on rows with a known result."""
    out = {}
    for exchange, rows in table.dropna(subset=["m1", "y"]).groupby("exchange"):
        recent = rows[rows["target"] >= recent_from]
        ranged = rows.dropna(subset=["lo", "hi"]) if "lo" in rows else rows.iloc[:0]
        out[exchange] = {
            "range": {"level": RANGE_LEVEL, "rows": len(ranged),
                      "covered": int(((ranged["y"] >= ranged["lo"]) & (ranged["y"] <= ranged["hi"])).sum())},
            "from": str(rows["target"].min()), "to": str(rows["target"].max()),
            "long": [metrics(rows, m) for m in ("m0", "m1")], "interval": list(day_interval(rows, "m1")),
            "recent": [metrics(recent, m) for m in ("m0", "m1", "m2", "m3", "m4")] if len(recent) else [],
            "recent_with_news": int(recent["news_score"].notna().sum()),
            "recent_with_social": int(recent["social_score"].notna().sum())}
    return out


def day_interval(rows, model, baseline="m0", draws=2000, seed=7):
    """95% interval for MAE(model) - MAE(baseline) in bp, resampling whole days."""
    base = 0.0 if baseline == "m0" else rows[baseline]
    gap = ((rows["y"] - rows[model]).abs() - (rows["y"] - base).abs()) * 1e4
    days = gap.groupby(rows["target"]).agg(["sum", "count"]).to_numpy()
    pick = np.random.default_rng(seed).integers(0, len(days), (draws, len(days)))
    means = days[pick, 0].sum(axis=1) / days[pick, 1].sum(axis=1)
    return tuple(float(x) for x in np.percentile(means, [2.5, 97.5]))
