"""
visualizer.py — Visualization Layer v2.0

Full aesthetic overhaul:
  • Dark institutional theme (deep navy / teal / crimson)
  • GEX chart with cleaner strike filtering and level annotations
  • Vanna exposure chart (vol-driven flow concentration)
  • Charm hotspots table
  • Regime indicator badge
  • Dealer reliability gauge
"""

import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import pandas as pd
from typing import Dict, Any, Optional

# ──────────────────────────────────────────────────────────────────────────────
# Design tokens — institutional dark theme
# ──────────────────────────────────────────────────────────────────────────────
BG_PAPER   = "#0a0e1a"
BG_PLOT    = "#0f1422"
BG_CARD    = "#141929"
TEXT_PRI   = "#e8eaf6"
TEXT_SEC   = "#8892b0"
GRID_COL   = "#1e2640"
BORDER_COL = "#2a3050"

C_POSITIVE = "#00d4aa"
C_NEGATIVE = "#ff4757"
C_NEUTRAL  = "#ffd32a"
C_SPOT     = "#60a5fa"
C_FLIP     = "#c084fc"
C_MAXPAIN  = "#fb923c"
C_VANNA_POS = "#34d399"
C_VANNA_NEG = "#f87171"
C_CHARM     = "#a78bfa"

FONT_FAMILY = "DM Mono, Courier New, monospace"

_LAYOUT_BASE = dict(
    paper_bgcolor=BG_PAPER,
    plot_bgcolor =BG_PLOT,
    font=dict(family=FONT_FAMILY, color=TEXT_PRI, size=11),
    margin=dict(l=60, r=40, t=70, b=50),
    xaxis=dict(gridcolor=GRID_COL, linecolor=BORDER_COL, tickcolor=TEXT_SEC,
               showgrid=True, zeroline=False),
    yaxis=dict(gridcolor=GRID_COL, linecolor=BORDER_COL, tickcolor=TEXT_SEC,
               showgrid=True, zeroline=True, zerolinecolor=BORDER_COL),
)


def _base_fig(**kwargs) -> go.Figure:
    fig = go.Figure()
    layout = {**_LAYOUT_BASE, **kwargs}
    fig.update_layout(**layout)
    return fig


def _focus_strikes(agg_gex: pd.DataFrame, spot: float,
                   pct_range: float = 0.12) -> pd.DataFrame:
    """Return only strikes within ±12% of spot — the actionable zone."""
    lo, hi = spot * (1 - pct_range), spot * (1 + pct_range)
    return agg_gex[(agg_gex["strike"] >= lo) & (agg_gex["strike"] <= hi)].copy()


# ──────────────────────────────────────────────────────────────────────────────
# GEX Chart
# ──────────────────────────────────────────────────────────────────────────────

