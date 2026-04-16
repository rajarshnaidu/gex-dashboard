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


def find_gvwap(agg_gex: pd.DataFrame) -> float:
    """
    GVWAP — Gamma Volume-Weighted Average Price.

    The centre of gravity of the gamma positioning structure.
    Calculated as the GEX-weighted average of all strikes.

    GVWAP = Σ(strike × |net_gex|) / Σ(|net_gex|)

    This is the structural mean-reversion reference level — where most
    dealer hedging obligation is concentrated. Price tends to gravitate
    toward GVWAP in low-volatility, high-GEX environments.
    """
    df = agg_gex.copy()
    df["abs_gex"] = df["total_net_gex"].abs()
    total_weight = df["abs_gex"].sum()
    if total_weight == 0:
        return float(df["strike"].median())
    return float((df["strike"] * df["abs_gex"]).sum() / total_weight)


def compute_sss(options_df: pd.DataFrame, agg_gex: pd.DataFrame,
                spot_price: float, total_gex: float, regime: dict) -> dict:
    """
    SSS — Simplified Structural Stress Score (0–100).

    A 6-feature composite score that rises as conditions historically
    associated with regime transitions become active. Higher = more stress.

    Features (max contribution):
      1. Flip Proximity     (0–30) — closer to gamma flip = higher stress
      2. Wall Thinness      (0–20) — weak call/put walls = fragile structure
      3. Vanna/Charm Ratio  (0–15) — large imbalance = vol-vs-time tension
      4. OI Skew Stress     (0–15) — extreme put/call OI ratio
      5. Regime Tier        (0–10) — deeper negative gamma = more stress
      6. IV Term Stress     (0–10) — near-term IV spike = event risk

    Returns dict with score (0-100), tier label, color, and per-feature breakdown.
    """
    scores = {}

    # ── Feature 1: Flip Proximity (0–30) ───────────────────────────
    try:
        flip = find_gamma_flip(agg_gex, spot_price)
        proximity_pct = abs(spot_price - flip) / spot_price
        # Max stress when within 0.5% of flip, zero when >5% away
        f1 = max(0.0, 30.0 * (1.0 - proximity_pct / 0.05))
        scores["flip_proximity"] = round(min(f1, 30.0), 1)
    except Exception:
        scores["flip_proximity"] = 0.0

    # ── Feature 2: Wall Thinness (0–20) ────────────────────────────
    try:
        cw = find_call_wall(agg_gex)
        pw = find_put_wall(agg_gex)
        abs_total = agg_gex["total_net_gex"].abs().sum()
        wall_strength = (abs(cw["gex"]) + abs(pw["gex"])) / max(abs_total, 0.001)
        # Thin walls (wall_strength < 0.1) = max stress; strong walls = zero
        f2 = max(0.0, 20.0 * (1.0 - wall_strength / 0.1))
        scores["wall_thinness"] = round(min(f2, 20.0), 1)
    except Exception:
        scores["wall_thinness"] = 0.0

    # ── Feature 3: Vanna/Charm Imbalance (0–15) ────────────────────
    try:
        total_vanna = agg_gex["total_net_vanna"].abs().sum()
        total_charm = agg_gex["total_net_charm"].abs().sum()
        denom = total_vanna + total_charm
        if denom > 0:
            imbalance = abs(total_vanna - total_charm) / denom
            f3 = 15.0 * imbalance
        else:
            f3 = 0.0
        scores["vanna_charm_imbalance"] = round(min(f3, 15.0), 1)
    except Exception:
        scores["vanna_charm_imbalance"] = 0.0

    # ── Feature 4: OI Skew Stress (0–15) ───────────────────────────
    try:
        total_call_oi = agg_gex["total_call_oi"].sum()
        total_put_oi  = agg_gex["total_put_oi"].sum()
        pc_ratio = total_put_oi / max(total_call_oi, 1)
        # Stress when ratio deviates far from 1.0 (either direction)
        deviation = abs(pc_ratio - 1.0)
        f4 = min(15.0, 15.0 * deviation / 1.5)
        scores["oi_skew"] = round(f4, 1)
    except Exception:
        scores["oi_skew"] = 0.0

    # ── Feature 5: Regime Tier Stress (0–10) ───────────────────────
    tier = regime.get("tier", 3)
    # Tier 1 (deep positive) = 0 stress, Tier 5 (deep negative) = 10
    scores["regime_tier"] = round((tier - 1) * 2.5, 1)

    # ── Feature 6: IV Term Structure Stress (0–10) ─────────────────
    try:
        near = options_df[options_df["dte"] <= 7]
        far  = options_df[(options_df["dte"] > 14) & (options_df["dte"] <= 45)]
        if not near.empty and not far.empty:
            near_iv = near["call_iv"].replace(0, np.nan).mean()
            far_iv  = far["call_iv"].replace(0, np.nan).mean()
            if near_iv > 0 and far_iv > 0:
                ratio = near_iv / far_iv
                # Stress when near-term IV is elevated vs longer-term
                f6 = min(10.0, max(0.0, (ratio - 1.0) * 20.0))
                scores["iv_term_stress"] = round(f6, 1)
            else:
                scores["iv_term_stress"] = 0.0
        else:
            scores["iv_term_stress"] = 0.0
    except Exception:
        scores["iv_term_stress"] = 0.0

    total_score = round(sum(scores.values()), 1)
    total_score = min(100.0, total_score)

    if total_score <= 30:
        tier_label, color, description = "NORMAL",   "#00d4aa", "Structure is stable. No precursor conditions active."
    elif total_score <= 55:
        tier_label, color, description = "WATCH",    "#7bed9f", "Some indicators elevated. Structure may be evolving."
    elif total_score <= 75:
        tier_label, color, description = "CAUTION",  "#ffd32a", "Multiple indicators firing. Regime may be under stress."
    elif total_score <= 90:
        tier_label, color, description = "IMMINENT", "#ff6b81", "Strong precursor activity. Elevated transition probability."
    else:
        tier_label, color, description = "CONFIRMED","#ff4757", "Structural picture has changed materially."

    return {
        "score":       total_score,
        "tier":        tier_label,
        "color":       color,
        "description": description,
        "features":    scores,
    }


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

    gvwap = find_gvwap(agg_gex)
    sss   = compute_sss(options_df, agg_gex, spot_price, total_gex, regime)

    return {
        "spot_price":         spot_price,
        "gamma_flip":         find_gamma_flip(agg_gex, spot_price),
        "gvwap":              gvwap,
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
        "sss":                sss,
    }
