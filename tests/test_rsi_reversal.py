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

    def test_bullish_oversold_recovery_setup(self):
        closes = list(range(100, 84, -1)) + [90]
        data = [candle(v - 0.2, v + 0.2, v - 0.4, v) for v in closes]
        data[-1] = candle(85.2, 90.2, 84.8, 90)
        result = evaluate_rsi_reversal(data, period=3)
        self.assertEqual(result.decision, "SETUP")
        self.assertEqual(result.direction, "CALL")
        self.assertEqual(result.entry_reference, "NEXT_TRADABLE_PRICE")

    def test_bearish_overbought_rejection_setup(self):
        closes = list(range(100, 116)) + [110]
        data = [candle(v + 0.2, v + 0.4, v - 0.2, v) for v in closes]
        data[-1] = candle(115.2, 115.4, 109.8, 110)
        result = evaluate_rsi_reversal(data, period=3)
        self.assertEqual(result.decision, "SETUP")
        self.assertEqual(result.direction, "PUT")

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