def create_gex_chart(agg_gex: pd.DataFrame, levels: Dict[str, Any],
                     ticker: str, expiration: Optional[str] = None) -> go.Figure:
    """
    Main GEX bar chart — dark institutional theme with all key levels.
    Filtered to ±12% around spot for maximum readability.
    """
    spot   = levels["spot_price"]
    regime = levels["regime"]
    df     = _focus_strikes(agg_gex, spot)

    colors = [C_POSITIVE if v >= 0 else C_NEGATIVE for v in df["total_net_gex"]]
    opacities = [0.85 if abs(v) > df["total_net_gex"].abs().quantile(0.75) else 0.55
                 for v in df["total_net_gex"]]

    fig = _base_fig(
        height=560,
        hovermode="x unified",
        showlegend=True,
        legend=dict(orientation="h", x=0, y=-0.12, font=dict(size=10, color=TEXT_SEC)),
    )

    # GEX bars
    fig.add_trace(go.Bar(
        x=df["strike"], y=df["total_net_gex"],
        marker=dict(color=colors, opacity=opacities, line=dict(width=0)),
        name="Net GEX",
        hovertemplate="<b>Strike $%{x:.2f}</b><br>GEX: %{y:.3f}B<extra></extra>",
    ))

    def vline(x, color, dash, width, label, pos="top"):
        fig.add_vline(x=x, line=dict(color=color, width=width, dash=dash),
                      annotation_text=f"<b>{label}</b>",
                      annotation_position=pos,
                      annotation_font=dict(color=color, size=10))

    vline(spot, C_SPOT, "solid", 2.5, f"${spot:.2f}")
    vline(levels["gamma_flip"], C_FLIP, "dash", 1.8, f"Flip ${levels['gamma_flip']:.2f}")

    cw = levels["call_wall"]
    if cw["strike"] > 0:
        vline(cw["strike"], C_POSITIVE, "dot", 1.5,
              f"Call Wall ${cw['strike']:.0f}", "top right")

    pw = levels["put_wall"]
    if pw["strike"] > 0:
        vline(pw["strike"], C_NEGATIVE, "dot", 1.5,
              f"Put Wall ${pw['strike']:.0f}", "bottom right")

    mp = levels["max_pain"]
    if mp > 0:
        vline(mp, C_MAXPAIN, "dashdot", 1.5,
              f"Max Pain ${mp:.0f}", "bottom")

    gvwap = levels.get("gvwap", 0)
    if gvwap > 0:
        fig.add_vline(x=gvwap, line=dict(color="#f59e0b", width=1.5, dash="dot"),
                      annotation_text=f"<b>GVWAP ${gvwap:.2f}</b>",
                      annotation_position="top left",
                      annotation_font=dict(color="#f59e0b", size=9))

    # Regime badge
    fig.add_annotation(
        text=f"<b>{regime['label']}</b>",
        xref="paper", yref="paper", x=0.99, y=0.99,
        showarrow=False, xanchor="right", yanchor="top",
        bgcolor=regime["color"], font=dict(color="#000", size=11),
        borderpad=5,
    )

    exp_label = expiration or "All Expirations"
    fig.update_layout(
        title=dict(
            text=f"<b>{ticker}</b> · GEX by Strike · <span style='color:{TEXT_SEC}'>{exp_label}</span>",
            x=0.01, xanchor="left", font=dict(size=14, color=TEXT_PRI),
        ),
        xaxis_title="Strike ($)",
        yaxis_title="Net GEX (B$)",
        bargap=0.15,
    )
    return fig


# ──────────────────────────────────────────────────────────────────────────────
# Vanna Chart
# ──────────────────────────────────────────────────────────────────────────────

def create_vanna_chart(agg_gex: pd.DataFrame, levels: Dict[str, Any],
                       ticker: str) -> go.Figure:
    """
    Vanna exposure by strike — shows where vol-driven dealer flows concentrate.

    Positive vanna bars: when VIX drops, these strikes see buying pressure.
    Negative vanna bars: when VIX spikes, these strikes see selling pressure.
    """
    spot = levels["spot_price"]
    df   = _focus_strikes(agg_gex, spot)

    colors = [C_VANNA_POS if v >= 0 else C_VANNA_NEG for v in df["total_net_vanna"]]

    fig = _base_fig(height=380, hovermode="x unified", showlegend=False)

    fig.add_trace(go.Bar(
        x=df["strike"], y=df["total_net_vanna"],
        marker=dict(color=colors, opacity=0.75, line=dict(width=0)),
        name="Net Vanna",
        hovertemplate="<b>Strike $%{x:.2f}</b><br>Vanna: %{y:.4f}<extra></extra>",
    ))

    fig.add_vline(x=spot, line=dict(color=C_SPOT, width=2, dash="solid"),
                  annotation_text=f"<b>${spot:.2f}</b>",
                  annotation_font=dict(color=C_SPOT, size=10))

    # Vanna walls
    vw = levels.get("vanna_walls", {})
    pos_wall = vw.get("positive", {})
    neg_wall = vw.get("negative", {})
    if pos_wall.get("strike", 0) > 0:
        fig.add_vline(x=pos_wall["strike"],
                      line=dict(color=C_VANNA_POS, width=1.5, dash="dot"),
                      annotation_text=f"<b>+Vanna ${pos_wall['strike']:.0f}</b>",
                      annotation_font=dict(color=C_VANNA_POS, size=9))
    if neg_wall.get("strike", 0) > 0:
        fig.add_vline(x=neg_wall["strike"],
                      line=dict(color=C_VANNA_NEG, width=1.5, dash="dot"),
                      annotation_text=f"<b>−Vanna ${neg_wall['strike']:.0f}</b>",
                      annotation_font=dict(color=C_VANNA_NEG, size=9))

    fig.update_layout(
        title=dict(
            text=f"<b>{ticker}</b> · Vanna Exposure · "
                 f"<span style='color:{TEXT_SEC}'>Vol-Driven Dealer Flows</span>",
            x=0.01, xanchor="left", font=dict(size=13, color=TEXT_PRI),
        ),
        xaxis_title="Strike ($)",
        yaxis_title="Net Vanna",
        bargap=0.15,
    )
    return fig


