"""Tests for the RSI reversal evaluator."""
import unittest

from silentmarkets_bridge.rsi_reversal import evaluate_rsi_reversal


def candle(o, h, l, c):
    return {"open": o, "high": h, "low": l, "close": c}


class RSIReversalTests(unittest.TestCase):
    def test_insufficient_data_abstains(self):
        result = evaluate_rsi_reversal([candle(10, 11, 9, 10)] * 10)
        self.assertEqual(result.decision, "NO_TRADE")
        self.assertIsNone(result.rsi_current)

    def test_no_extreme_crossing_abstains(self):
        closes = [100 + i * 0.1 for i in range(20)]
        data = [candle(v - 0.02, v + 0.1, v - 0.1, v) for v in closes]
        result = evaluate_rsi_reversal(data)
        self.assertEqual(result.decision, "NO_TRADE")

    def test_invalid_ohlc_rejected(self):
        data = [candle(10, 11, 9, 10)] * 20
        data[-1] = candle(10, 9, 8, 10)
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            evaluate_rsi_reversal(data)

    def test_invalid_thresholds_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_rsi_reversal([candle(10, 11, 9, 10)] * 20,
                                  oversold=70, overbought=30)


if __name__ == "__main__":
    unittest.main()
