import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from swing_scanner.data import demo_bars
from swing_scanner.indicators import pct_change, rsi, sma
from swing_scanner.report import render_html
from swing_scanner.scoring import score_symbol


class TestIndicators(unittest.TestCase):
    def test_sma(self):
        self.assertEqual(sma([1, 2, 3, 4], 2), 3.5)
        self.assertIsNone(sma([1], 5))

    def test_rsi_bounds(self):
        rising = [float(i) for i in range(1, 40)]
        self.assertEqual(rsi(rising), 100.0)
        self.assertIsNone(rsi([1.0, 2.0]))

    def test_pct_change(self):
        self.assertAlmostEqual(pct_change([100.0] * 20 + [110.0], 20), 10.0)


class TestScoring(unittest.TestCase):
    def test_demo_is_deterministic_and_bounded(self):
        a, b = demo_bars("SHOP.TO"), demo_bars("SHOP.TO")
        self.assertEqual([x.close for x in a], [x.close for x in b])
        r = score_symbol("SHOP.TO", a)
        self.assertTrue(0 <= r.score <= 100)
        self.assertAlmostEqual(sum(r.breakdown.values()), r.score, places=1)
        self.assertLess(r.stop, r.close)
        self.assertGreater(r.target, r.close)

    def test_report_renders(self):
        html = render_html([score_symbol("AAPL", demo_bars("AAPL"))], demo=True)
        self.assertIn("AAPL", html)
        self.assertIn("Demo mode", html)


if __name__ == "__main__":
    unittest.main()
