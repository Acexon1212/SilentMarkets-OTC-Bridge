import unittest

from silentmarkets_bridge.strategy_selector import classify_regime, select_strategy


def candle(o, h, l, c):
    return {"open": o, "high": h, "low": l, "close": c}


class StrategySelectorTests(unittest.TestCase):
    def test_insufficient_data_abstains(self):
        result = select_strategy([candle(100, 101, 99, 100)] * 20, market_type="OTC")
        self.assertEqual(result.decision, "NO_TRADE")
        self.assertEqual(result.regime, "INSUFFICIENT_DATA")

    def test_disabled_mode_never_selects(self):
        data = [candle(100, 101, 99, 100)] * 60
        result = select_strategy(data, market_type="FOREX", mode="DISABLED")
        self.assertEqual(result.decision, "NO_TRADE")
        self.assertIsNone(result.selected_strategy)

    def test_requires_explicit_market_type(self):
        with self.assertRaises(ValueError):
            select_strategy([candle(100, 101, 99, 100)] * 60, market_type="UNKNOWN")

    def test_manual_requires_known_strategy(self):
        with self.assertRaises(ValueError):
            select_strategy([candle(100, 101, 99, 100)] * 60,
                            market_type="OTC", mode="MANUAL", manual_strategy="MAGIC")

    def test_manual_mode_uses_only_pinned_strategy(self):
        data = [candle(100, 101, 99, 100) for _ in range(60)]
        result = select_strategy(data, market_type="OTC", mode="MANUAL",
                                 manual_strategy="RSI_REVERSAL")
        self.assertEqual(result.decision, "NO_TRADE")
        self.assertEqual(set(result.strategy_results), {"RSI_REVERSAL"})

    def test_single_setup_is_not_enough(self):
        # Flat data produces no strategy setup; selector must abstain.
        data = [candle(100, 100.2, 99.8, 100) for _ in range(80)]
        result = select_strategy(data, market_type="OTC")
        self.assertEqual(result.decision, "NO_TRADE")
        self.assertIsNone(result.selected_strategy)

    def test_regime_classifier_returns_expected_categories(self):
        flat = [candle(100, 100.2, 99.8, 100) for _ in range(60)]
        self.assertEqual(classify_regime(flat), "RANGE")
        rising = []
        for i in range(60):
            close = 100 + i
            rising.append(candle(close - 0.2, close + 0.5, close - 0.5, close))
        self.assertEqual(classify_regime(rising), "TREND")


if __name__ == "__main__":
    unittest.main()
