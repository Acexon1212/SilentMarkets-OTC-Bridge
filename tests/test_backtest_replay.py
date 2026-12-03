import unittest
from datetime import datetime, timedelta, timezone

from silentmarkets_bridge.backtest_replay import replay_backtest


def candles_from(rows):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [
        {"timestamp": start + timedelta(minutes=i), "open": o, "high": h, "low": l, "close": c}
        for i, (o, h, l, c) in enumerate(rows)
    ]


class BacktestReplayTests(unittest.TestCase):
    def test_otc_enters_next_open_and_settles_expiry_close(self):
        candles = candles_from([
            (100, 101, 99, 100), (100, 101, 99, 100),
            (101, 104, 100, 103), (103, 104, 102, 103),
        ])
        seen_lengths = []

        def signal(prefix):
            seen_lengths.append(len(prefix))
            return {"decision": "SETUP", "direction": "CALL"}

        report = replay_backtest(
            candles, signal_fn=signal, market_type="OTC", instrument="TEST-OTC",
            strategy="TEST", strategy_version="1", regime="TREND", timeframe="1m",
            stake=10, payout_rate=0.8, expiry_bars=1, minimum_history=2,
        )
        self.assertEqual(len(report.trades), 1)
        self.assertEqual(report.trades[0].outcome, "WIN")
        self.assertEqual(report.trades[0].timestamp, candles[2]["timestamp"])
        self.assertEqual(report.trades[0].payout_rate, 0.8)
        self.assertEqual(seen_lengths[0], 2)

    def test_forex_stop_first_when_stop_and_target_hit_same_bar(self):
        candles = candles_from([
            (100, 101, 99, 100), (100, 101, 99, 100),
            (100, 106, 94, 100), (100, 101, 99, 100),
        ])
        report = replay_backtest(
            candles, signal_fn=lambda _: {"decision": "SETUP", "direction": "BUY", "invalidation": 95},
            market_type="FOREX", instrument="EURUSD", strategy="TEST",
            strategy_version="1", regime="TREND", timeframe="15m",
            stake=5, target_r=2, cost_per_trade=0.25, minimum_history=2,
        )
        self.assertEqual(report.trades[0].outcome, "LOSS")
        self.assertEqual(report.trades[0].net_pnl, -5.25)

    def test_forex_target_pnl_deducts_explicit_cost(self):
        candles = candles_from([
            (100, 101, 99, 100), (100, 101, 99, 100),
            (100, 111, 99, 110), (110, 111, 109, 110),
        ])
        report = replay_backtest(
            candles, signal_fn=lambda _: {"decision": "SETUP", "direction": "BUY", "invalidation": 95},
            market_type="FOREX", instrument="EURUSD", strategy="TEST",
            strategy_version="1", regime="TREND", timeframe="15m",
            stake=5, target_r=2, cost_per_trade=0.5, minimum_history=2,
        )
        self.assertEqual(report.trades[0].outcome, "WIN")
        self.assertEqual(report.trades[0].net_pnl, 9.5)

    def test_rejects_nonchronological_candles(self):
        candles = candles_from([(100, 101, 99, 100)] * 3)
        candles[2]["timestamp"] = candles[1]["timestamp"]
        with self.assertRaises(ValueError):
            replay_backtest(
                candles, signal_fn=lambda _: {}, market_type="OTC",
                instrument="TEST", strategy="TEST", strategy_version="1",
                regime="RANGE", timeframe="1m", stake=1,
                payout_rate=0.8, expiry_bars=1, minimum_history=2,
            )


if __name__ == "__main__":
    unittest.main()