# ──────────────────────────────────────────────────────────────────────────────
# Tables
# ──────────────────────────────────────────────────────────────────────────────

def _table_fig(header_vals, cell_vals_list, col_colors, title_text,
               height=260) -> go.Figure:
    fig = _base_fig(height=height)
    fig.add_trace(go.Table(
        header=dict(
            values=[f"<b>{v}</b>" for v in header_vals],
            fill_color=BG_CARD, align="center",
            font=dict(color=TEXT_SEC, size=11, family=FONT_FAMILY),
            line_color=BORDER_COL, height=32,
        ),
        cells=dict(
            values=cell_vals_list,
            fill_color=[[BG_PLOT if i % 2 == 0 else BG_CARD
                         for i in range(len(cell_vals_list[0]))]],
            align="center",
            font=dict(size=11, color=col_colors, family=FONT_FAMILY),
            line_color=BORDER_COL, height=28,
        ),
    ))
    fig.update_layout(
        title=dict(text=title_text, x=0.01, xanchor="left",
                   font=dict(size=12, color=TEXT_PRI)),
        margin=dict(l=10, r=10, t=45, b=10),
    )
    return fig


def create_high_gamma_zones_table(high_gamma_zones: pd.DataFrame) -> go.Figure:
    df = high_gamma_zones.copy()
    strikes  = ["$" + f"{v:.2f}" for v in df["strike"]]
    gex_vals = [f"{v:+.3f}B" for v in df["total_net_gex"]]
    abs_vals = [f"{v:.3f}B"  for v in df["abs_gex"]]
    colors   = [C_POSITIVE if v >= 0 else C_NEGATIVE for v in df["total_net_gex"]]

    return _table_fig(
        ["Strike", "Net GEX", "Abs GEX"],
        [strikes, gex_vals, abs_vals],
        [colors, colors, [TEXT_PRI] * len(df)],
        "Top Gamma Zones",
    )


def create_charm_table(charm_hotspots: pd.DataFrame) -> go.Figure:
    df = charm_hotspots.copy()
    strikes  = ["$" + f"{v:.2f}" for v in df["strike"]]
    charm_v  = [f"{v:+.4f}" for v in df["total_net_charm"]]
    abs_v    = [f"{v:.4f}"  for v in df["abs_charm"]]
    colors   = [C_CHARM] * len(df)

    return _table_fig(
        ["Strike", "Net Charm", "Abs Charm"],
        [strikes, charm_v, abs_v],
        [colors, colors, [TEXT_PRI] * len(df)],
        "Charm Hotspots (Expiration-Day Pins)",
    )


# ──────────────────────────────────────────────────────────────────────────────
# Dealer Reliability Gauge
# ──────────────────────────────────────────────────────────────────────────────

def create_reliability_gauge(reliability: dict) -> go.Figure:
    """Gauge chart showing dealer assumption reliability score 0–100."""
    score = reliability["score"]
    color = reliability["color"]

    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        number=dict(font=dict(size=28, color=color, family=FONT_FAMILY),
                    suffix=""),
        title=dict(text="<b>Model Reliability</b>",
                   font=dict(size=12, color=TEXT_SEC, family=FONT_FAMILY)),
        gauge=dict(
            axis=dict(range=[0, 100], tickwidth=1, tickcolor=TEXT_SEC,
                      tickfont=dict(size=9, color=TEXT_SEC),
                      nticks=6),
            bar=dict(color=color, thickness=0.25),
            bgcolor=BG_CARD,
            borderwidth=1,
            bordercolor=BORDER_COL,
            steps=[
                dict(range=[0,  40], color="#1a0a0a"),
                dict(range=[40, 70], color="#1a1600"),
                dict(range=[70, 100], color="#001a14"),
            ],
            threshold=dict(line=dict(color=color, width=3),
                           thickness=0.75, value=score),
        ),
    ))
    fig.update_layout(
        paper_bgcolor=BG_PAPER,
        font=dict(color=TEXT_PRI, family=FONT_FAMILY),
        height=200,
        margin=dict(l=20, r=20, t=40, b=10),
    )
    return fig


