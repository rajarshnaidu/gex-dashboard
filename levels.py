"""
levels.py — Key Levels Calculator v2.0

Upgrades:
  • Vanna profile aggregation (vol-driven flow concentration by strike)
  • Charm intensity by strike (time-driven flow, expiration-day emphasis)
  • Dealer assumption reliability score
  • find_gamma_flip now returns multiple crossing candidates
"""

import pandas as pd
import numpy as np
from datetime import datetime, timezone


# ──────────────────────────────────────────────────────────────────────────────
# Core Level Finders
# ──────────────────────────────────────────────────────────────────────────────

def find_gamma_flip(agg_gex: pd.DataFrame, spot_price: float) -> float:
    """
    Gamma Flip — where cumulative Net GEX crosses zero.
    Returns the crossing nearest to current spot price.
    """
    df = agg_gex.sort_values("strike").reset_index(drop=True)
    if df.empty:
        return spot_price

    df["cum_gex"] = df["total_net_gex"].cumsum()
    crossings = []
    for i in range(1, len(df)):
        prev, curr = df.loc[i - 1, "cum_gex"], df.loc[i, "cum_gex"]
        if prev * curr < 0:
            ratio = abs(prev) / (abs(prev) + abs(curr))
            crossings.append(df.loc[i - 1, "strike"] + ratio * (df.loc[i, "strike"] - df.loc[i - 1, "strike"]))

    return float(min(crossings, key=lambda x: abs(x - spot_price))) if crossings else spot_price


def find_call_wall(agg_gex: pd.DataFrame) -> dict:
    """Strike with the largest positive gamma cluster — acts as a price ceiling."""
    df = agg_gex[agg_gex["total_net_gex"] > 0]
    if df.empty:
        return {"strike": 0.0, "gex": 0.0}
    idx = df["total_net_gex"].idxmax()
    return {"strike": float(df.loc[idx, "strike"]), "gex": float(df.loc[idx, "total_net_gex"])}


def find_put_wall(agg_gex: pd.DataFrame) -> dict:
    """Strike with the largest negative gamma cluster — acts as a price floor."""
    df = agg_gex[agg_gex["total_net_gex"] < 0]
    if df.empty:
        return {"strike": 0.0, "gex": 0.0}
    idx = df["total_net_gex"].idxmin()
    return {"strike": float(df.loc[idx, "strike"]), "gex": float(df.loc[idx, "total_net_gex"])}


