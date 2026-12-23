"""Daily prices from Yahoo Finance, checked against the exchange calendar."""
import numpy as np
import pandas as pd
import yfinance as yf

from src import market_calendar as mc

NAMES = {"Open": "open", "High": "high", "Low": "low", "Close": "close",
         "Adj Close": "adj_close", "Volume": "volume"}
# close is Yahoo's split-adjusted close (display, scoring); adj_close also includes dividends (training).


def clean(raw, ticker, now):
    """One row per finished session. Gaps are flagged in `missing`, never filled."""
    df = raw.rename(columns=NAMES)[list(NAMES.values())]
    df.index = [d.date() for d in pd.to_datetime(df.index)]
    if df.empty:
        raise ValueError(f"no price rows for {ticker}")
    days = [d for d in mc.sessions(ticker, df.index.min(), now.date())
            if mc.close_utc(ticker, d) <= now]
    df = df.reindex(days)
    df["missing"] = df["close"].isna() | df["adj_close"].isna()
    df.loc[df["missing"], ["close", "adj_close"]] = np.nan
    df.insert(0, "date", days)
    df.insert(0, "ticker", ticker)
    return df.reset_index(drop=True)


def fetch(tickers, years, now):
    frames = []
    for ticker in tickers:
        raw = yf.download(ticker, period=f"{years}y", auto_adjust=False,
                          progress=False, multi_level_index=False)
        frames.append(clean(raw, ticker, now))
    return pd.concat(frames, ignore_index=True)


def log_returns(df):
    """Session-to-session log return of adj_close for one ticker; NaN across any gap."""
    return np.log(df["adj_close"] / df["adj_close"].shift(1))
