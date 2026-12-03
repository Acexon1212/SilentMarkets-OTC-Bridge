"""Closed-candle quality gate tests."""
import unittest
from datetime import datetime, timedelta, timezone

from silentmarkets_bridge.candle_quality import CandleQualityGate
from silentmarkets_bridge.models import MarketType


class CandleQualityGateTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 3, 10, 5, tzinfo=timezone.utc)
        self.gate = CandleQualityGate(max_closed_age=timedelta(minutes=5))

    def check(self, **overrides):
        args = dict(market_type=MarketType.FOREX, symbol="EURUSD",
                    open_time=datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc),
                    timeframe_seconds=60, open=1.0, high=1.2, low=0.9, close=1.1,
                    received_at=self.now)
        args.update(overrides)
        return self.gate.accept(**args)

    def test_accepts_closed_aligned_candle(self):
        self.assertTrue(self.check())

    def test_rejects_unfinished_candle(self):
        with self.assertRaisesRegex(ValueError, "unfinished"):
            self.check(open_time=datetime(2026, 12, 3, 10, 5, tzinfo=timezone.utc))

    def test_rejects_stale_candle(self):
        with self.assertRaisesRegex(ValueError, "stale"):
            self.check(open_time=datetime(2026, 12, 3, 9, 50, tzinfo=timezone.utc))

    def test_rejects_misaligned_candle(self):
        with self.assertRaisesRegex(ValueError, "aligned"):
            self.check(open_time=datetime(2026, 12, 3, 10, 0, 30, tzinfo=timezone.utc))

    def test_rejects_duplicate_candle(self):
        self.check()
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.check()

    def test_rejects_invalid_ohlc(self):
        with self.assertRaisesRegex(ValueError, "OHLC"):
            self.check(high=0.8)


if __name__ == "__main__":
    unittest.main()
