"""TradingView-faithful zero-dependency TA & backtest engine for Apex Gold Pro.

Mirrors the exact Pine Script v6 math in pine/apex_gold_strategy.pine:
- Wilder RMA-based ATR, RSI, ADX/DMI
- SMA-seeded EMA & SuperTrend
- Strictly non-repainting higher-timeframe resampling (completed bar [1], lookahead_off)
- Next-bar-open fills & conservative stop-before-target intrabar resolution
"""

from __future__ import annotations

import json
import math
import urllib.request
from dataclasses import dataclass
from typing import Any


YAHOO_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; apex-gold-pine/1.0)"}


def fetch_yahoo_bars(symbol: str, range_str: str, interval: str, timeout: int = 15) -> list[dict[str, float]]:
    """Fetch OHLCV bars from Yahoo Finance public chart endpoint (stdlib only)."""
    url = f"https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?range={range_str}&interval={interval}"
    req = urllib.request.Request(url, headers=YAHOO_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    result = payload["chart"]["result"][0]
    timestamps = result.get("timestamp", [])
    quote = result["indicators"]["quote"][0]
    bars: list[dict[str, float]] = []
    for i, ts in enumerate(timestamps):
        o, h, l, c, v = quote["open"][i], quote["high"][i], quote["low"][i], quote["close"][i], quote["volume"][i]
        if None in (o, h, l, c):
            continue
        bars.append({
            "t": int(ts),
            "o": float(o),
            "h": float(h),
            "l": float(l),
            "c": float(c),
            "v": float(v) if v is not None else 0.0,
        })
    return bars


# -----------------------------------------------------------------------------
# TradingView-faithful TA primitives
# -----------------------------------------------------------------------------

def calc_sma(vals: list[float], length: int) -> list[float]:
    n = len(vals)
    out = [math.nan] * n
    acc = 0.0
    for i, v in enumerate(vals):
        acc += v
        if i >= length:
            acc -= vals[i - length]
        if i >= length - 1:
            out[i] = acc / length
    return out


def calc_ema(vals: list[float], length: int) -> list[float]:
    n = len(vals)
    out = [math.nan] * n
    alpha = 2.0 / (length + 1.0)
    acc = 0.0
    cnt = 0
    started = False
    for i, v in enumerate(vals):
        if math.isnan(v):
            continue
        if not started:
            acc += v
            cnt += 1
            if cnt == length:
                out[i] = acc / length
                started = True
        else:
            out[i] = alpha * v + (1.0 - alpha) * out[i - 1]
    return out


def calc_rma(vals: list[float], length: int) -> list[float]:
    n = len(vals)
    out = [math.nan] * n
    alpha = 1.0 / length
    acc = 0.0
    cnt = 0
    started = False
    for i, v in enumerate(vals):
        if math.isnan(v):
            continue
        if not started:
            acc += v
            cnt += 1
            if cnt == length:
                out[i] = acc / length
                started = True
        else:
            out[i] = alpha * v + (1.0 - alpha) * out[i - 1]
    return out


def calc_atr(highs: list[float], lows: list[float], closes: list[float], length: int) -> list[float]:
    n = len(closes)
    if n == 0:
        return []
    tr = [0.0] * n
    tr[0] = highs[0] - lows[0]
    for i in range(1, n):
        tr[i] = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
    return calc_rma(tr, length)


def calc_rsi(closes: list[float], length: int) -> list[float]:
    n = len(closes)
    if n < 2:
        return [math.nan] * n
    gains = [0.0] * n
    losses = [0.0] * n
    for i in range(1, n):
        diff = closes[i] - closes[i - 1]
        gains[i] = diff if diff > 0.0 else 0.0
        losses[i] = -diff if diff < 0.0 else 0.0
    avg_g = calc_rma(gains[1:], length)
    avg_l = calc_rma(losses[1:], length)
    out = [math.nan] * n
    for i in range(1, n):
        g, l = avg_g[i - 1], avg_l[i - 1]
        if math.isnan(g) or math.isnan(l):
            continue
        if l == 0.0:
            out[i] = 100.0
        elif g == 0.0:
            out[i] = 0.0
        else:
            rs = g / l
            out[i] = 100.0 - (100.0 / (1.0 + rs))
    return out


def calc_adx(highs: list[float], lows: list[float], closes: list[float], length: int) -> tuple[list[float], list[float], list[float]]:
    n = len(closes)
    if n == 0:
        return [], [], []
    plus_dm = [0.0] * n
    minus_dm = [0.0] * n
    tr = [0.0] * n
    tr[0] = highs[0] - lows[0]
    for i in range(1, n):
        up = highs[i] - highs[i - 1]
        dn = lows[i - 1] - lows[i]
        plus_dm[i] = up if (up > dn and up > 0.0) else 0.0
        minus_dm[i] = dn if (dn > up and dn > 0.0) else 0.0
        tr[i] = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
    atr = calc_rma(tr, length)
    pdm = calc_rma(plus_dm, length)
    mdm = calc_rma(minus_dm, length)
    pdi_arr = [math.nan] * n
    mdi_arr = [math.nan] * n
    dx = [math.nan] * n
    for i in range(n):
        if math.isnan(atr[i]) or atr[i] == 0.0:
            continue
        pdi = 100.0 * pdm[i] / atr[i]
        mdi = 100.0 * mdm[i] / atr[i]
        pdi_arr[i] = pdi
        mdi_arr[i] = mdi
        dx[i] = 100.0 * abs(pdi - mdi) / (pdi + mdi) if (pdi + mdi) > 0.0 else 0.0
    adx = calc_rma(dx, length)
    return pdi_arr, mdi_arr, adx


def calc_supertrend(highs: list[float], lows: list[float], closes: list[float], atr: list[float], mult: float) -> tuple[list[int], list[float]]:
    n = len(closes)
    st_dir = [1] * n
    st_band = [math.nan] * n
    up_b = [math.nan] * n
    dn_b = [math.nan] * n
    for i in range(n):
        if math.isnan(atr[i]):
            continue
        hl2 = (highs[i] + lows[i]) * 0.5
        bu = hl2 + mult * atr[i]
        bd = hl2 - mult * atr[i]
        if i == 0 or math.isnan(up_b[i - 1]):
            up_b[i], dn_b[i], st_dir[i], st_band[i] = bu, bd, 1, bd
        else:
            up_b[i] = bu if (bu < up_b[i - 1] or closes[i - 1] > up_b[i - 1]) else up_b[i - 1]
            dn_b[i] = bd if (bd > dn_b[i - 1] or closes[i - 1] < dn_b[i - 1]) else dn_b[i - 1]
            if st_dir[i - 1] == 1:
                if closes[i] < dn_b[i]:
                    st_dir[i], st_band[i] = -1, up_b[i]
                else:
                    st_dir[i], st_band[i] = 1, dn_b[i]
            else:
                if closes[i] > up_b[i]:
                    st_dir[i], st_band[i] = 1, dn_b[i]
                else:
                    st_dir[i], st_band[i] = -1, up_b[i]
    return st_dir, st_band


def calc_vwap_daily(bars: list[dict[str, float]]) -> list[float]:
    out = [math.nan] * len(bars)
    cum_pv = 0.0
    cum_v = 0.0
    prev_day = None
    for i, b in enumerate(bars):
        day = int(b["t"]) // 86400
        if day != prev_day:
            cum_pv = 0.0
            cum_v = 0.0
            prev_day = day
        tp = (b["h"] + b["l"] + b["c"]) / 3.0
        v = b["v"]
        cum_pv += tp * v
        cum_v += v
        out[i] = cum_pv / cum_v if cum_v > 0.0 else math.nan
    return out


def resample_htf_nonrepaint(bars: list[dict[str, float]], bucket_sec: int) -> tuple[list[float], list[float], list[float]]:
    """Return completed HTF (close, ema20, ema50) aligned to each LTF bar without lookahead."""
    htf_closes: list[float] = []
    cur_bucket = None
    cur_close = math.nan
    completed_idx: list[int] = []
    for b in bars:
        bk = int(b["t"]) // bucket_sec
        if cur_bucket is None:
            cur_bucket = bk
            cur_close = b["c"]
        elif bk != cur_bucket:
            htf_closes.append(cur_close)
            cur_bucket = bk
            cur_close = b["c"]
        else:
            cur_close = b["c"]
        completed_idx.append(len(htf_closes) - 1)
    if cur_bucket is not None:
        htf_closes.append(cur_close)

    e20 = calc_ema(htf_closes, 20)
    e50 = calc_ema(htf_closes, 50)
    n = len(bars)
    out_c = [math.nan] * n
    out_e20 = [math.nan] * n
    out_e50 = [math.nan] * n
    for i, idx in enumerate(completed_idx):
        if idx >= 0:
            out_c[i] = htf_closes[idx]
            out_e20[i] = e20[idx]
            out_e50[i] = e50[idx]
    return out_c, out_e20, out_e50


# -----------------------------------------------------------------------------
# Strategy Config & Backtest Runner
# -----------------------------------------------------------------------------

@dataclass(frozen=True)
class StrategyConfig:
    donch_len: int = 20
    kc_mult: float = 2.0
    st_mult: float = 3.0
    atr_len: int = 14
    adx_min: float = 18.0
    slope_len: int = 6
    min_vol_ratio: float = 1.00
    max_vol_ratio: float = 1.80
    max_ext_atr: float = 3.0
    min_close_pos: float = 0.52
    rsi_bull_cap: float = 78.0
    sess_start_utc: int = 7
    sess_end_utc: int = 19
    sl_atr_mult: float = 2.4
    min_stop_pct: float = 0.05
    exit_mode: str = "3tier"  # "3tier" | "2tier" | "raw"
    tp1_pct: float = 0.40
    tp1_r: float = 0.85
    tp2_pct: float = 0.30
    tp2_r: float = 2.00
    tp3_r: float = 5.20
    be_buffer_r: float = 0.10
    trail1_atr: float = 2.6
    trail2_atr: float = 1.5
    risk_pct: float = 1.0
    max_pos_mult: float = 3.0
    max_trades_day: int = 5
    max_day_loss_pct: float = 3.0
    cool_bars: int = 3
    use_htf_ema20: bool = True


def summarize_pnl(pnls: list[float], initial_capital: float = 10000.0) -> dict[str, float]:
    if not pnls:
        return {"trades": 0, "win_rate": 0.0, "profit_factor": 0.0, "net_pnl": 0.0, "net_pct": 0.0, "max_dd_pct": 0.0}
    eq = initial_capital
    peak = initial_capital
    max_dd = 0.0
    wins = 0
    gp = 0.0
    gl = 0.0
    for p in pnls:
        eq += p
        peak = max(peak, eq)
        if peak > 0.0:
            max_dd = max(max_dd, (peak - eq) / peak * 100.0)
        if p > 0.0:
            wins += 1
            gp += p
        else:
            gl += abs(p)
    pf = gp / gl if gl > 0.0 else (99.9 if gp > 0.0 else 0.0)
    net = eq - initial_capital
    return {
        "trades": len(pnls),
        "win_rate": wins / len(pnls) * 100.0,
        "profit_factor": pf,
        "net_pnl": net,
        "net_pct": net / initial_capital * 100.0,
        "max_dd_pct": max_dd,
    }


def run_backtest(
    bars: list[dict[str, float]],
    tf_sec: int,
    cfg: StrategyConfig | None = None,
    start_idx: int | None = None,
    end_idx: int | None = None,
    comm_pct: float = 0.004,
    slippage_pts: float = 0.05,
    initial_capital: float = 10000.0,
) -> dict[str, Any]:
    """Run an exact bar-by-bar simulation matching pine/apex_gold_strategy.pine."""
    cfg = cfg or StrategyConfig()
    n = len(bars)
    s_i = max(210, cfg.donch_len + 5, start_idx or 210)
    e_i = min(n, end_idx or n)

    opens = [b["o"] for b in bars]
    highs = [b["h"] for b in bars]
    lows = [b["l"] for b in bars]
    closes = [b["c"] for b in bars]
    vols = [b["v"] for b in bars]

    ema20 = calc_ema(closes, 20)
    ema21 = calc_ema(closes, 21)
    ema50 = calc_ema(closes, 50)
    ema200 = calc_ema(closes, 200)
    atr14 = calc_atr(highs, lows, closes, cfg.atr_len)
    atr20 = calc_atr(highs, lows, closes, 20)
    atr_sma = calc_sma([0.0 if math.isnan(x) else x for x in atr14], 50)
    rsi14 = calc_rsi(closes, 14)
    pdi, mdi, adx = calc_adx(highs, lows, closes, cfg.atr_len)
    st_dir, _ = calc_supertrend(highs, lows, closes, atr14, cfg.st_mult)
    kc_u = [ema20[i] + cfg.kc_mult * atr20[i] if not (math.isnan(ema20[i]) or math.isnan(atr20[i])) else math.nan for i in range(n)]
    kc_l = [ema20[i] - cfg.kc_mult * atr20[i] if not (math.isnan(ema20[i]) or math.isnan(atr20[i])) else math.nan for i in range(n)]
    vwap = calc_vwap_daily(bars)
    vol_sma = calc_sma(vols, 20)

    htf_sec = 3600 if tf_sec <= 900 else 14400 if tf_sec <= 3600 else 86400
    htf_c, htf_e20, htf_e50 = resample_htf_nonrepaint(bars, htf_sec)

    use_any_tp1 = cfg.exit_mode in ("3tier", "2tier")
    use_3tier = cfg.exit_mode == "3tier"

    equity = initial_capital
    pos = 0
    qty = 0.0
    init_q = 0.0
    ep = 0.0
    sl = 0.0
    tp1 = 0.0
    tp2 = 0.0
    tp3 = 0.0
    risk_u = 0.0
    tp1_hit = False
    tp2_hit = False
    pending = None

    full_pnls: list[float] = []
    leg_pnls: list[float] = []
    cur_pnl = 0.0

    trades_today = 0
    cur_day = None
    day_start_eq = equity
    daily_locked = False
    last_loss_bar = -10000

    for i in range(s_i, e_i):
        day = int(bars[i]["t"]) // 86400
        if day != cur_day:
            cur_day = day
            trades_today = 0
            day_start_eq = equity
            daily_locked = False

        # 1. Execute pending next-bar-open market entry
        if pending is not None and pos == 0:
            side, p_risk = pending
            pending = None
            fill = opens[i] + (slippage_pts if side == 1 else -slippage_pts)
            r_u = max(p_risk, fill * (cfg.min_stop_pct / 100.0))
            sl = fill - side * r_u
            tp1 = fill + side * r_u * cfg.tp1_r
            tp2 = fill + side * r_u * cfg.tp2_r
            tp3 = fill + side * r_u * cfg.tp3_r
            risk_u = r_u
            q = min((equity * (cfg.risk_pct / 100.0)) / r_u, (equity * cfg.max_pos_mult) / fill)
            if q > 0.0:
                pos = side
                qty = q
                init_q = q
                ep = fill
                tp1_hit = False
                tp2_hit = False
                cur_pnl = 0.0
                trades_today += 1

        # 2. Intrabar exits (conservative: SL evaluated before targets)
        if pos != 0:
            closed = False
            if pos == 1:
                if lows[i] <= sl:
                    ex = min(opens[i], sl) - slippage_pts
                    pnl = (ex - ep) * qty - (ep + ex) * qty * (comm_pct / 100.0)
                    equity += pnl
                    leg_pnls.append(pnl)
                    cur_pnl += pnl
                    full_pnls.append(cur_pnl)
                    if cur_pnl < 0.0:
                        last_loss_bar = i
                    pos = 0
                    qty = 0.0
                    closed = True
                else:
                    if use_any_tp1 and not tp1_hit and highs[i] >= tp1:
                        q1 = init_q * cfg.tp1_pct
                        pnl1 = (tp1 - ep) * q1 - (ep + tp1) * q1 * (comm_pct / 100.0)
                        equity += pnl1
                        leg_pnls.append(pnl1)
                        cur_pnl += pnl1
                        qty -= q1
                        tp1_hit = True
                        sl = max(sl, ep + risk_u * cfg.be_buffer_r)
                    if use_3tier and tp1_hit and not tp2_hit and highs[i] >= tp2 and qty > 1e-9:
                        q2 = min(qty, init_q * cfg.tp2_pct)
                        pnl2 = (tp2 - ep) * q2 - (ep + tp2) * q2 * (comm_pct / 100.0)
                        equity += pnl2
                        leg_pnls.append(pnl2)
                        cur_pnl += pnl2
                        qty -= q2
                        tp2_hit = True
                        sl = max(sl, tp1)
                    if highs[i] >= tp3 and qty > 1e-9:
                        pnl3 = (tp3 - ep) * qty - (ep + tp3) * qty * (comm_pct / 100.0)
                        equity += pnl3
                        leg_pnls.append(pnl3)
                        cur_pnl += pnl3
                        full_pnls.append(cur_pnl)
                        pos = 0
                        qty = 0.0
                        closed = True
                    elif qty <= 1e-9:
                        full_pnls.append(cur_pnl)
                        pos = 0
                        closed = True
            else:
                if highs[i] >= sl:
                    ex = max(opens[i], sl) + slippage_pts
                    pnl = (ep - ex) * qty - (ep + ex) * qty * (comm_pct / 100.0)
                    equity += pnl
                    leg_pnls.append(pnl)
                    cur_pnl += pnl
                    full_pnls.append(cur_pnl)
                    if cur_pnl < 0.0:
                        last_loss_bar = i
                    pos = 0
                    qty = 0.0
                    closed = True
                else:
                    if use_any_tp1 and not tp1_hit and lows[i] <= tp1:
                        q1 = init_q * cfg.tp1_pct
                        pnl1 = (ep - tp1) * q1 - (ep + tp1) * q1 * (comm_pct / 100.0)
                        equity += pnl1
                        leg_pnls.append(pnl1)
                        cur_pnl += pnl1
                        qty -= q1
                        tp1_hit = True
                        sl = min(sl, ep - risk_u * cfg.be_buffer_r)
                    if use_3tier and tp1_hit and not tp2_hit and lows[i] <= tp2 and qty > 1e-9:
                        q2 = min(qty, init_q * cfg.tp2_pct)
                        pnl2 = (ep - tp2) * q2 - (ep + tp2) * q2 * (comm_pct / 100.0)
                        equity += pnl2
                        leg_pnls.append(pnl2)
                        cur_pnl += pnl2
                        qty -= q2
                        tp2_hit = True
                        sl = min(sl, tp1)
                    if lows[i] <= tp3 and qty > 1e-9:
                        pnl3 = (ep - tp3) * qty - (ep + tp3) * qty * (comm_pct / 100.0)
                        equity += pnl3
                        leg_pnls.append(pnl3)
                        cur_pnl += pnl3
                        full_pnls.append(cur_pnl)
                        pos = 0
                        qty = 0.0
                        closed = True
                    elif qty <= 1e-9:
                        full_pnls.append(cur_pnl)
                        pos = 0
                        closed = True

            # Monotonic ATR trailing stop on bar close
            if not closed and pos != 0 and (tp1_hit or not use_any_tp1):
                tr_m = cfg.trail2_atr if (use_3tier and tp2_hit) else cfg.trail1_atr
                if tr_m > 0.0 and not math.isnan(atr14[i]):
                    if pos == 1:
                        sl = max(sl, closes[i] - atr14[i] * tr_m)
                    else:
                        sl = min(sl, closes[i] + atr14[i] * tr_m)

        if day_start_eq > 0.0 and (equity - day_start_eq) / day_start_eq * 100.0 <= -cfg.max_day_loss_pct:
            daily_locked = True

        # 3. Signal generation on confirmed bar close
        if pos != 0 or pending is not None or daily_locked or trades_today >= cfg.max_trades_day or (i - last_loss_bar) <= cfg.cool_bars:
            continue
        if any(math.isnan(x) for x in (ema21[i], ema50[i], ema200[i], atr14[i], rsi14[i], adx[i], kc_u[i])):
            continue

        hr = (int(bars[i]["t"]) % 86400) // 3600
        if tf_sec < 3600 and not (cfg.sess_start_utc <= hr < cfg.sess_end_utc):
            continue

        htf_bull = (math.isnan(htf_e50[i]) or htf_c[i] > htf_e50[i]) and (not cfg.use_htf_ema20 or math.isnan(htf_e20[i]) or htf_c[i] > htf_e20[i])
        htf_bear = (math.isnan(htf_e50[i]) or htf_c[i] < htf_e50[i]) and (not cfg.use_htf_ema20 or math.isnan(htf_e20[i]) or htf_c[i] < htf_e20[i])

        has_vol = (not math.isnan(vol_sma[i])) and vol_sma[i] > 0.0 and (not math.isnan(vwap[i]))
        vwap_bull = (not has_vol) or (closes[i] > vwap[i])
        vwap_bear = (not has_vol) or (closes[i] < vwap[i])

        slope_bull = ema50[i] > ema50[i - cfg.slope_len]
        slope_bear = ema50[i] < ema50[i - cfg.slope_len]

        atr_r = atr14[i] / atr_sma[i] if atr_sma[i] > 0.0 else 1.0
        eff_min_v = cfg.min_vol_ratio if tf_sec < 3600 else 0.85
        eff_max_v = cfg.max_vol_ratio if tf_sec < 3600 else 99.0
        vol_ok = eff_min_v <= atr_r <= eff_max_v

        d_hi = max(highs[i - cfg.donch_len:i])
        d_lo = min(lows[i - cfg.donch_len:i])
        br = max(highs[i] - lows[i], 1e-6)
        cpos = (closes[i] - lows[i]) / br
        ext_up = (closes[i] - ema21[i]) / atr14[i] if atr14[i] > 0.0 else 0.0
        ext_dn = (ema21[i] - closes[i]) / atr14[i] if atr14[i] > 0.0 else 0.0

        brk_l = (closes[i] > d_hi) or (closes[i] > kc_u[i] and closes[i - 1] <= kc_u[i - 1])
        brk_s = (closes[i] < d_lo) or (closes[i] < kc_l[i] and closes[i - 1] >= kc_l[i - 1])

        l_sig = (
            htf_bull and vwap_bull and slope_bull
            and st_dir[i] == 1 and closes[i] > ema50[i] and closes[i] > ema200[i]
            and brk_l and adx[i] >= cfg.adx_min and pdi[i] > mdi[i]
            and vol_ok and cpos >= cfg.min_close_pos and ext_up <= cfg.max_ext_atr and rsi14[i] < cfg.rsi_bull_cap
        )
        s_sig = (
            htf_bear and vwap_bear and slope_bear
            and st_dir[i] == -1 and closes[i] < ema50[i] and closes[i] < ema200[i]
            and brk_s and adx[i] >= cfg.adx_min and mdi[i] > pdi[i]
            and vol_ok and cpos <= (1.0 - cfg.min_close_pos) and ext_dn <= cfg.max_ext_atr and rsi14[i] > (100.0 - cfg.rsi_bull_cap)
        )

        if l_sig and not s_sig:
            pending = (1, atr14[i] * cfg.sl_atr_mult)
        elif s_sig and not l_sig:
            pending = (-1, atr14[i] * cfg.sl_atr_mult)

    return {
        "full": summarize_pnl(full_pnls, initial_capital),
        "legs": summarize_pnl(leg_pnls, initial_capital),
    }
