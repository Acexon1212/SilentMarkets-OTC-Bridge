import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from silentmarkets_bridge import JsonlMarketStore, MarketRecord, MarketType


class MarketRecordTests(unittest.TestCase):
    def test_requires_explicit_market_type(self):
        with self.assertRaisesRegex(ValueError, "market_type"):
            MarketRecord("otc", "caller-supplied", datetime.now(timezone.utc), {})

    def test_requires_nonempty_symbol_and_aware_timestamp(self):
        with self.assertRaisesRegex(ValueError, "symbol"):
            MarketRecord(MarketType.OTC, "  ", datetime.now(timezone.utc), {})
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            MarketRecord(MarketType.FOREX, "caller-supplied", datetime(2026, 1, 1), {})

    def test_rejects_non_json_and_nonfinite_values(self):
        for values in ({"bad": object()}, {"bad": float("nan")}):
            with self.subTest(values=values), self.assertRaisesRegex(ValueError, "JSON-compatible"):
                MarketRecord(MarketType.OTC, "caller-supplied", datetime.now(timezone.utc), values)

    def test_serialization_keeps_explicit_category_and_timestamp(self):
        record = MarketRecord(
            MarketType.OTC,
            "caller-supplied",
            datetime(2026, 1, 1, tzinfo=timezone.utc),
            {"sample": True},
        )
        self.assertEqual(
            record.to_dict(),
            {
                "market_type": "otc",
                "symbol": "caller-supplied",
                "timestamp": "2026-01-01T00:00:00+00:00",
                "values": {"sample": True},
            },
        )


class JsonlMarketStoreTests(unittest.TestCase):
    def test_otc_and_forex_records_are_written_to_separate_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = JsonlMarketStore(temp_dir)
            timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
            otc_path = store.append(
                MarketRecord(MarketType.OTC, "fixture-otc", timestamp, {"test_fixture": True})
            )
            forex_path = store.append(
                MarketRecord(MarketType.FOREX, "fixture-forex", timestamp, {"test_fixture": True})
            )

            self.assertEqual(otc_path, Path(temp_dir) / "otc" / "records.jsonl")
            self.assertEqual(forex_path, Path(temp_dir) / "forex" / "records.jsonl")
            self.assertNotEqual(otc_path, forex_path)
            otc_row = json.loads(otc_path.read_text(encoding="utf-8"))
            forex_row = json.loads(forex_path.read_text(encoding="utf-8"))
            self.assertEqual(otc_row["market_type"], "otc")
            self.assertEqual(forex_row["market_type"], "forex")
            self.assertTrue(otc_row["values"]["test_fixture"])
            self.assertTrue(forex_row["values"]["test_fixture"])

    def test_rejects_non_record(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaises(TypeError):
                JsonlMarketStore(temp_dir).append({})


if __name__ == "__main__":
    unittest.main()
