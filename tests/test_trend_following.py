"""Trend-following evaluator tests."""
import unittest

from silentmarkets_bridge.trend_following import evaluate_trend_following


def make_candles(closes):
    result = []
    for i, close in enumerate(closes):
        previous = closes[i - 1] if i else close
        result.append({"open": previous, "high": max(previous, close) + 0.1,
                       "low": min(previous, close) - 0.1, "close": close})
    return result


class TrendFollowingTests(unittest.TestCase):
    def test_insufficient_data_is_no_trade(self):
        result = evaluate_trend_following(make_candles([1.0 + i * 0.001 for i in range(20)]))
        self.assertEqual(result.decision, "NO_TRADE")

    def test_aligned_trend_without_pullback_is_no_trade(self):
        result = evaluate_trend_following(make_candles([100 + i * 0.5 for i in range(60)]))
        self.assertEqual(result.decision, "NO_TRADE")
        self.assertIn("pullback", result.reason)

    def test_malformed_ohlc_rejected(self):
        candles = make_candles([100 + i * 0.5 for i in range(60)])
        candles[-1]["high"] = 1
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            evaluate_trend_following(candles)


if __name__ == "__main__":
    unittest.main()
