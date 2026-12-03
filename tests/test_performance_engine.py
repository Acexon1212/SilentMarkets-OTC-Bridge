import unittest
from datetime import datetime, timedelta, timezone

from silentmarkets_bridge.performance_engine import (
    TradeResult, chronological_split, performance_report,
)


class PerformanceEngineTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def trade(self, day, market="OTC", outcome="WIN", stake=10.0,
              payout=0.8, net=None, expiry="1m"):
        return TradeResult(
            timestamp=self.start + timedelta(days=day),
            market_type=market, instrument="EURUSD" if market == "FOREX" else "EURUSD-OTC",
            strategy="RSI", strategy_version="1", regime="RANGE",
            timeframe="1m", outcome=outcome, stake=stake,
            payout_rate=payout if market == "OTC" and outcome in {"WIN", "LOSS"} else None,
            net_pnl=net if market == "FOREX" and outcome in {"WIN", "LOSS"} else None,
            expiry=expiry if market == "OTC" else None,
        )

    def test_otc_payout_adjusted_profit_and_loss(self):
        rows = [self.trade(0, outcome="WIN"), self.trade(1, outcome="LOSS")]
        report = performance_report(rows, "OTC", minimum_sample=2)
        self.assertEqual(report.net_pnl, -2.0)
        self.assertEqual(report.win_rate, 0.5)
        self.assertEqual(report.expectancy_per_resolved_trade, -1.0)

    def test_forex_uses_supplied_net_pnl_after_costs(self):
        rows = [
            self.trade(0, market="FOREX", net=12.5),
            self.trade(1, market="FOREX", outcome="LOSS", net=-7.5),
        ]
        report = performance_report(rows, "FOREX", minimum_sample=2)
        self.assertEqual(report.net_pnl, 5.0)
        self.assertAlmostEqual(report.profit_factor, 12.5 / 7.5, places=7)

    def test_markets_are_never_mixed(self):
        rows = [self.trade(0), self.trade(1, market="FOREX", net=20)]
        self.assertEqual(performance_report(rows, "OTC").total_records, 1)
        self.assertEqual(performance_report(rows, "FOREX").total_records, 1)

    def test_void_and_unresolved_excluded_from_win_rate_and_expectancy(self):
        rows = [
            self.trade(0, outcome="WIN"),
            self.trade(1, outcome="VOID"),
            self.trade(2, outcome="UNRESOLVED"),
        ]
        report = performance_report(rows, "OTC", minimum_sample=2)
        self.assertEqual(report.wins, 1)
        self.assertEqual(report.voids, 1)
        self.assertEqual(report.unresolved, 1)
        self.assertEqual(report.win_rate, 1.0)
        self.assertEqual(report.status, "INSUFFICIENT_SAMPLE")

    def test_drawdown_and_losing_streak(self):
        rows = [
            self.trade(0, outcome="WIN", stake=10, payout=0.8),
            self.trade(1, outcome="LOSS"),
            self.trade(2, outcome="LOSS"),
            self.trade(3, outcome="WIN", stake=10, payout=0.8),
        ]
        report = performance_report(rows, "OTC", minimum_sample=1)
        self.assertEqual(report.max_drawdown, 20.0)
        self.assertEqual(report.max_losing_streak, 2)

    def test_chronological_split_does_not_shuffle(self):
        rows = [self.trade(i) for i in [3, 1, 4, 0, 2]]
        train, test = chronological_split(rows, 0.6)
        self.assertEqual([r.timestamp.day for r in train], [1, 2, 3])
        self.assertEqual([r.timestamp.day for r in test], [4, 5])

    def test_invalid_payout_is_rejected(self):
        with self.assertRaises(ValueError):
            performance_report([self.trade(0, payout=1.2)], "OTC")

    def test_timezone_is_required(self):
        bad = self.trade(0)
        bad = TradeResult(**{**bad.__dict__, "timestamp": datetime(2026, 1, 1)})
        with self.assertRaises(ValueError):
            performance_report([bad], "OTC")


if __name__ == "__main__":
    unittest.main()
