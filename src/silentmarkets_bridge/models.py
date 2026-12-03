"""Explicit market-data types for the bridge.

Records are supplied by callers; this package does not connect to a broker or
infer whether a symbol is OTC or Forex.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Mapping


class MarketType(str, Enum):
    """The caller-declared market category for a record."""

    OTC = "otc"
    FOREX = "forex"


@dataclass(frozen=True)
class MarketRecord:
    """A caller-provided record with an explicit market category.

    The values mapping must contain JSON-compatible data. No symbol registry
    or market-category inference is performed here.
    """

    market_type: MarketType
    symbol: str
    timestamp: datetime
    values: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.market_type, MarketType):
            raise ValueError("market_type must explicitly be a MarketType value")
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError("symbol must be a non-empty string")
        if not isinstance(self.timestamp, datetime):
            raise ValueError("timestamp must be a datetime")
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware")
        if not isinstance(self.values, Mapping):
            raise ValueError("values must be a mapping")
        try:
            json.dumps(dict(self.values), allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("values must be JSON-compatible and finite") from exc

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready representation, preserving the explicit type."""
        return {
            "market_type": self.market_type.value,
            "symbol": self.symbol.strip(),
            "timestamp": self.timestamp.isoformat(),
            "values": dict(self.values),
        }
