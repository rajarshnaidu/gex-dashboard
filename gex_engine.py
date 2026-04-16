"""
gex_engine.py — GEX Calculation Engine v2.0

Upgrades:
  • Gamma capping at 0.05 — prevents 0DTE ATM outliers distorting the profile
  • Vanna (∂Δ/∂σ) — vol-driven dealer flow engine
  • Charm (∂Δ/∂t) — time-decay conveyor belt
  • 5-tier regime classification (vs old binary positive/negative)
"""

import numpy as np
import pandas as pd
from scipy.stats import norm

GAMMA_CAP = 0.05
CONTRACT_MULTIPLIER = 100


# ──────────────────────────────────────────────────────────────────────────────
# Black-Scholes helpers
# ──────────────────────────────────────────────────────────────────────────────

def _d1_d2(S, K, T, r, sigma):
    if sigma <= 0.005 or T <= 0 or S <= 0 or K <= 0:
        return None, None
    try:
        d1 = (np.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))
        return d1, d1 - sigma * np.sqrt(T)
    except Exception:
        return None, None


def black_scholes_gamma(S, K, T, r, sigma) -> float:
    """Gamma capped at GAMMA_CAP to prevent 0DTE ATM singularity."""
    d1, _ = _d1_d2(S, K, T, r, sigma)
    if d1 is None:
        return 0.0
    try:
        g = norm.pdf(d1) / (S * sigma * np.sqrt(T))
        return float(min(g, GAMMA_CAP))
    except Exception:
        return 0.0


def black_scholes_vanna(S, K, T, r, sigma) -> float:
    """
    Vanna = ∂Δ/∂σ = -N'(d1) * d2 / σ

    When IV drops: put deltas shrink → dealers over-hedged → buy shares (bullish).
    When IV rises: put deltas expand → dealers under-hedged → sell shares (bearish).
    """
    d1, d2 = _d1_d2(S, K, T, r, sigma)
    if d1 is None:
        return 0.0
    try:
        return float(np.clip(-norm.pdf(d1) * d2 / sigma, -5.0, 5.0))
    except Exception:
        return 0.0


def black_scholes_charm(S, K, T, r, sigma, option_type="call") -> float:
    """
    Charm = ∂Δ/∂t

    The delta-decay conveyor belt — creates hedging flows from time alone.
    Intensifies in final 90 min of session and accelerates on expiration days.
    """
    d1, d2 = _d1_d2(S, K, T, r, sigma)
    if d1 is None:
        return 0.0
    try:
        sqrt_T = np.sqrt(T)
        charm = -norm.pdf(d1) * (2 * r * T - d2 * sigma * sqrt_T) / (2 * T * sigma * sqrt_T)
        return float(np.clip(charm, -5.0, 5.0))
    except Exception:
        return 0.0


# ──────────────────────────────────────────────────────────────────────────────
# Main calculation pipeline
# ──────────────────────────────────────────────────────────────────────────────