def find_max_pain(options_df: pd.DataFrame) -> float:
    """
    Max Pain — strike where total retail options value is minimised.
    The gravitational attractor into expiration.
    """
    strikes = np.sort(options_df["strike"].unique())
    if len(strikes) == 0:
        return 0.0

    oi = (
        options_df.groupby("strike")
        .agg(total_call_oi=("call_oi", "sum"), total_put_oi=("put_oi", "sum"))
        .reset_index()
    )

    min_pain, max_pain_strike = float("inf"), strikes[len(strikes) // 2]
    for settlement in strikes:
        pain = sum(
            max(settlement - r["strike"], 0) * r["total_call_oi"] * 100
            + max(r["strike"] - settlement, 0) * r["total_put_oi"] * 100
            for _, r in oi.iterrows()
        )
        if pain < min_pain:
            min_pain, max_pain_strike = pain, settlement

    return float(max_pain_strike)


def find_high_gamma_zones(agg_gex: pd.DataFrame, top_n: int = 5) -> pd.DataFrame:
    """Top N strikes by absolute GEX — where dealer hedging is most intense."""
    df = agg_gex.copy()
    df["abs_gex"] = df["total_net_gex"].abs()
    return (
        df.nlargest(top_n, "abs_gex")[["strike", "total_net_gex", "abs_gex"]]
        .reset_index(drop=True)
    )


# ──────────────────────────────────────────────────────────────────────────────
# Vanna & Charm Profiles
# ──────────────────────────────────────────────────────────────────────────────

def find_vanna_walls(agg_gex: pd.DataFrame) -> dict:
    """
    Vanna walls — strikes with the highest vol-driven dealer flow concentration.

    Positive vanna wall: where IV-drop buying will be most intense (bullish).
    Negative vanna wall: where IV-spike selling will be most intense (bearish).
    """
    df = agg_gex.copy()
    pos = df[df["total_net_vanna"] > 0]
    neg = df[df["total_net_vanna"] < 0]

    pos_wall = {"strike": 0.0, "vanna": 0.0}
    neg_wall = {"strike": 0.0, "vanna": 0.0}

    if not pos.empty:
        idx = pos["total_net_vanna"].idxmax()
        pos_wall = {"strike": float(pos.loc[idx, "strike"]),
                    "vanna": float(pos.loc[idx, "total_net_vanna"])}
    if not neg.empty:
        idx = neg["total_net_vanna"].idxmin()
        neg_wall = {"strike": float(neg.loc[idx, "strike"]),
                    "vanna": float(neg.loc[idx, "total_net_vanna"])}

    return {"positive": pos_wall, "negative": neg_wall,
            "total_vanna": float(df["total_net_vanna"].sum())}


def find_charm_hotspots(agg_gex: pd.DataFrame, top_n: int = 5) -> pd.DataFrame:
    """
    Top N strikes by absolute charm exposure.
    These are the pins where time-driven dealer flows are most concentrated —
    especially important on expiration days and in the final 90 minutes.
    """
    df = agg_gex.copy()
    df["abs_charm"] = df["total_net_charm"].abs()
    return (
        df.nlargest(top_n, "abs_charm")[["strike", "total_net_charm", "abs_charm"]]
        .reset_index(drop=True)
    )


# ──────────────────────────────────────────────────────────────────────────────
# Dealer Assumption Reliability
# ──────────────────────────────────────────────────────────────────────────────

def score_dealer_assumption(options_df: pd.DataFrame, ticker: str) -> dict:
    """
    Score how reliable the standard dealer positioning assumption is.

    Returns:
      score       0–100 (100 = maximum reliability)
      label       text label
      color       UI color
      warnings    list of specific reliability concerns
    """
    warnings = []
    score = 100

    # 1. Put/call skew check — if call IV > put IV on average, retail may be buying calls
    try:
        avg_call_iv = options_df["call_iv"].replace(0, np.nan).mean()
        avg_put_iv  = options_df["put_iv"].replace(0, np.nan).mean()
        if avg_call_iv > 0 and avg_put_iv > 0:
            skew_ratio = avg_call_iv / avg_put_iv
            if skew_ratio > 1.15:
                score -= 25
                warnings.append("⚠️ Call IV > Put IV — retail may be buying calls (dealer short calls ≠ assumption)")
            elif skew_ratio > 1.05:
                score -= 10
                warnings.append("ℹ️ Mild call skew detected — monitor for assumption drift")
    except Exception:
        pass

    # 2. Earnings proximity (simple check via near-term IV spike)
    try:
        near_term  = options_df[options_df["dte"] <= 7]
        longer     = options_df[(options_df["dte"] > 7) & (options_df["dte"] <= 30)]
        if not near_term.empty and not longer.empty:
            near_iv   = near_term["call_iv"].replace(0, np.nan).mean()
            longer_iv = longer["call_iv"].replace(0, np.nan).mean()
            if near_iv > 0 and longer_iv > 0 and near_iv / longer_iv > 1.5:
                score -= 20
                warnings.append("⚠️ Near-term IV spike detected — possible upcoming earnings/event")
    except Exception:
        pass

    # 3. Low total open interest (thin data = less reliable model)
    try:
        total_oi = options_df["call_oi"].sum() + options_df["put_oi"].sum()
        if total_oi < 5_000:
            score -= 30
            warnings.append("⚠️ Low total open interest — GEX signal may be unreliable for this ticker")
        elif total_oi < 20_000:
            score -= 10
            warnings.append("ℹ️ Moderate open interest — model reliability is acceptable but not ideal")
    except Exception:
        pass

    # 4. Speculative/single-name heuristic
    index_tickers = {"SPY", "SPX", "QQQ", "IWM", "DIA", "VXX", "SQQQ", "TQQQ", "UVXY"}
    if ticker.upper() not in index_tickers:
        score -= 10
        warnings.append("ℹ️ Single-name equity — standard dealer assumption is less reliable than for index ETFs")

    score = max(0, min(100, score))

    if score >= 80:
        label, color = "HIGH RELIABILITY", "#00d4aa"
    elif score >= 55:
        label, color = "MODERATE RELIABILITY", "#ffd32a"
    else:
        label, color = "LOW RELIABILITY", "#ff4757"

    return {"score": score, "label": label, "color": color, "warnings": warnings}


# ──────────────────────────────────────────────────────────────────────────────
# Master Compute Function
# ──────────────────────────────────────────────────────────────────────────────

def compute_all_levels(options_df: pd.DataFrame, agg_gex: pd.DataFrame,
                       spot_price: float, ticker: str = "SPY") -> dict:
    """
    Compute all key levels, vanna/charm profiles, and reliability score.

    Returns dict with:
      spot_price, gamma_flip, call_wall, put_wall, max_pain,
      high_gamma_zones, total_gex, regime (dict),
      vanna_walls, charm_hotspots, total_vanna, total_charm,
      dealer_reliability
    """
    from gex_engine import get_total_gex, get_total_vanna, get_total_charm, get_gamma_regime

    total_gex   = get_total_gex(pd.DataFrame({"net_gex": agg_gex["total_net_gex"]}))
    total_vanna = get_total_vanna(agg_gex)
    total_charm = get_total_charm(agg_gex)
    regime      = get_gamma_regime(total_gex)

    return {
        "spot_price":         spot_price,
        "gamma_flip":         find_gamma_flip(agg_gex, spot_price),
        "call_wall":          find_call_wall(agg_gex),
        "put_wall":           find_put_wall(agg_gex),
        "max_pain":           find_max_pain(options_df),
        "high_gamma_zones":   find_high_gamma_zones(agg_gex),
        "total_gex":          total_gex,
        "total_vanna":        total_vanna,
        "total_charm":        total_charm,
        "regime":             regime,
        "vanna_walls":        find_vanna_walls(agg_gex),
        "charm_hotspots":     find_charm_hotspots(agg_gex),
        "dealer_reliability": score_dealer_assumption(options_df, ticker),
    }