# ──────────────────────────────────────────────────────────────────────────────
# Positioning Summary (plain-English HTML)
# ──────────────────────────────────────────────────────────────────────────────

def create_dealer_positioning_summary(levels: Dict[str, Any]) -> str:
    spot    = levels["spot_price"]
    flip    = levels["gamma_flip"]
    regime  = levels["regime"]
    cw      = levels["call_wall"]
    pw      = levels["put_wall"]
    mp      = levels["max_pain"]
    tv      = levels.get("total_vanna", 0)
    tc      = levels.get("total_charm", 0)

    r_color = regime["color"]
    lines   = [
        f"<span style='color:{r_color};font-weight:700;font-size:1.05em'>"
        f"▶ {regime['label']}</span><br>"
        f"<span style='color:#8892b0'>{regime['description']}</span>"
    ]

    # Price vs flip
    if spot < flip:
        lines.append(
            f"📍 Price <b>${spot:.2f}</b> is <b style='color:#ff6b81'>BELOW</b> "
            f"the Gamma Flip <b>${flip:.2f}</b> — unstable zone, larger moves expected."
        )
    else:
        diff = ((spot - flip) / spot) * 100
        lines.append(
            f"📍 Price <b>${spot:.2f}</b> is <b style='color:#00d4aa'>ABOVE</b> "
            f"the Gamma Flip <b>${flip:.2f}</b> (+{diff:.1f}%) — dealers providing cushion."
        )

    # Call wall
    if cw["strike"] > 0 and spot < cw["strike"]:
        pct = ((cw["strike"] - spot) / spot) * 100
        lines.append(
            f"⬆️ <b>Call Wall (Resistance)</b> at <b>${cw['strike']:.2f}</b> "
            f"— {pct:.1f}% above current. Dealer selling pressure zone."
        )

    # Put wall
    if pw["strike"] > 0 and spot > pw["strike"]:
        pct = ((spot - pw["strike"]) / spot) * 100
        lines.append(
            f"⬇️ <b>Put Wall (Support)</b> at <b>${pw['strike']:.2f}</b> "
            f"— {pct:.1f}% below current. Dealer buying support zone."
        )

    # Max pain
    if mp > 0:
        pct = ((mp - spot) / spot) * 100
        direction = "above" if pct > 0 else "below"
        lines.append(
            f"💀 <b>Max Pain</b> at <b>${mp:.2f}</b> "
            f"({abs(pct):.1f}% {direction} current) — expiration gravitational attractor."
        )

    # Vanna context
    if abs(tv) > 0.001:
        if tv > 0:
            lines.append(
                f"〽️ <b>Vanna Bias: Bullish</b> — net vanna positive. "
                f"VIX drops will trigger mechanical dealer buying."
            )
        else:
            lines.append(
                f"〽️ <b>Vanna Bias: Bearish</b> — net vanna negative. "
                f"VIX spikes will trigger mechanical dealer selling."
            )

    return "<br><br>".join(lines)