def calculate_gex(options_df: pd.DataFrame, spot_price: float,
                  risk_free_rate: float = 0.05) -> pd.DataFrame:
    """
    Compute GEX, Vanna, and Charm for every row in the options chain.

    Dealer convention:
      Call GEX  = +gamma × call_OI × 100 × spot²/1e9   (dealers short calls)
      Put GEX   = -gamma × put_OI  × 100 × spot²/1e9   (dealers long puts)
      Net GEX   = Call GEX + Put GEX
    """
    df = options_df.copy()
    df["T"] = np.maximum(df["dte"] / 365.0, 1 / 365.0)

    FBK = 0.30
    gex_scale   = CONTRACT_MULTIPLIER * spot_price ** 2 / 1e9
    flow_scale  = CONTRACT_MULTIPLIER * spot_price / 1e9

    records = []
    for _, row in df.iterrows():
        K    = row["strike"]
        T    = row["T"]
        c_iv = row["call_iv"] if row["call_iv"] > 0.01 else FBK
        p_iv = row["put_iv"]  if row["put_iv"]  > 0.01 else FBK

        cg = black_scholes_gamma(spot_price, K, T, risk_free_rate, c_iv)
        pg = black_scholes_gamma(spot_price, K, T, risk_free_rate, p_iv)
        cv = black_scholes_vanna(spot_price, K, T, risk_free_rate, c_iv)
        pv = black_scholes_vanna(spot_price, K, T, risk_free_rate, p_iv)
        cc = black_scholes_charm(spot_price, K, T, risk_free_rate, c_iv, "call")
        pc = black_scholes_charm(spot_price, K, T, risk_free_rate, p_iv, "put")

        call_gex   =  cg * row["call_oi"] * gex_scale
        put_gex    = -pg * row["put_oi"]  * gex_scale
        call_vanna =  cv * row["call_oi"] * flow_scale
        put_vanna  = -pv * row["put_oi"]  * flow_scale
        call_charm =  cc * row["call_oi"] * flow_scale
        put_charm  = -pc * row["put_oi"]  * flow_scale

        records.append({
            "call_gamma": cg, "put_gamma": pg,
            "call_gex": call_gex, "put_gex": put_gex,
            "net_gex": call_gex + put_gex,
            "call_vanna": call_vanna, "put_vanna": put_vanna,
            "net_vanna": call_vanna + put_vanna,
            "call_charm": call_charm, "put_charm": put_charm,
            "net_charm": call_charm + put_charm,
        })

    greeks_df = pd.DataFrame(records, index=df.index)
    return pd.concat([df, greeks_df], axis=1)


def aggregate_gex_by_strike(gex_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate GEX / Vanna / Charm across all expirations per strike."""
    agg = (
        gex_df.groupby("strike")
        .agg(
            total_call_gex   = ("call_gex",    "sum"),
            total_put_gex    = ("put_gex",     "sum"),
            total_net_gex    = ("net_gex",     "sum"),
            total_call_oi    = ("call_oi",     "sum"),
            total_put_oi     = ("put_oi",      "sum"),
            total_net_vanna  = ("net_vanna",   "sum"),
            total_call_vanna = ("call_vanna",  "sum"),
            total_put_vanna  = ("put_vanna",   "sum"),
            total_net_charm  = ("net_charm",   "sum"),
        )
        .reset_index()
    )
    return agg.sort_values("strike").reset_index(drop=True)


def get_total_gex(gex_df: pd.DataFrame) -> float:
    col = "net_gex" if "net_gex" in gex_df.columns else "total_net_gex"
    return float(gex_df[col].sum())


def get_total_vanna(agg_gex: pd.DataFrame) -> float:
    return float(agg_gex["total_net_vanna"].sum())


def get_total_charm(agg_gex: pd.DataFrame) -> float:
    return float(agg_gex["total_net_charm"].sum())


def get_gamma_regime(total_gex: float) -> dict:
    """
    5-tier regime classification.

    Returns:
      code        machine-readable key
      label       display string
      description one-liner for the UI
      color       hex accent colour
      tier        1 (deep positive) → 5 (deep negative)
    """
    if total_gex >= 1.5:
        return dict(code="DEEP_POSITIVE", tier=1, color="#00d4aa",
                    label="DEEP POSITIVE GAMMA",
                    description="Maximum stabilization — dealers aggressively buy dips & sell rips.")
    elif total_gex >= 0.2:
        return dict(code="POSITIVE", tier=2, color="#26de81",
                    label="POSITIVE GAMMA",
                    description="Stabilizing regime — mean-reverting, compressed daily ranges.")
    elif total_gex >= -0.2:
        return dict(code="NEAR_FLIP", tier=3, color="#ffd32a",
                    label="NEAR GAMMA FLIP",
                    description="Transition zone — either regime can dominate. Stay alert.")
    elif total_gex >= -1.5:
        return dict(code="NEGATIVE", tier=4, color="#ff6b81",
                    label="NEGATIVE GAMMA",
                    description="Destabilizing — dealers chase price, amplifying all moves.")
    else:
        return dict(code="DEEP_NEGATIVE", tier=5, color="#ff4757",
                    label="DEEP NEGATIVE GAMMA",
                    description="Explosive environment — maximum dealer amplification. Expect large swings.")
