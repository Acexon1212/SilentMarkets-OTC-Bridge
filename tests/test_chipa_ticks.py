"""Tests for strict parsing of the observed Chipa event-1 tick envelope."""

import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone

from silentmarkets_bridge.chipa_adapter import ChipaMarketDataAdapter
from silentmarkets_bridge.chipa_ticks import ingest_tick_event
from silentmarkets_bridge.models import MarketType
from silentmarkets_bridge.storage import JsonlMarketStore
from silentmarkets_bridge.tick_quality import TickQualityGate


class ChipaTickEventTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.adapter = ChipaMarketDataAdapter(JsonlMarketStore(self.root))

    def tearDown(self):
        self.temp.cleanup()

    def test_ingests_observed_event_shape_using_unix_seconds(self):
        count = ingest_tick_event(
            {"e": 1, "d": [{"p": "EURUSD", "q": 1.0825, "t": 1796256000}]},
            adapter=self.adapter,
            market_type=MarketType.FOREX,
        )
        self.assertEqual(count, 1)
        path = self.root / "forex" / "records.jsonl"
        record = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(record["symbol"], "EURUSD")
        self.assertEqual(record["values"]["price"], 1.0825)
        self.assertEqual(record["timestamp"], "2026-12-03T00:00:00+00:00")


    def test_quality_gate_rejects_duplicate_event_tick(self):
        gate = TickQualityGate()
        message = {"e": 1, "d": [{"p": "EURUSD", "q": 1.0825, "t": 1796291400}]}
        received = datetime(2026, 12, 3, 9, 50, tzinfo=timezone.utc)
        self.assertEqual(
            ingest_tick_event(message, adapter=self.adapter, market_type=MarketType.FOREX,
                              quality_gate=gate, received_at=received),
            1,
        )
        with self.assertRaisesRegex(ValueError, "duplicate"):
            ingest_tick_event(message, adapter=self.adapter, market_type=MarketType.FOREX,
                              quality_gate=gate, received_at=received)

    def test_rejects_wrong_event_code(self):
        with self.assertRaises(ValueError):
            ingest_tick_event(
                {"e": 55, "d": []},
                adapter=self.adapter,
                market_type=MarketType.FOREX,
            )

    def test_rejects_malformed_tick_without_writing(self):
        with self.assertRaises(ValueError):
            ingest_tick_event(
                {"e": 1, "d": [{"p": "EURUSD", "q": float("nan"), "t": 1}]},
                adapter=self.adapter,
                market_type=MarketType.FOREX,
            )
        self.assertFalse((self.root / "forex").exists())

    def test_market_type_must_be_explicit_enum(self):
        with self.assertRaises(ValueError):
            ingest_tick_event(
                {"e": 1, "d": []},
                adapter=self.adapter,
                market_type="forex",
            )


if __name__ == "__main__":
    unittest.main()