def create_layered_gex_chart(agg_gex: pd.DataFrame, levels: dict,
                              ticker: str, layer: str = "Net GEX",
                              expiration: str = None) -> go.Figure:
    """
    7-layer GEX chart — toggle between structural views.

    Layers:
      Net GEX      default — positive/negative dealer gamma
      Call GEX     call-side only
      Put GEX      put-side only (absolute values, shown negative)
      Net Vanna    vol-driven dealer flow exposure
      Net Charm    time-driven dealer flow exposure
      Call OI      raw call open interest by strike
      Put OI       raw put open interest by strike
    """
    spot = levels["spot_price"]
    df   = _focus_strikes(agg_gex, spot)

    layer_map = {
        "Net GEX":   ("total_net_gex",   C_POSITIVE, C_NEGATIVE, "Net GEX (B$)"),
        "Call GEX":  ("total_call_gex",  C_POSITIVE, C_POSITIVE, "Call GEX (B$)"),
        "Put GEX":   ("total_put_gex",   C_NEGATIVE, C_NEGATIVE, "Put GEX (B$)"),
        "Net Vanna": ("total_net_vanna", C_VANNA_POS, C_VANNA_NEG, "Net Vanna"),
        "Net Charm": ("total_net_charm", C_CHARM, C_CHARM, "Net Charm"),
        "Call OI":   ("total_call_oi",   C_POSITIVE, C_POSITIVE, "Call OI"),
        "Put OI":    ("total_put_oi",    C_NEGATIVE, C_NEGATIVE, "Put OI"),
    }

    col_key, pos_col, neg_col, y_label = layer_map.get(layer, layer_map["Net GEX"])

    if col_key not in df.columns:
        return create_gex_chart(agg_gex, levels, ticker, expiration)

    vals   = df[col_key]
    colors = [pos_col if v >= 0 else neg_col for v in vals]

    fig = _base_fig(height=560, hovermode="x unified", showlegend=False)
    fig.add_trace(go.Bar(
        x=df["strike"], y=vals,
        marker=dict(color=colors, opacity=0.80, line=dict(width=0)),
        name=layer,
        hovertemplate=f"<b>Strike $%{{x:.2f}}</b><br>{layer}: %{{y:.4f}}<extra></extra>",
    ))

    regime = levels["regime"]
    fig.add_vline(x=spot, line=dict(color=C_SPOT, width=2.5),
                  annotation_text=f"<b>${spot:.2f}</b>",
                  annotation_font=dict(color=C_SPOT, size=10))
    fig.add_vline(x=levels["gamma_flip"], line=dict(color=C_FLIP, width=1.8, dash="dash"),
                  annotation_text=f"<b>Flip ${levels['gamma_flip']:.2f}</b>",
                  annotation_font=dict(color=C_FLIP, size=10))

    gvwap = levels.get("gvwap", 0)
    if gvwap > 0:
        fig.add_vline(x=gvwap, line=dict(color="#f59e0b", width=1.5, dash="dot"),
                      annotation_text=f"<b>GVWAP ${gvwap:.2f}</b>",
                      annotation_position="top left",
                      annotation_font=dict(color="#f59e0b", size=9))

    fig.add_annotation(text=f"<b>{regime['label']}</b>",
                       xref="paper", yref="paper", x=0.99, y=0.99,
                       showarrow=False, xanchor="right", yanchor="top",
                       bgcolor=regime["color"], font=dict(color="#000", size=11), borderpad=5)

    exp_label = expiration or "All Expirations"
    fig.update_layout(
        title=dict(text=f"<b>{ticker}</b> · {layer} · <span style='color:{TEXT_SEC}'>{exp_label}</span>",
                   x=0.01, xanchor="left", font=dict(size=14, color=TEXT_PRI)),
        xaxis_title="Strike ($)", yaxis_title=y_label, bargap=0.15,
    )
    return fig


def create_sss_gauge(sss: dict) -> go.Figure:
    """SSS — Structural Stress Score gauge (0-100) with tier bands."""
    score = sss["score"]
    color = sss["color"]

    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        number=dict(font=dict(size=32, color=color, family=FONT_FAMILY)),
        title=dict(text=f"<b>SSS — Structural Stress</b><br>"
                        f"<span style='font-size:10px;color:{TEXT_SEC}'>{sss['tier']}</span>",
                   font=dict(size=12, color=TEXT_SEC, family=FONT_FAMILY)),
        gauge=dict(
            axis=dict(range=[0, 100], tickwidth=1, tickcolor=TEXT_SEC,
                      tickvals=[30, 55, 75, 90],
                      ticktext=["WATCH", "CAUTION", "IMMINENT", "CONFIRM"],
                      tickfont=dict(size=8, color=TEXT_SEC)),
            bar=dict(color=color, thickness=0.28),
            bgcolor=BG_CARD,
            borderwidth=1, bordercolor=BORDER_COL,
            steps=[
                dict(range=[0,  30], color="#051a10"),
                dict(range=[30, 55], color="#1a1600"),
                dict(range=[55, 75], color="#1a0f00"),
                dict(range=[75, 90], color="#1a0808"),
                dict(range=[90, 100], color="#1a0505"),
            ],
            threshold=dict(line=dict(color=color, width=3), thickness=0.75, value=score),
        ),
    ))
    fig.update_layout(
        paper_bgcolor=BG_PAPER,
        font=dict(color=TEXT_PRI, family=FONT_FAMILY),
        height=220, margin=dict(l=20, r=20, t=50, b=10),
    )
    return fig

