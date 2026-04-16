"""
data_fetcher.py — Yahoo Finance Options Chain Data Layer

Fetches live options chains for any ticker using yfinance.
Pulls every expiration, every strike, open interest, implied volatility,
bid/ask spreads, and calculates days to expiration.
"""

import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timezone


def get_spot_price(ticker: str) -> float:
    """Get the current spot price for a ticker."""
    stock = yf.Ticker(ticker)
    hist = stock.history(period="1d")
    if hist.empty:
        raise ValueError(f"Could not fetch price data for {ticker}")
    return float(hist["Close"].iloc[-1])


def get_risk_free_rate() -> float:
    """
    Fetch the current risk-free rate using 13-week Treasury bill yield.
    Falls back to a reasonable default if unavailable.
    """
    try:
        irx = yf.Ticker("^IRX")
        hist = irx.history(period="5d")
        if not hist.empty:
            return float(hist["Close"].iloc[-1]) / 100.0
    except Exception:
        pass
    return 0.05  # fallback 5%


def fetch_options_chain(ticker: str, expiration: str = None) -> pd.DataFrame:
    """
    Fetch the full options chain for a given ticker and expiration date.

    Parameters
    ----------
    ticker : str
        The stock/ETF ticker symbol (e.g., 'SPY', 'QQQ', 'TSLA').
    expiration : str, optional
        A specific expiration date string (e.g., '2025-04-18').
        If None, fetches ALL available expirations.

    Returns
    -------
    pd.DataFrame
        Columns: strike, expiration, dte, call_oi, put_oi, call_iv, put_iv,
                 call_bid, call_ask, put_bid, put_ask, call_volume, put_volume
    """
    stock = yf.Ticker(ticker)
    expirations = stock.options

    if not expirations:
        raise ValueError(f"No options data available for {ticker}")

    if expiration:
        if expiration not in expirations:
            raise ValueError(
                f"Expiration {expiration} not available. "
                f"Available: {expirations[:5]}..."
            )
        exp_list = [expiration]
    else:
        exp_list = list(expirations)

    now = datetime.now(timezone.utc)
    rows = []

    for exp_date in exp_list:
        try:
            chain = stock.option_chain(exp_date)
        except Exception:
            continue

        calls = chain.calls
        puts = chain.puts

        # Parse expiration date and calculate DTE
        exp_dt = datetime.strptime(exp_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        dte = max((exp_dt - now).days, 1)  # minimum 1 day

        # Merge calls and puts on strike
        merged = pd.merge(
            calls[["strike", "openInterest", "impliedVolatility", "bid", "ask", "volume"]],
            puts[["strike", "openInterest", "impliedVolatility", "bid", "ask", "volume"]],
            on="strike",
            how="outer",
            suffixes=("_call", "_put"),
        )

        merged["expiration"] = exp_date
        merged["dte"] = dte

        merged.rename(
            columns={
                "openInterest_call": "call_oi",
                "openInterest_put": "put_oi",
                "impliedVolatility_call": "call_iv",
                "impliedVolatility_put": "put_iv",
                "bid_call": "call_bid",
                "ask_call": "call_ask",
                "bid_put": "put_bid",
                "ask_put": "put_ask",
                "volume_call": "call_volume",
                "volume_put": "put_volume",
            },
            inplace=True,
        )

        rows.append(merged)

    if not rows:
        raise ValueError(f"Could not fetch any options data for {ticker}")

    df = pd.concat(rows, ignore_index=True)

    # Fill NaN values
    for col in ["call_oi", "put_oi", "call_volume", "put_volume"]:
        df[col] = df[col].fillna(0).astype(int)
    for col in ["call_iv", "put_iv", "call_bid", "call_ask", "put_bid", "put_ask"]:
        df[col] = df[col].fillna(0.0)

    return df[
        [
            "strike", "expiration", "dte",
            "call_oi", "put_oi",
            "call_iv", "put_iv",
            "call_bid", "call_ask",
            "put_bid", "put_ask",
            "call_volume", "put_volume",
        ]
    ].sort_values(["expiration", "strike"]).reset_index(drop=True)


def get_available_expirations(ticker: str) -> list:
    """Return list of available expiration dates for a ticker."""
    stock = yf.Ticker(ticker)
    return list(stock.options)
