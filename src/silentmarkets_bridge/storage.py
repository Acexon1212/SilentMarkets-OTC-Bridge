"""Local JSON Lines storage partitioned by explicit market category."""

from __future__ import annotations

import json
from pathlib import Path

from .models import MarketRecord


class JsonlMarketStore:
    """Append records to separate OTC and Forex files.

    This is a local storage primitive only: it does not fetch, verify, or
    manufacture market data.
    """

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def append(self, record: MarketRecord) -> Path:
        """Append one record to its market-specific JSONL file and return path."""
        if not isinstance(record, MarketRecord):
            raise TypeError("record must be a MarketRecord")
        destination = self.root / record.market_type.value / "records.jsonl"
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("a", encoding="utf-8") as output:
            output.write(json.dumps(record.to_dict(), ensure_ascii=False, allow_nan=False))
            output.write("\n")
        return destination
