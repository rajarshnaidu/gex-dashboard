# GEX Insights Dashboard

Real-time Gamma Exposure analysis and dealer positioning insights for any stock or ETF.

## What is GEX?

**Gamma Exposure (GEX)** measures the aggregate gamma risk across all options contracts. It reveals how dealers will behave:

- **Positive GEX**: Dealers hedge by buying dips and selling rips (stabilizing market)
- **Negative GEX**: Dealers hedge by selling rallies and buying dips (destabilizing, explosive moves)

This dashboard shows you the exact strike levels where dealer hedging will kick in, allowing you to anticipate market moves.

## Key Features

- **Ticker Search**: Type any stock or ETF ticker (SPY, QQQ, TSLA, NVDA, etc.)
- **Expiration Selection**: View GEX for a specific expiration or aggregated across all dates
- **Live Data**: Refresh to pull the latest options chain
- **Key Levels**:
  - **Gamma Flip**: The strike where GEX crosses zero (stability boundary)
  - **Call Wall**: Resistance zone where dealers short calls
  - **Put Wall**: Support zone where dealers long puts
  - **Max Pain**: Strike where retail loses the most at expiration
- **Dealer Positioning Summary**: Plain-English explanation of market regime and dealer activity

## Installation

```bash
pip install -r requirements.txt
```

## Running the Dashboard

```bash
streamlit run app.py
```

Then open your browser to `http://localhost:8501`

## How to Read the Dashboard

1. **Search for a ticker** in the sidebar (e.g., SPY)
2. **Select an expiration date** or view all expirations aggregated
3. **Review the metrics row** to see current price and total GEX
4. **Read the dealer positioning summary** for a plain-English interpretation
5. **Study the GEX chart**:
   - Green bars = positive GEX (bullish/stabilizing)
   - Red bars = negative GEX (bearish/destabilizing)
   - Blue line = current price
   - Purple dashed line = Gamma Flip level
   - Green dotted line = Call Wall (resistance)
   - Red dotted line = Put Wall (support)
   - Orange dash-dot line = Max Pain
6. **Check high-gamma zones** to see where dealer hedging will be most intense

## Understanding the Regimes

### Positive Gamma Regime
Markets behave like a spring—moved too far, they snap back. Dealers will hedge by buying dips and selling rips. This creates a stabilizing feedback loop. Great for range-bound trading.

### Negative Gamma Regime
Markets behave like an avalanche—move in one direction and the momentum accelerates. Dealers hedge by chasing price moves, amplifying swings. Expect larger moves and sharp reversals.

## API/Data Sources

- **Options Data**: Yahoo Finance (via `yfinance`)
- **Risk-Free Rate**: 13-week Treasury bill yield
- **Greeks Calculation**: Black-Scholes model with live implied volatility

## Architecture

- `data_fetcher.py` — Yahoo Finance integration
- `gex_engine.py` — Black-Scholes gamma calculation and aggregation
- `levels.py` — Key level detection (Flip, Call Wall, Put Wall, Max Pain)
- `visualizer.py` — Plotly chart generation
- `app.py` — Streamlit dashboard entry point

## Performance

Data is cached for 5 minutes to avoid excessive API calls. Hit the **Refresh Data** button to update immediately.

## Disclaimer

This tool is for educational and informational purposes only. Not financial advice. Always do your own research and consult a financial advisor before making trading decisions.
