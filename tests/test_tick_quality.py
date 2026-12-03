"""Tests for freshness, future timestamps, duplicate suppression and partition isolation."""
import unittest
from datetime import datetime, timedelta, timezone

from silentmarkets_bridge.models import MarketType
from silentmarkets_bridge.tick_quality import TickQualityGate


class TickQualityGateTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 3, 9, 50, tzinfo=timezone.utc)
        self.gate = TickQualityGate(max_age=timedelta(seconds=10))

    def check(self, **overrides):
        args = dict(
            market_type=MarketType.FOREX,
            symbol="EURUSD",
            timestamp=self.now - timedelta(seconds=1),
            price=1.0825,
            received_at=self.now,
        )
        args.update(overrides)
        return self.gate.accept(**args)

    def test_accepts_fresh_tick(self):
        self.assertTrue(self.check())

    def test_rejects_stale_tick(self):
        with self.assertRaisesRegex(ValueError, "stale"):
            self.check(timestamp=self.now - timedelta(seconds=11))

    def test_rejects_future_tick(self):
        with self.assertRaisesRegex(ValueError, "future"):
            self.check(timestamp=self.now + timedelta(seconds=3))

    def test_rejects_exact_duplicate(self):
        self.check()
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.check()

    def test_market_partition_is_part_of_duplicate_key(self):
        self.check()
        self.assertTrue(self.check(market_type=MarketType.OTC))

    def test_bounded_duplicate_memory(self):
        gate = TickQualityGate(duplicate_capacity=1)
        gate.accept(market_type=MarketType.FOREX, symbol="EURUSD",
                    timestamp=self.now, price=1.0, received_at=self.now)
        gate.accept(market_type=MarketType.FOREX, symbol="GBPUSD",
                    timestamp=self.now, price=1.0, received_at=self.now)
        self.assertTrue(gate.accept(market_type=MarketType.FOREX, symbol="EURUSD",
                                    timestamp=self.now, price=1.0, received_at=self.now))


if __name__ == "__main__":
    unittest.main()
