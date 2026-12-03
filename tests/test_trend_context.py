"""Tests for the closed-candle trend context engine."""
import unittest

from silentmarkets_bridge.trend_context import classify_trend, ema, rsi_wilder


class TrendContextTests(unittest.TestCase):
    def test_insufficient_data_abstains(self):
        result = classify_trend([1.0, 1.1, 1.2])
        self.assertEqual(result.status, "INSUFFICIENT_DATA")
        self.assertIsNone(result.ema_fast)

    def test_ema_is_deterministic(self):
        self.assertAlmostEqual(ema([1, 2, 3], 2), 2.5555555556, places=8)

    def test_rsi_all_gains_is_100(self):
        self.assertEqual(rsi_wilder([float(i) for i in range(1, 17)], 14), 100.0)

    def test_uptrend_classifies_bullish(self):
        result = classify_trend([100.0 + i * 0.5 for i in range(60)])
        self.assertEqual(result.status, "BULLISH")

    def test_downtrend_classifies_bearish(self):
        result = classify_trend([200.0 - i * 0.5 for i in range(60)])
        self.assertEqual(result.status, "BEARISH")

    def test_invalid_price_rejected(self):
        with self.assertRaises(ValueError):
            classify_trend([1.0, float("nan")])


if __name__ == "__main__":
    unittest.main()
