"""Tests for the account-free Chipa normalization boundary."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from silentmarkets_bridge.chipa_adapter import ChipaMarketDataAdapter
from silentmarkets_bridge.models import MarketType
from silentmarkets_bridge.storage import JsonlMarketStore
from silentmarkets_bridge.candle_quality import CandleQualityGate


class ChipaMarketDataAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.adapter = ChipaMarketDataAdapter(JsonlMarketStore(self.root))
        self.timestamp = datetime(2026, 12, 3, tzinfo=timezone.utc)

    def tearDown(self):
        self.temp.cleanup()

    def read_one(self, market_type):
        path = self.root / market_type.value / "records.jsonl"
        return json.loads(path.read_text(encoding="utf-8").splitlines()[0])

    def test_tick_is_written_to_explicit_market_partition(self):
        path = self.adapter.ingest_tick(
            market_type=MarketType.OTC,
            symbol="SYNTHETIC-OTC",
            timestamp=self.timestamp,
            price=1.2345,
        )
        self.assertEqual(path, self.root / "otc" / "records.jsonl")
        record = self.read_one(MarketType.OTC)
        self.assertEqual(record["values"]["kind"], "tick")
        self.assertEqual(record["values"]["price"], 1.2345)

    def test_candle_is_normalized_and_written_to_forex_partition(self):
        self.adapter.ingest_candle(
            market_type=MarketType.FOREX,
            symbol="SYNTHETIC-FX",
            timestamp=self.timestamp,
            open=1.0,
            high=1.4,
            low=0.9,
            close=1.2,
            volume=10,
        )
        record = self.read_one(MarketType.FOREX)
        self.assertEqual(record["values"]["kind"], "candle")
        self.assertEqual(record["values"]["high"], 1.4)
        self.assertEqual(record["values"]["volume"], 10.0)

    def test_invalid_ohlc_is_rejected(self):
        with self.assertRaises(ValueError):
            self.adapter.ingest_candle(
                market_type=MarketType.FOREX,
                symbol="SYNTHETIC-FX",
                timestamp=self.timestamp,
                open=1.0,
                high=0.8,
                low=0.9,
                close=1.1,
            )


    def test_candle_quality_gate_rejects_unfinished_candle_before_storage(self):
        gate = CandleQualityGate()
        with self.assertRaisesRegex(ValueError, "unfinished"):
            self.adapter.ingest_candle(
                market_type=MarketType.FOREX, symbol="EURUSD",
                timestamp=datetime(2026, 12, 3, 10, 5, tzinfo=timezone.utc),
                open=1.0, high=1.2, low=0.9, close=1.1,
                quality_gate=gate, timeframe_seconds=60,
                received_at=datetime(2026, 12, 3, 10, 5, tzinfo=timezone.utc),
            )
        self.assertFalse((self.root / "forex").exists())

    def test_non_finite_tick_is_rejected(self):
        with self.assertRaises(ValueError):
            self.adapter.ingest_tick(
                market_type=MarketType.OTC,
                symbol="SYNTHETIC-OTC",
                timestamp=self.timestamp,
                price=float("nan"),
            )


if __name__ == "__main__":
    unittest.main()
