"""Read-only normalization boundary for future Chipa market-data callbacks.

This module deliberately does not import OlympTradeAPI, open a socket, read
credentials, request account data, or expose trading methods. A future,
separately reviewed transport layer may pass validated market observations
into this boundary.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Mapping

from .models import MarketRecord, MarketType
from .storage import JsonlMarketStore
from .candle_quality import CandleQualityGate


class ChipaMarketDataAdapter:
    """Normalize caller-supplied tick/candle observations into local records.

    The caller must explicitly declare market type and provide a timezone-aware
    timestamp. This class does not establish that a symbol is genuinely OTC or
    Forex, and it does not connect to Chipa or Olymp Trade.
    """

    def __init__(self, store: JsonlMarketStore) -> None:
        if not isinstance(store, JsonlMarketStore):
            raise TypeError("store must be a JsonlMarketStore")
        self._store = store

    @staticmethod
    def _validate_number(name: str, value: Any) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be a finite number")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"{name} must be a finite number")
        return number

    def ingest_tick(
        self,
        *,
        market_type: MarketType,
        symbol: str,
        timestamp: datetime,
        price: float,
    ):
        """Store one normalized tick; no source or market classification is inferred."""
        normalized_price = self._validate_number("price", price)
        record = MarketRecord(
            market_type=market_type,
            symbol=symbol,
            timestamp=timestamp,
            values={"kind": "tick", "price": normalized_price, "source": "chipa_adapter"},
        )
        return self._store.append(record)

    def ingest_candle(
        self,
        *,
        market_type: MarketType,
        symbol: str,
        timestamp: datetime,
        open: float,
        high: float,
        low: float,
        close: float,
        volume: float | None = None,
        quality_gate: CandleQualityGate | None = None,
        timeframe_seconds: int | None = None,
        received_at: datetime | None = None,
    ):
        """Store a normalized candle; optional gate requires open-time semantics."""
        values = {
            "open": self._validate_number("open", open),
            "high": self._validate_number("high", high),
            "low": self._validate_number("low", low),
            "close": self._validate_number("close", close),
        }
        if values["high"] < max(values["open"], values["close"], values["low"]):
            raise ValueError("high must be at least as large as open, low, and close")
        if values["low"] > min(values["open"], values["close"], values["high"]):
            raise ValueError("low must be no greater than open, high, and close")
        if volume is not None:
            values["volume"] = self._validate_number("volume", volume)
            if values["volume"] < 0:
                raise ValueError("volume cannot be negative")
        if quality_gate is not None:
            if timeframe_seconds is None:
                raise ValueError("timeframe_seconds is required when quality_gate is enabled")
            quality_gate.accept(
                market_type=market_type, symbol=symbol, open_time=timestamp,
                timeframe_seconds=timeframe_seconds, open=values["open"],
                high=values["high"], low=values["low"], close=values["close"],
                volume=values.get("volume"), received_at=received_at,
            )
        values.update({"kind": "candle", "source": "chipa_adapter"})
        record = MarketRecord(
            market_type=market_type,
            symbol=symbol,
            timestamp=timestamp,
            values=values,
        )
        return self._store.append(record)
