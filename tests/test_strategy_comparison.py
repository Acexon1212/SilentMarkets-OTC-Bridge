import unittest
from datetime import datetime, timedelta, timezone

from silentmarkets_bridge.performance_engine import TradeResult
from silentmarkets_bridge.strategy_comparison import compare_strategies


class StrategyComparisonTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def trade(self, day, strategy, outcome="WIN", market="OTC", instrument="EURUSD-OTC",
              regime="RANGE", timeframe="1m", payout=0.8, net=None):
        return TradeResult(
            timestamp=self.start + timedelta(days=day),
            market_type=market, instrument=instrument, strategy=strategy,
            strategy_version="1", regime=regime, timeframe=timeframe,
            outcome=outcome, stake=10,
            payout_rate=payout if market == "OTC" and outcome in {"WIN", "LOSS"} else None,
            net_pnl=net if market == "FOREX" and outcome in {"WIN", "LOSS"} else None,
            expiry="1m" if market == "OTC" else None,
        )

    def test_compares_only_same_cohort_and_keeps_strategies_separate(self):
        rows = [
            self.trade(0, "RSI", "WIN"), self.trade(1, "RSI", "WIN"),
            self.trade(2, "MACD", "LOSS"), self.trade(3, "MACD", "LOSS"),
            self.trade(4, "RSI", "WIN", instrument="GBPUSD-OTC"),
        ]
        result = compare_strategies(rows, "OTC", minimum_sample=2)
        eur = result[("EURUSD-OTC", "RANGE", "1m", "1m", "OTC")]
        self.assertEqual([r.strategy for r in eur], ["MACD", "RSI"])
        self.assertEqual([r.assessment for r in eur], ["NO_POSITIVE_EDGE", "EDGE_CANDIDATE"])
        self.assertIn(("GBPUSD-OTC", "RANGE", "1m", "1m", "OTC"), result)

    def test_insufficient_sample_is_not_ranked_as_edge(self):
        result = compare_strategies([self.trade(0, "RSI")], "OTC", minimum_sample=30)
        row = next(iter(result.values()))[0]
        self.assertEqual(row.assessment, "INSUFFICIENT_SAMPLE")

    def test_forex_and_otc_are_never_mixed(self):
        rows = [
            self.trade(0, "RSI", "WIN"),
            self.trade(1, "RSI", "WIN", market="FOREX", instrument="EURUSD", net=4),
        ]
        result = compare_strategies(rows, "FOREX", minimum_sample=1)
        self.assertEqual(len(result), 1)
        self.assertEqual(next(iter(result))[0], "EURUSD")

    def test_rejects_invalid_market_and_sample(self):
        with self.assertRaises(ValueError):
            compare_strategies([], "BOTH")
        with self.assertRaises(ValueError):
            compare_strategies([], "OTC", minimum_sample=0)


if __name__ == "__main__":
    unittest.main()
