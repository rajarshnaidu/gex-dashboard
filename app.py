"""
app.py — GEX Insights Dashboard v2.0

UI overhaul: dark institutional theme, vanna/charm panels,
dealer reliability score, 5-tier regime badge.
"""

import streamlit as st
import pandas as pd
from datetime import datetime
import traceback

from data_fetcher import get_spot_price, get_risk_free_rate, fetch_options_chain, get_available_expirations
from gex_engine import calculate_gex, aggregate_gex_by_strike, get_gamma_regime
from levels import compute_all_levels
from visualizer import (
    create_gex_chart,
    create_vanna_chart,
    create_layered_gex_chart,
    create_high_gamma_zones_table,
    create_charm_table,
    create_dealer_positioning_summary,
    create_reliability_gauge,
    create_sss_gauge,
)


# ─────────────────────────────────────────────────────────────────
# Page config & CSS
# ─────────────────────────────────────────────────────────────────

def setup_page():
    st.set_page_config(
        page_title="GEX Insights",
        page_icon="📡",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Mono:ital,wght@0,300;0,400;0,500;1,300&family=Space+Grotesk:wght@400;500;600;700&display=swap');

    /* ── Global ── */
    html, body, [class*="css"] {
        font-family: 'Space Grotesk', sans-serif;
        background-color: #0a0e1a !important;
        color: #e8eaf6 !important;
    }
    .stApp { background-color: #0a0e1a; }
    .block-container { padding: 1.5rem 2rem 3rem; max-width: 1400px; }

    /* ── Sidebar ── */
    [data-testid="stSidebar"] {
        background-color: #0c1020 !important;
        border-right: 1px solid #1e2640;
    }
    [data-testid="stSidebar"] * { color: #c5cae9 !important; }
    [data-testid="stSidebar"] .stTextInput > div > div > input {
        background-color: #141929 !important;
        border: 1px solid #2a3050 !important;
        color: #e8eaf6 !important;
        font-family: 'DM Mono', monospace;
        font-size: 0.95rem;
        border-radius: 6px;
    }
    [data-testid="stSidebar"] .stSelectbox > div > div {
        background-color: #141929 !important;
        border: 1px solid #2a3050 !important;
        border-radius: 6px;
    }

    /* ── Metric cards ── */
    [data-testid="stMetric"] {
        background: linear-gradient(135deg, #0f1422 0%, #141929 100%);
        border: 1px solid #1e2640;
        border-radius: 10px;
        padding: 1rem 1.25rem;
        position: relative;
        overflow: hidden;
    }
    [data-testid="stMetric"]::before {
        content: '';
        position: absolute;
        top: 0; left: 0;
        width: 3px; height: 100%;
        background: #00d4aa;
    }
    [data-testid="stMetricLabel"] { color: #8892b0 !important; font-size: 0.72rem !important; letter-spacing: 0.08em; text-transform: uppercase; }
    [data-testid="stMetricValue"] { color: #e8eaf6 !important; font-family: 'DM Mono', monospace; font-size: 1.55rem !important; font-weight: 500; }
    [data-testid="stMetricDelta"] { font-family: 'DM Mono', monospace; font-size: 0.8rem !important; }

    /* ── Section headers ── */
    h1 { font-family: 'Space Grotesk', sans-serif; font-weight: 700; font-size: 1.9rem !important; color: #e8eaf6 !important; letter-spacing: -0.02em; }
    h2 { font-size: 1.1rem !important; color: #8892b0 !important; font-weight: 500; letter-spacing: 0.04em; text-transform: uppercase; margin-top: 2rem !important; }
    h3 { font-size: 0.9rem !important; color: #8892b0 !important; font-weight: 500; letter-spacing: 0.06em; text-transform: uppercase; }

    /* ── Regime banner ── */
    .regime-banner {
        border-radius: 10px;
        padding: 1.1rem 1.4rem;
        margin: 0.5rem 0 1.25rem;
        border-left: 4px solid;
        font-family: 'Space Grotesk', sans-serif;
        line-height: 1.7;
    }
    .regime-deep-pos  { background: rgba(0,212,170,0.07); border-color: #00d4aa; }
    .regime-pos       { background: rgba(38,222,129,0.07); border-color: #26de81; }
    .regime-flip      { background: rgba(255,211,42,0.07);  border-color: #ffd32a; }
    .regime-neg       { background: rgba(255,107,129,0.07); border-color: #ff6b81; }
    .regime-deep-neg  { background: rgba(255,71,87,0.09);   border-color: #ff4757; }

    /* ── Warning box ── */
    .warn-box {
        background: rgba(255,211,42,0.06);
        border: 1px solid rgba(255,211,42,0.3);
        border-radius: 8px;
        padding: 0.8rem 1.1rem;
        margin: 0.4rem 0;
        font-size: 0.88rem;
        color: #e8eaf6;
        font-family: 'Space Grotesk', sans-serif;
    }
    .info-chip {
        display: inline-block;
        background: rgba(255,211,42,0.12);
        color: #ffd32a;
        border-radius: 4px;
        padding: 1px 8px;
        font-size: 0.75rem;
        letter-spacing: 0.05em;
        font-weight: 600;
        margin-right: 6px;
    }

    /* ── Divider ── */
    hr { border-color: #1e2640 !important; margin: 1.5rem 0 !important; }

    /* ── Plotly chart container ── */
    [data-testid="stPlotlyChart"] {
        border-radius: 10px;
        overflow: hidden;
        border: 1px solid #1e2640;
    }

    /* ── Expander ── */
    [data-testid="stExpander"] {
        background: #0f1422 !important;
        border: 1px solid #1e2640 !important;
        border-radius: 8px !important;
    }

    /* ── Button ── */
    .stButton > button {
        background: linear-gradient(135deg, #00d4aa22, #00d4aa11) !important;
        border: 1px solid #00d4aa55 !important;
        color: #00d4aa !important;
        border-radius: 6px !important;
        font-family: 'Space Grotesk', sans-serif !important;
        font-weight: 600 !important;
        letter-spacing: 0.03em !important;
        transition: all 0.2s;
    }
    .stButton > button:hover {
        background: linear-gradient(135deg, #00d4aa33, #00d4aa22) !important;
        border-color: #00d4aa !important;
    }

    /* ── Spinner ── */
    .stSpinner > div { border-top-color: #00d4aa !important; }

    /* ── Caption / footer ── */
    .stCaption { color: #3a4060 !important; font-size: 0.75rem !important; }

    /* ── Dataframe ── */
    [data-testid="stDataFrame"] { border: 1px solid #1e2640 !important; border-radius: 8px; }
    </style>
    """, unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────
# Session state
# ─────────────────────────────────────────────────────────────────

def init_session_state():
    defaults = dict(ticker="SPY", expiration_choice=None, last_refresh=None)
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


# ─────────────────────────────────────────────────────────────────
# Data loading
# ─────────────────────────────────────────────────────────────────

@st.cache_data(ttl=300)
def load_data(ticker: str, expiration: str = None):
    try:
        spot          = get_spot_price(ticker)
        rfr           = get_risk_free_rate()
        options_df    = fetch_options_chain(ticker, expiration)
        gex_df        = calculate_gex(options_df, spot, rfr)
        agg_gex       = aggregate_gex_by_strike(gex_df)
        levels        = compute_all_levels(options_df, agg_gex, spot, ticker)
        return options_df, gex_df, agg_gex, spot, levels
    except Exception as e:
        st.error(f"Error loading {ticker}: {e}")
        return None, None, None, None, None


# ─────────────────────────────────────────────────────────────────
# Sidebar
# ─────────────────────────────────────────────────────────────────

def sidebar_controls():
    st.sidebar.markdown("## 📡 GEX Insights")
    st.sidebar.markdown("---")

    # Ticker
    st.sidebar.markdown("**Ticker**")
    ticker_input = st.sidebar.text_input(
        "Ticker symbol", value=st.session_state.ticker,
        placeholder="SPY, QQQ, TSLA…",
        label_visibility="collapsed",
    ).upper().strip()

    if ticker_input and ticker_input != st.session_state.ticker:
        st.session_state.ticker = ticker_input
        st.rerun()

    ticker = st.session_state.ticker

    # Expiration
    st.sidebar.markdown("**Expiration**")
    expiration_choice = None
    try:
        avail = get_available_expirations(ticker)
        opts  = ["Nearest Expiration", "All Expirations"] + list(avail)
        sel   = st.sidebar.selectbox("Expiration date", opts, index=0, label_visibility="collapsed")
        if sel == "Nearest Expiration":
            expiration_choice = avail[0] if avail else None
        elif sel == "All Expirations":
            expiration_choice = None
        else:
            expiration_choice = sel

        # Explain the difference
        if sel == "All Expirations":
            st.sidebar.caption("Full structural picture — weighted toward near-term expirations.")
        elif sel == "Nearest Expiration":
            st.sidebar.caption("Best for pin risk & charm analysis on expiry day.")
        else:
            st.sidebar.caption(f"Isolated view for {sel} — shows pin risk & expiry-day charm.")

    except Exception as e:
        st.sidebar.warning(f"Could not load expirations: {e}")

    # Refresh
    st.sidebar.markdown("---")
    if st.sidebar.button("⟳  Refresh Data", use_container_width=True):
        st.cache_data.clear()
        st.session_state.last_refresh = datetime.now()
        st.rerun()

    if st.session_state.last_refresh:
        st.sidebar.caption(f"Updated {st.session_state.last_refresh.strftime('%H:%M:%S')}")

    # Legend
    st.sidebar.markdown("---")
    st.sidebar.markdown("""
    <div style='font-size:0.75rem; color:#3a4060; line-height:1.8'>
    <span style='color:#00d4aa'>■</span> Positive GEX — stabilising<br>
    <span style='color:#ff4757'>■</span> Negative GEX — destabilising<br>
    <span style='color:#60a5fa'>—</span> Current price<br>
    <span style='color:#c084fc'>– –</span> Gamma Flip<br>
    <span style='color:#fb923c'>– · –</span> Max Pain<br>
    <span style='color:#34d399'>■</span> Positive Vanna flow<br>
    <span style='color:#f87171'>■</span> Negative Vanna flow
    </div>
    """, unsafe_allow_html=True)

    return ticker, expiration_choice


# ─────────────────────────────────────────────────────────────────
# Metric helpers
# ─────────────────────────────────────────────────────────────────

def _pct_delta(value: float, spot: float) -> str:
    if value <= 0:
        return "N/A"
    return f"{((value - spot) / spot * 100):+.1f}%"


# ─────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────

def main():
    setup_page()
    init_session_state()

    ticker, expiration_choice = sidebar_controls()

    # ── Header ──────────────────────────────────────────────────
    col_title, col_ts = st.columns([3, 1])
    with col_title:
        st.markdown(f"# 📡 GEX Insights")
        st.markdown(
            f"<p style='color:#8892b0;margin-top:-0.5rem;font-size:0.9rem'>"
            f"Gamma Exposure · Dealer Positioning · Structural Levels"
            f"</p>",
            unsafe_allow_html=True,
        )
    with col_ts:
        st.markdown(
            f"<div style='text-align:right;padding-top:1.4rem;"
            f"font-family:DM Mono,monospace;font-size:0.75rem;color:#3a4060'>"
            f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</div>",
            unsafe_allow_html=True,
        )

    st.markdown("---")

    # ── Load data ────────────────────────────────────────────────
    with st.spinner(f"Loading {ticker} options chain…"):
        options_df, gex_df, agg_gex, spot, levels = load_data(ticker, expiration_choice)

    if any(x is None for x in [options_df, gex_df, agg_gex, spot, levels]):
        st.error("Failed to load data. Please try a different ticker or refresh.")
        return

    regime      = levels["regime"]
    reliability = levels["dealer_reliability"]

    # ── Regime banner ────────────────────────────────────────────
    regime_css = {
        "DEEP_POSITIVE": "regime-deep-pos",
        "POSITIVE":      "regime-pos",
        "NEAR_FLIP":     "regime-flip",
        "NEGATIVE":      "regime-neg",
        "DEEP_NEGATIVE": "regime-deep-neg",
    }.get(regime["code"], "regime-pos")

    summary_html = create_dealer_positioning_summary(levels)
    st.markdown(
        f'<div class="regime-banner {regime_css}">{summary_html}</div>',
        unsafe_allow_html=True,
    )

    # ── Reliability warning ──────────────────────────────────────
    if reliability["warnings"]:
        with st.expander(
            f"⚠️  Model Reliability: **{reliability['label']}** ({reliability['score']}/100)  —  "
            f"click to see {len(reliability['warnings'])} flag(s)",
            expanded=reliability["score"] < 60,
        ):
            for w in reliability["warnings"]:
                st.markdown(f'<div class="warn-box">{w}</div>', unsafe_allow_html=True)

    # ── Metrics row ──────────────────────────────────────────────
    st.markdown("## Key Metrics")
    c1, c2, c3, c4, c5, c6 = st.columns(6)

    total_gex  = levels["total_gex"]
    gamma_flip = levels["gamma_flip"]
    call_wall  = levels["call_wall"]
    put_wall   = levels["put_wall"]
    max_pain   = levels["max_pain"]
    tot_vanna  = levels.get("total_vanna", 0)

    with c1:
        st.metric("Spot Price", f"${spot:.2f}")
    with c2:
        gex_sign = "+" if total_gex >= 0 else ""
        st.metric("Total GEX", f"{gex_sign}{total_gex:.2f}B",
                  delta="Stabilizing" if total_gex >= 0 else "Destabilizing",
                  delta_color="normal" if total_gex >= 0 else "inverse")
    with c3:
        flip_pct = ((gamma_flip - spot) / spot * 100)
        st.metric("Gamma Flip", f"${gamma_flip:.2f}",
                  delta=f"{flip_pct:+.1f}% from spot")
    with c4:
        if call_wall["strike"] > 0:
            cw_pct = ((call_wall["strike"] - spot) / spot * 100)
            st.metric("Call Wall ↑", f"${call_wall['strike']:.2f}",
                      delta=f"{cw_pct:+.1f}% resistance", delta_color="off")
        else:
            st.metric("Call Wall ↑", "N/A")
    with c5:
        if put_wall["strike"] > 0:
            pw_pct = ((put_wall["strike"] - spot) / spot * 100)
            st.metric("Put Wall ↓", f"${put_wall['strike']:.2f}",
                      delta=f"{pw_pct:+.1f}% support", delta_color="off")
        else:
            st.metric("Put Wall ↓", "N/A")
    with c6:
        vanna_label = "Bullish" if tot_vanna > 0 else "Bearish"
        vanna_delta = "VIX drop → buy" if tot_vanna > 0 else "VIX spike → sell"
        st.metric("Vanna Bias", vanna_label,
                  delta=vanna_delta,
                  delta_color="normal" if tot_vanna > 0 else "inverse")

    st.markdown("---")

    # ── GEX Chart (7-layer) ──────────────────────────────────────
    st.markdown("## GEX by Strike")
    col_layer, col_gvwap_info = st.columns([2, 3])
    with col_layer:
        layer_choice = st.selectbox(
            "Chart Layer",
            ["Net GEX", "Call GEX", "Put GEX", "Net Vanna", "Net Charm", "Call OI", "Put OI"],
            index=0,
        )
    with col_gvwap_info:
        gvwap = levels.get("gvwap", 0)
        if gvwap > 0:
            gvwap_dist = ((gvwap - spot) / spot * 100)
            st.markdown(
                f"<div style='padding-top:1.8rem;font-family:DM Mono,monospace;font-size:0.85rem'>"
                f"<span style='color:#f59e0b'>◆ GVWAP</span> "
                f"<b style='color:#e8eaf6'>${gvwap:.2f}</b> "
                f"<span style='color:#8892b0'>({gvwap_dist:+.1f}% from spot) — "
                f"Centre of gravity of gamma structure</span></div>",
                unsafe_allow_html=True,
            )
    gex_fig = create_layered_gex_chart(agg_gex, levels, ticker, layer_choice, expiration_choice)
    st.plotly_chart(gex_fig, use_container_width=True)

    st.markdown("---")

    # ── Vanna Chart ──────────────────────────────────────────────
    st.markdown("## Vanna Exposure")
    st.markdown(
        "<p style='color:#8892b0;font-size:0.85rem;margin-top:-0.5rem'>"
        "Where vol-driven dealer flows concentrate. "
        "<b style='color:#34d399'>Green</b> = buying pressure when VIX drops. "
        "<b style='color:#f87171'>Red</b> = selling pressure when VIX spikes.</p>",
        unsafe_allow_html=True,
    )
    vanna_fig = create_vanna_chart(agg_gex, levels, ticker)
    st.plotly_chart(vanna_fig, use_container_width=True)

    st.markdown("---")

    # ── SSS + Reliability ────────────────────────────────────────
    st.markdown("## Structural Stress & Reliability")
    col_sss, col_rely = st.columns([1, 1])

    with col_sss:
        sss = levels.get("sss", {})
        if sss:
            sss_fig = create_sss_gauge(sss)
            st.plotly_chart(sss_fig, use_container_width=True)
            st.markdown(
                f"<p style='color:{sss['color']};font-size:0.82rem;"
                f"font-family:DM Mono,monospace;text-align:center'>"
                f"{sss['description']}</p>",
                unsafe_allow_html=True,
            )
            with st.expander("SSS Feature Breakdown"):
                feat = sss.get("features", {})
                feature_labels = {
                    "flip_proximity":        "Flip Proximity",
                    "wall_thinness":         "Wall Thinness",
                    "vanna_charm_imbalance": "Vanna/Charm Imbalance",
                    "oi_skew":               "OI Skew Stress",
                    "regime_tier":           "Regime Tier",
                    "iv_term_stress":        "IV Term Stress",
                }
                for k, label in feature_labels.items():
                    v = feat.get(k, 0)
                    st.markdown(
                        f"<div style='display:flex;justify-content:space-between;"
                        f"font-family:DM Mono,monospace;font-size:0.8rem;padding:2px 0'>"
                        f"<span style='color:#8892b0'>{label}</span>"
                        f"<span style='color:#e8eaf6'>{v:.1f}</span></div>",
                        unsafe_allow_html=True,
                    )

    with col_rely:
        st.markdown("#### Model Reliability")
        gauge_fig = create_reliability_gauge(reliability)
        st.plotly_chart(gauge_fig, use_container_width=True)
        st.markdown(
            f"<p style='color:{reliability['color']};font-size:0.78rem;"
            f"text-align:center;font-family:DM Mono,monospace;font-weight:600'>"
            f"{reliability['label']}</p>",
            unsafe_allow_html=True,
        )

    st.markdown("---")

    # ── Gamma Zones / Charm ───────────────────────────────────────
    st.markdown("## Gamma Zones & Charm")
    col_gz, col_charm = st.columns([1, 1])

    with col_gz:
        st.markdown("#### Top Gamma Zones")
        gz_fig = create_high_gamma_zones_table(levels["high_gamma_zones"])
        st.plotly_chart(gz_fig, use_container_width=True)

    with col_charm:
        st.markdown("#### Charm Hotspots")
        st.markdown(
            "<p style='color:#8892b0;font-size:0.78rem;margin-top:-0.4rem'>"
            "Time-driven delta decay — pins on expiration days.</p>",
            unsafe_allow_html=True,
        )
        charm_fig = create_charm_table(levels["charm_hotspots"])
        st.plotly_chart(charm_fig, use_container_width=True)

    st.markdown("---")

    # ── Max Pain ─────────────────────────────────────────────────
    st.markdown("## Max Pain")
    col_mp, col_mp_info = st.columns([1, 3])
    with col_mp:
        if max_pain > 0:
            dist = ((max_pain - spot) / spot) * 100
            st.metric("Max Pain Strike", f"${max_pain:.2f}", delta=f"{dist:+.1f}% from spot")
        else:
            st.metric("Max Pain Strike", "N/A")

    with col_mp_info:
        if max_pain > 0:
            dist_abs = abs((max_pain - spot) / spot * 100)
            if dist_abs < 1.5:
                msg = "🚨 Max Pain is within 1.5% of spot — strong expiration-day pinning expected."
                color = "#ff4757"
            elif dist_abs < 4:
                msg = "⚠️ Max Pain is nearby — moderate pinning pull into expiration."
                color = "#ffd32a"
            else:
                msg = "✅ Max Pain is distant — minimal near-term gravitational effect."
                color = "#00d4aa"
            st.markdown(
                f"<div class='warn-box' style='border-color:{color}33;margin-top:1.2rem'>"
                f"<span style='color:{color}'>{msg}</span></div>",
                unsafe_allow_html=True,
            )

    st.markdown("---")

    # ── Technical details ────────────────────────────────────────
    with st.expander("📋  Technical Details"):
        st.markdown("#### Summary Statistics")
        data = {
            "Metric": ["Total Strikes", "Total Call OI", "Total Put OI",
                        "Put/Call Ratio", "DTE Range", "Gamma Cap Applied",
                        "Data Timestamp"],
            "Value": [
                str(len(agg_gex)),
                f"{agg_gex['total_call_oi'].sum():,.0f}",
                f"{agg_gex['total_put_oi'].sum():,.0f}",
                f"{(agg_gex['total_put_oi'].sum() / max(agg_gex['total_call_oi'].sum(), 1)):.2f}",
                f"{options_df['dte'].min()}–{options_df['dte'].max()} days",
                "0.05 (prevents 0DTE distortion)",
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ],
        }
        st.dataframe(pd.DataFrame(data).astype(str), use_container_width=True, hide_index=True)

        st.markdown("#### Regime Classification Scale")
        regime_info = pd.DataFrame([
            {"Tier": 1, "Code": "DEEP POSITIVE",  "Total GEX":  "≥ $1.5B",  "Behavior": "Max stabilization, dealers aggressively counter-trend"},
            {"Tier": 2, "Code": "POSITIVE",        "Total GEX":  "$0.2–1.5B","Behavior": "Stabilizing, mean-reverting, compressed ranges"},
            {"Tier": 3, "Code": "NEAR FLIP",       "Total GEX": "-$0.2–0.2B","Behavior": "Transition zone, either regime can dominate"},
            {"Tier": 4, "Code": "NEGATIVE",        "Total GEX": "-$1.5–-0.2B","Behavior": "Destabilizing, dealers chase price, amplified moves"},
            {"Tier": 5, "Code": "DEEP NEGATIVE",   "Total GEX":  "< -$1.5B", "Behavior": "Explosive, max amplification, expect large swings"},
        ])
        st.dataframe(regime_info, use_container_width=True, hide_index=True)

    # ── Footer ───────────────────────────────────────────────────
    st.markdown(
        "<p style='text-align:center;color:#3a4060;font-size:0.72rem;"
        "font-family:DM Mono,monospace;margin-top:2rem'>"
        "GEX Insights v2.0 · Yahoo Finance · Black-Scholes · "
        "For educational purposes only · Not financial advice</p>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
