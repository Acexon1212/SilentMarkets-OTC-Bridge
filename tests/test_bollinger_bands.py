"""Tests for Bollinger-band re-entry strategy."""
import unittest

from silentmarkets_bridge.bollinger_bands import evaluate_bollinger_bands


def candle(o, h, l, c):
    return {"open": o, "high": h, "low": l, "close": c}


class BollingerBandsTests(unittest.TestCase):
    def test_insufficient_data_abstains(self):
        result = evaluate_bollinger_bands([candle(100, 101, 99, 100)] * 10)
        self.assertEqual(result.decision, "NO_TRADE")
        self.assertIsNone(result.lower_band)

    def test_no_band_excursion_abstains(self):
        data = [candle(100, 100.2, 99.8, 100) for _ in range(25)]
        result = evaluate_bollinger_bands(data)
        self.assertEqual(result.decision, "NO_TRADE")

    def test_bullish_lower_band_reentry_setup(self):
        closes = [100, 100.2, 99.9, 100.1, 100, 100.2, 99.8, 100.1, 100, 100.2,
                  99.9, 100.1, 100, 100.2, 99.8, 100.1, 100, 100.2, 100, 100.1, 90, 101]
        data = [candle(v - 0.1, v + 0.2, v - 0.2, v) for v in closes]
        data[-2] = candle(90.2, 90.4, 89.8, 90)
        data[-1] = candle(90.2, 101.2, 90.1, 101)
        result = evaluate_bollinger_bands(data, period=20, deviations=2)
        self.assertEqual(result.decision, "SETUP")
        self.assertEqual(result.direction, "CALL")
        self.assertEqual(result.entry_reference, "NEXT_TRADABLE_PRICE")

    def test_bearish_upper_band_reentry_setup(self):
        closes = [100, 99.8, 100.1, 99.9, 100, 99.8, 100.2, 99.9, 100, 99.8,
                  100.1, 99.9, 100, 99.8, 100.2, 99.9, 100, 99.8, 100, 99.9, 110, 99]
        data = [candle(v + 0.1, v + 0.2, v - 0.2, v) for v in closes]
        data[-2] = candle(109.8, 110.2, 109.6, 110)
        data[-1] = candle(109.8, 109.9, 98.8, 99)
        result = evaluate_bollinger_bands(data, period=20, deviations=2)
        self.assertEqual(result.decision, "SETUP")
        self.assertEqual(result.direction, "PUT")

    def test_invalid_ohlc_rejected(self):
        data = [candle(100, 101, 99, 100)] * 22
        data[-1] = candle(100, 99, 98, 100)
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            evaluate_bollinger_bands(data)

    def test_invalid_configuration_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_bollinger_bands([candle(100, 101, 99, 100)] * 25,
                                     deviations=5)


if __name__ == "__main__":
    unittest.main()
