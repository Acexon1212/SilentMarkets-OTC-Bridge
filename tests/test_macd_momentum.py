"""Tests for MACD momentum strategy."""
import unittest

from silentmarkets_bridge.macd_momentum import evaluate_macd_momentum


def candle(o, h, l, c):
    return {"open": o, "high": h, "low": l, "close": c}


class MACDMomentumTests(unittest.TestCase):
    def test_insufficient_data_abstains(self):
        result = evaluate_macd_momentum([candle(100, 101, 99, 100)] * 20)
        self.assertEqual(result.decision, "NO_TRADE")
        self.assertIsNone(result.macd)

    def test_steady_trend_without_fresh_crossover_abstains(self):
        data = [candle(v - 0.1, v + 0.2, v - 0.2, v)
                for v in [100 + i * 0.5 for i in range(60)]]
        result = evaluate_macd_momentum(data)
        self.assertEqual(result.decision, "NO_TRADE")
        self.assertIsNotNone(result.macd)

    def test_invalid_ohlc_rejected(self):
        data = [candle(100, 101, 99, 100)] * 40
        data[-1] = candle(100, 99, 98, 100)
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            evaluate_macd_momentum(data)

    def test_invalid_periods_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_macd_momentum([candle(100, 101, 99, 100)] * 40,
                                   fast_period=26, slow_period=12)

    def test_minimum_data_configuration_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_macd_momentum([candle(100, 101, 99, 100)] * 40,
                                   minimum_candles=10)


if __name__ == "__main__":
    unittest.main()
