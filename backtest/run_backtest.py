#!/usr/bin/env python3
"""Reproducible multi-feed walk-forward & fee-stress backtest CLI for Apex Gold Pro.

Usage:
    python backtest/run_backtest.py
    python backtest/run_backtest.py --mode raw
    python backtest/run_backtest.py --comm 0.01 --slip 0.15
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import StrategyConfig, fetch_yahoo_bars, run_backtest


def fmt_row(label: str, res: dict) -> str:
    f, l = res["full"], res["legs"]
    return (
        f"{label:28s} | N={f['trades']:3d} | "
        f"FullWR={f['win_rate']:5.1f}% (TV={l['win_rate']:5.1f}%) | "
        f"PF={f['profit_factor']:4.2f} | "
        f"Net={f['net_pct']:+6.1f}% (${f['net_pnl']:+7.1f}) | "
        f"MaxDD={f['max_dd_pct']:4.1f}%"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Walk-forward backtest runner for Apex Gold Pro")
    parser.add_argument("--mode", choices=["3tier", "2tier", "raw"], default="3tier", help="Exit mode")
    parser.add_argument("--comm", type=float, default=0.004, help="Commission percent per side (default 0.004%%)")
    parser.add_argument("--slip", type=float, default=0.05, help="Slippage in USD/oz per fill (default $0.05)")
    args = parser.parse_args()

    cfg = StrategyConfig(exit_mode=args.mode)
    print(f"=== Apex Gold Pro — Walk-Forward Validation (mode={args.mode}, comm={args.comm}%/side, slip=${args.slip}) ===\n")

    feeds = [
        ("GC=F", "60d", "5m", 300),
        ("PAXG-USD", "60d", "5m", 300),
        ("GC=F", "730d", "1h", 3600),
    ]
    data = {}
    for sym, rng, iv, tf_sec in feeds:
        print(f"Fetching {sym} {iv} ({rng})...", end=" ", flush=True)
        bars = fetch_yahoo_bars(sym, rng, iv)
        print(f"{len(bars)} bars")
        data[(sym, iv)] = (bars, tf_sec)

    print()
    gc5, tf5 = data[("GC=F", "5m")]
    f1, f2 = len(gc5) // 3, (2 * len(gc5)) // 3
    print(fmt_row("GC=F 5m FULL (60d)", run_backtest(gc5, tf5, cfg, comm_pct=args.comm, slippage_pts=args.slip)))
    print(fmt_row("  -> Fold 1 (First 20d)", run_backtest(gc5, tf5, cfg, 210, f1, args.comm, args.slip)))
    print(fmt_row("  -> Fold 2 (Middle 20d)", run_backtest(gc5, tf5, cfg, f1, f2, args.comm, args.slip)))
    print(fmt_row("  -> Fold 3 (Recent 20d)", run_backtest(gc5, tf5, cfg, f2, len(gc5), args.comm, args.slip)))

    px5, _ = data[("PAXG-USD", "5m")]
    p1 = len(px5) // 2
    print(fmt_row("PAXG-USD 5m FULL (Unseen)", run_backtest(px5, tf5, cfg, comm_pct=args.comm, slippage_pts=args.slip)))
    print(fmt_row("  -> PAXG Half 1", run_backtest(px5, tf5, cfg, 210, p1, args.comm, args.slip)))
    print(fmt_row("  -> PAXG Half 2", run_backtest(px5, tf5, cfg, p1, len(px5), args.comm, args.slip)))

    gc1h, tf1h = data[("GC=F", "1h")]
    h1 = len(gc1h) // 2
    print(fmt_row("GC=F 1H FULL (2yr)", run_backtest(gc1h, tf1h, cfg, comm_pct=args.comm, slippage_pts=args.slip)))
    print(fmt_row("  -> GC 1H Year 1 (IS)", run_backtest(gc1h, tf1h, cfg, 210, h1, args.comm, args.slip)))
    print(fmt_row("  -> GC 1H Year 2 (OOS)", run_backtest(gc1h, tf1h, cfg, h1, len(gc1h), args.comm, args.slip)))

    if args.mode == "3tier":
        print("\n--- Fee & Slippage Stress Test (GC=F 5m) ---")
        for cm, slp, lbl in [(0.01, 0.15, "2.5x Stress (0.01% + $0.15)"), (0.02, 0.25, "5.0x Extreme (0.02% + $0.25)")]:
            print(fmt_row(lbl, run_backtest(gc5, tf5, cfg, comm_pct=cm, slippage_pts=slp)))
        print("\n--- Raw Edge Proof (Partial TP OFF) ---")
        raw_cfg = StrategyConfig(exit_mode="raw")
        print(fmt_row("GC=F 5m (Raw Edge)", run_backtest(gc5, tf5, raw_cfg, comm_pct=args.comm, slippage_pts=args.slip)))
        print(fmt_row("PAXG 5m (Raw Edge)", run_backtest(px5, tf5, raw_cfg, comm_pct=args.comm, slippage_pts=args.slip)))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
