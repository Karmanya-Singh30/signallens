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


def fill_from_quote(df, ticker, meta):
    """Yahoo's daily bar can lack the newest close; its quote has it, stamped after the close."""
    last = df.index[-1]
    price, stamp = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
    if not df.at[last, "missing"] or price is None or stamp is None:
        return df
    stamp = pd.Timestamp(stamp, unit="s", tz="UTC") if isinstance(stamp, (int, float)) else pd.Timestamp(stamp)
    day = df.at[last, "date"]
    # same UTC date: rejects a quote from a later session
    if stamp.tz_convert("UTC").date() == day and stamp >= mc.close_utc(ticker, day):
        df.loc[last, ["close", "adj_close"]] = price   # nothing later to adjust the newest close by
        df.loc[last, "missing"] = False
        df.loc[last, "source"] = "yahoo_quote"
    return df


def confirm_last(df, ticker, meta):
    """Fill a missing newest close, or confirm a zero-volume one (HK half-day), from the quote."""
    trial = df.copy()
    last = trial.index[-1]
    trial.loc[last, ["close", "adj_close"]] = np.nan
    trial.loc[last, "missing"] = True
    trial = fill_from_quote(trial, ticker, meta)
    # shortcut: with no usable quote the flat bar stays as source yahoo_daily; check it before freezing
    return df if trial.at[last, "missing"] else trial


def fetch(tickers, years, now):
    frames = []
    for ticker in tickers:
        raw = yf.download(ticker, period=f"{years}y", auto_adjust=False,
                          progress=False, multi_level_index=False)
        df = clean(raw, ticker, now)
        df["source"] = "yahoo_daily"
        if df["missing"].iloc[-1] or df["volume"].iloc[-1] == 0:
            df = confirm_last(df, ticker, yf.Ticker(ticker).get_history_metadata())
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def log_returns(df):
    """Session-to-session log return of adj_close for one ticker; NaN across any gap."""
    return np.log(df["adj_close"] / df["adj_close"].shift(1))
