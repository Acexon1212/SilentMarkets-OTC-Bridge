"""Support/resistance breakout-retest tests."""
import unittest

from silentmarkets_bridge.support_resistance import (
    evaluate_support_resistance, _clusters,
)


def candle(o, h, l, c):
    return {"open": o, "high": h, "low": l, "close": c}


class SupportResistanceTests(unittest.TestCase):
    def test_insufficient_data_abstains(self):
        result = evaluate_support_resistance([candle(10, 11, 9, 10)] * 8)
        self.assertEqual(result.decision, "NO_TRADE")

    def test_clusters_require_repeated_touches(self):
        self.assertEqual(_clusters([100.0, 100.1, 105.0], 0.003, 2), [(100.05, 2)])

    def test_no_breakout_is_no_trade(self):
        data = [candle(10, 10.5, 9.5, 10) for _ in range(30)]
        result = evaluate_support_resistance(data)
        self.assertEqual(result.decision, "NO_TRADE")

    def test_bullish_breakout_and_retest_produces_setup(self):
        data = [candle(100, 101, 99, 100) for _ in range(24)]
        data[5] = candle(104, 105, 103, 104)
        data[12] = candle(104, 105.1, 103, 104)
        data[-3] = candle(104, 104.5, 103.5, 104)
        data[-2] = candle(104, 106, 103.8, 105.6)
        data[-1] = candle(105.1, 105.8, 104.9, 105.5)
        result = evaluate_support_resistance(data)
        self.assertEqual(result.decision, "SETUP")
        self.assertEqual(result.direction, "BULLISH")
        self.assertAlmostEqual(result.level, 105.05, places=2)
        self.assertEqual(result.entry_reference, "NEXT_TRADABLE_PRICE")

    def test_invalid_ohlc_rejected(self):
        data = [candle(10, 9, 8, 10)] * 20
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            evaluate_support_resistance(data)

    def test_invalid_configuration_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_support_resistance([candle(10, 11, 9, 10)] * 20,
                                        minimum_touches=1)


if __name__ == "__main__":
    unittest.main()
