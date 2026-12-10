# Apex Gold Pro — TradingView Pine Script v6 & Walk-Forward Backtester

[![CI](https://github.com/ayminem/apex-gold-pine/actions/workflows/ci.yml/badge.svg)](https://github.com/ayminem/apex-gold-pine/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Pine Script v6](https://img.shields.io/badge/Pine%20Script-v6-2962ff.svg)](pine/apex_gold_indicator.pine)

A **100% non-repainting** TradingView Pine Script v6 live trading indicator, matching Strategy Tester counterpart, and zero-dependency Python walk-forward verification suite engineered for **Gold (`XAUUSD` / `GC=F` / `PAXG`)** on **`5m` and `1H`** timeframes.

---

## What's Included

| Path | Purpose |
| --- | --- |
| [`pine/apex_gold_indicator.pine`](pine/apex_gold_indicator.pine) | **Live Trading Indicator** — Draws real-time Entry, SL, TP1, TP2, TP3 boxes & price tags, auto-upgrades SL to Breakeven/Profit-Lock trail, includes a live Order Ticket HUD with Lot Size calculator, and supports Readable + JSON Webhook alerts. |
| [`pine/apex_gold_strategy.pine`](pine/apex_gold_strategy.pine) | **Strategy Tester Counterpart** — Exact 1:1 Pine v6 strategy with explicit-quantity 3-tier scaling (`3-Tier`, `2-Tier`, or `Single Target / Raw Edge` modes) so you can verify performance on your own broker feed. |
| [`backtest/engine.py`](backtest/engine.py) & [`backtest/run_backtest.py`](backtest/run_backtest.py) | **Reproducible Python Backtester** — Pure Python 3.9+ stdlib (zero `pip install` required) to reproduce multi-feed walk-forward validation, fee stress tests, and raw-edge tests. |
| [`tests/test_engine.py`](tests/test_engine.py) | **Automated Tests** — Verifies TA primitives, zero-lookahead HTF resampling, and Pine Script v6 static syntax hygiene. |
| [`docs/STRATEGY_ARCHITECTURE.md`](docs/STRATEGY_ARCHITECTURE.md) | **Quant Architecture & Calibration Guide** — Full breakdown of every filter, exit mechanics, and broker commission setup. |

---

## Core Signal & Exit Architecture (Zero Repainting)

1. **Dual Momentum Trigger:** Confirmed closed-bar **Donchian(20) Breakout** OR **Keltner(20, 2.0) Expansion**.
2. **Non-Repainting Dual-EMA Higher-Timeframe Bias:** Completed `1H` bar (`[1]` with `lookahead_off`) aligned above/below both `1H EMA 20` and `1H EMA 50` (auto-scales to `4H` on `1H` charts).
3. **Trend & Institutional Value Confluence:** `SuperTrend(14, 3.0)` + `EMA 50 / EMA 200` + `EMA 50 Slope (6 bars)` + `Anchored VWAP` (auto-skips gracefully on zero-volume feeds).
4. **Intraday Volatility Sweet-Spot (`1.00× – 1.80× ATR / SMA50`):** Filters out dead consolidation chop (`< 1.00×`) and news-spike blow-offs (`> 1.80×`), automatically relaxed on `1H+` swing charts.
5. **Momentum & Anti-Climax Gate:** `ADX(14) >= 18` + `DI` alignment + max `3.0 ATR` extension from `EMA 21` + strong candle close (`>= 52%`) + `RSI(14)` exhaustion cap + London/NY session filter (`07:00–19:00 UTC`).
6. **Auto Signal Timeframe Floor (`Auto: Min 5m`):** If attached to a `1m` or `3m` chart, automatically evaluates completed non-repainting `5m` bars to avoid microstructure stop-hunt chop.
7. **3-Tier Exit Ladder + 2-Stage Profit-Lock Trail:**
   - **Initial Hard Stop:** `2.4 ATR` (never widens).
   - **TP1 (`40%` @ `+0.85R`):** Locks in early win rate, moves runner SL to **Breakeven (`+0.10R` fee buffer)**, and activates Stage-1 trail (`2.6 ATR`).
   - **TP2 (`30%` @ `+2.00R`):** Locks runner SL up to **TP1 (`+0.85R`)** and tightens to **Stage-2 Profit-Lock trail (`1.5 ATR`)**.
   - **TP3 (`30%` @ `+5.20R`):** Full trend-day runner target.

---

## Walk-Forward Backtest Summary

Reproducible via `python backtest/run_backtest.py` (next-bar-open fills, conservative SL-before-TP intrabar resolution, `0.004%`/side commission + `$0.05` slippage):

| Dataset & Split | Trades | Full-Trade WR *(TV Leg WR)* | Profit Factor | Net Return | Max DD |
| --- | ---: | :---: | ---: | ---: | ---: |
| **`GC=F` 5m — Full 60d (13,526 bars)** | 40 | **70.0%** *(85.9%)* | **2.43** | **+17.3%** | **1.7%** |
| &nbsp;&nbsp;↳ Fold 1 / Fold 2 / Fold 3 (20d each) | 12 / 14 / 14 | 75.0% / 71.4% / 64.3% | 2.11 / 3.32 / 2.03 | +3.0% / +8.1% / +5.4% | 1.0% each |
| **`PAXG-USD` 5m — Full 60d (17,264 unseen bars)** | 65 | **56.9%** *(75.0%)* | **1.51** | **+8.6%** | 3.5% |
| &nbsp;&nbsp;↳ PAXG Half 1 → Half 2 | 34 → 31 | 55.9% → 58.1% | 1.40 → 1.59 | +2.8% → +5.6% | 2.2% / 3.5% |
| **`GC=F` 1H — Full 2 Years (13,783 bars)** | 187 | **62.6%** *(79.9%)* | **1.50** | **+43.6%** | 8.7% |
| &nbsp;&nbsp;↳ GC 1H Year 1 (IS) → Year 2 (OOS) | 81 → 106 | 63.0% → 62.3% | 1.55 → 1.44 | +19.1% → +19.1% | 8.7% / 6.4% |

> **Transparency Note on Partial-TP Accounting:** TradingView counts each partial scale-out (`TP1`, `TP2`, `TP3`) as a separate closed trade in the Strategy Tester, which raises reported win rate (`TV Leg WR`). Both scripts include a **`Single Target + Trail (Raw Edge)`** mode (and `python backtest/run_backtest.py --mode raw`) so you can verify the underlying un-scaled edge directly (`GC=F 5m`: **PF 1.93 / +13.4%**, `PAXG 5m`: **PF 1.88 / +11.7%** with partial scaling completely OFF). Under **5× fee & slippage stress (`0.02%`/side + `$0.25`)**, `GC=F 5m` remains **PF 1.53 (+8.5%)**.

---

## Quick Start

### 1. TradingView Live Indicator (Recommended for Execution)
1. Open [`pine/apex_gold_indicator.pine`](pine/apex_gold_indicator.pine) and copy the full script.
2. In TradingView, open **Pine Editor** → paste → click **Add to chart** on **`OANDA:XAUUSD` (`5m`)**.
3. Open **Settings → Section 4** and enter your **Account Balance ($)** and **Risk Per Trade (%)** so the bottom-right HUD calculates exact **Lots & Units** automatically.
4. *(Optional)* Click **Alert (`+`) → Condition: `ApexGold LIVE` → `Any alert() function call`*. Switch **Alert Payload Format** to `JSON Webhook` if connecting to an automation bridge.

### 2. TradingView Strategy Tester Verification
1. Paste [`pine/apex_gold_strategy.pine`](pine/apex_gold_strategy.pine) into Pine Editor → **Add to chart** on `XAUUSD 5m` or `1H`.
2. Verify **Properties → Commission** matches your actual broker spread (default `0.005%` per side ≈ `$0.19`/side on `$3,800` Gold; crypto/futures traders should adjust accordingly).

### 3. Local Python Reproduction & Tests
```bash
# Run unit tests & Pine v6 static hygiene checks (Python 3.9+, zero dependencies)
python -m unittest discover -s tests -v

# Reproduce live walk-forward & fee-stress backtests from Yahoo Finance
python backtest/run_backtest.py

# Test raw un-scaled edge (no partial TP)
python backtest/run_backtest.py --mode raw

# Stress test with 2.5x fees & slippage
python backtest/run_backtest.py --comm 0.01 --slip 0.15
```

---

## Disclaimer

This repository is provided strictly for **educational and quantitative research purposes**. Nothing here is financial advice or a guarantee of future profits. Leveraged trading (especially XAUUSD/CFDs and futures) carries substantial risk of loss. Always forward-test on a paper account with your broker's real spread, swap, and slippage before risking real capital.

## License

[MIT](LICENSE)
