"""Unit tests for Apex Gold Pro TA engine, non-repainting HTF logic, and Pine v6 hygiene."""

import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backtest"))

from engine import (
    StrategyConfig,
    calc_adx,
    calc_atr,
    calc_ema,
    calc_rsi,
    calc_sma,
    calc_supertrend,
    resample_htf_nonrepaint,
    run_backtest,
)


def make_trending_bars(n: int = 400, step: float = 0.5) -> list[dict[str, float]]:
    bars = []
    px = 2500.0
    t0 = 1700000000
    for i in range(n):
        wave = math.sin(i * 0.25) * 2.0
        o = px
        c = px + step + wave * 0.2
        h = max(o, c) + 1.2
        l = min(o, c) - 0.8
        bars.append({"t": t0 + i * 300, "o": o, "h": h, "l": l, "c": c, "v": 1000.0})
        px = c
    return bars


class TestEnginePrimitives(unittest.TestCase):
    def test_sma_and_ema_basic(self):
        vals = [1.0, 2.0, 3.0, 4.0, 5.0]
        sma = calc_sma(vals, 3)
        self.assertTrue(math.isnan(sma[0]) and math.isnan(sma[1]))
        self.assertAlmostEqual(sma[2], 2.0)
        self.assertAlmostEqual(sma[4], 4.0)

        ema = calc_ema(vals, 3)
        self.assertAlmostEqual(ema[2], 2.0)
        self.assertAlmostEqual(ema[3], 3.0)

    def test_rsi_bounds(self):
        bars = make_trending_bars(100, step=1.0)
        rsi = calc_rsi([b["c"] for b in bars], 14)
        valid = [x for x in rsi if not math.isnan(x)]
        self.assertTrue(len(valid) > 50)
        self.assertTrue(all(0.0 <= x <= 100.0 for x in valid))
        self.assertGreater(valid[-1], 60.0)

    def test_atr_adx_supertrend(self):
        bars = make_trending_bars(120, step=0.8)
        h = [b["h"] for b in bars]
        l = [b["l"] for b in bars]
        c = [b["c"] for b in bars]
        atr = calc_atr(h, l, c, 14)
        self.assertGreater(atr[-1], 0.0)
        pdi, mdi, adx = calc_adx(h, l, c, 14)
        self.assertGreater(pdi[-1], mdi[-1])
        self.assertGreater(adx[-1], 20.0)
        st_dir, _ = calc_supertrend(h, l, c, atr, 3.0)
        self.assertEqual(st_dir[-1], 1)

    def test_htf_resample_strictly_non_repainting(self):
        # 12 bars of 5m = 1H bucket. Mutating bar 11 must NOT alter HTF close seen on bars 0..11!
        bars = make_trending_bars(36, step=1.0)
        c1, _, _ = resample_htf_nonrepaint(bars, 3600)
        bars_mut = [dict(b) for b in bars]
        bars_mut[11]["c"] += 999.0
        c2, _, _ = resample_htf_nonrepaint(bars_mut, 3600)
        for i in range(12):
            if math.isnan(c1[i]):
                self.assertTrue(math.isnan(c2[i]))
            else:
                self.assertEqual(c1[i], c2[i], f"Lookahead leak detected at bar {i}")

    def test_backtest_runs_cleanly_all_modes(self):
        bars = make_trending_bars(500, step=0.4)
        for mode in ("3tier", "2tier", "raw"):
            res = run_backtest(bars, 300, StrategyConfig(exit_mode=mode))
            self.assertIn("full", res)
            self.assertIn("legs", res)
            self.assertGreaterEqual(res["full"]["max_dd_pct"], 0.0)


class TestPineScriptV6Hygiene(unittest.TestCase):
    def test_pine_files_exist_and_balanced(self):
        ind_path = ROOT / "pine" / "apex_gold_indicator.pine"
        str_path = ROOT / "pine" / "apex_gold_strategy.pine"
        self.assertTrue(ind_path.exists())
        self.assertTrue(str_path.exists())

        ind_src = ind_path.read_text(encoding="utf-8")
        str_src = str_path.read_text(encoding="utf-8")

        for name, src in [("indicator", ind_src), ("strategy", str_src)]:
            self.assertIn("//@version=6", src, f"{name} must declare Pine Script v6")
            self.assertEqual(src.count("("), src.count(")"), f"Unbalanced parens in {name}")
            self.assertEqual(src.count("["), src.count("]"), f"Unbalanced brackets in {name}")
            # Pine v6 forbids when= on strategy calls and nz(bool)
            self.assertNotIn("when =", src, f"Deprecated v5 'when =' found in {name}")
            self.assertIsNone(re.search(r"nz\([^,]+,\s*(true|false)\)", src), f"Invalid v6 nz(bool) in {name}")
            # Ensure no accidental multi-assignment comma lines
            for line_no, line in enumerate(src.splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith("//"):
                    continue
                self.assertLessEqual(stripped.count(":="), 1, f"Multiple ':=' on line {line_no} of {name}")

        # Indicator must never reference strategy.* namespace
        self.assertNotIn("strategy.", ind_src)
        self.assertIn("indicator(", ind_src)
        self.assertIn("strategy(", str_src)


if __name__ == "__main__":
    unittest.main()
