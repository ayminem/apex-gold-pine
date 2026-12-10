# Strategy Architecture & Quantitative Methodology

## 1. Why Momentum Over Mean-Reversion on Intraday Gold (`XAUUSD`)

During live multi-archetype testing across `GC=F` (COMEX Gold Futures) and `PAXG-USD` (24/7 Spot Gold):
- Raw dip-buying / mean-reversion strategies (`Connors RSI(2)`, Bollinger fades) produced flat or negative gross expectancy on `5m` and `15m` Gold (`PF ~0.87–1.03`) because Gold exhibits strong session-driven directional bursts during London and New York liquidity windows.
- Trend-aligned momentum breakout systems (`Donchian(20)` + `Keltner(20, 2.0)` gated by `SuperTrend(14, 3.0)` and Higher-Timeframe EMA alignment) consistently produced positive expectancy across multi-year `1H` and multi-month `5m` samples — even with partial take-profits completely disabled.

## 2. Role of Each Structural Filter

| Filter | Parameter Default | Failure Mode It Eliminates |
| --- | --- | --- |
| **Signal Timeframe Floor** | `Auto (Min 5m)` | Prevents `1m`/`3m` spread drag and stop-run microstructure noise while keeping `1m` chart visuals. |
| **Dual-EMA HTF Bias** | `1H EMA20 & EMA50` (`[1]`, `lookahead_off`) | Prevents taking counter-trend intraday breakouts against institutional hourly order flow without repainting. |
| **EMA 50 Slope** | `e50 > e50[6]` (`30m` on `5m`) | Filters breakouts into flat or rolling-over trends. |
| **Volatility Sweet-Spot** | `1.00× <= ATR/SMA50 <= 1.80×` | Skips low-volatility drift chop (`< 1.00×`) AND news-spike climax candles (`> 1.80×`, e.g., CPI/NFP). Automatically relaxed on `1H+` charts. |
| **Anchored VWAP** | Daily VWAP (`intraday`), Monthly (`1D`) | Aligns entries with institutional session fair value; automatically bypassed on feeds without volume. |
| **Anti-Climax Cap** | `<= 3.0 ATR` from `EMA 21`, `RSI(14) < 78` | Stops chasing parabolic exhaustion candles. |
| **Session Filter** | `07:00–19:00 UTC` (London + NY) | Eliminates low-liquidity Asian rollover whipsaws on `< 1H` charts. |

## 3. Broker Fee & Spread Calibration

Gold (`XAUUSD`) CFD spreads are typically **`$0.12–$0.30` round-trip** (`~0.003%–0.008%` total at `$3,700–$3,800/oz`).
- Never test intraday `5m` Gold with crypto-taker fees (`0.05%` per side = `$3.80/oz` round-trip, >12× real Gold CFD spread), or every intraday scalp will appear artificially negative.
- `pine/apex_gold_strategy.pine` defaults to `0.005%` per side (`0.01%` round-trip ≈ `$0.38/oz`) plus `1` tick slippage — conservatively above major ECN/OANDA Gold spreads.
- For **Crypto (`BTCUSDT`, `ETHUSDT`)** or **High-Fee Brokers**, update `commission_value` in Strategy Properties and switch to `15m` or `1H` timeframes where target distances easily clear `0.10%` round-trip fees.

## 4. Non-Repainting Guarantee

Both Pine scripts enforce strict non-repainting rules:
1. All entry signals require `barstate.isconfirmed` (confirmed bar close only).
2. All `request.security()` calls use `lookahead = barmerge.lookahead_off` and explicitly index `[1]` (last completed higher-timeframe bar).
3. In `Auto (Min 5m)` mode on lower charts (`1m`/`3m`), signals fire strictly once on `timeframe.change(sigTf)` using the freshly closed `[1]` bar of `sigTf`.
4. Stop losses are monotonic (can only tighten toward profit, never widen) and honor open-gap fills honestly in the indicator's performance tracker.
