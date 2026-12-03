"""Strict parser for Chipa's observed event-1 tick envelope.

The upstream example uses message["d"] entries with keys p (pair), q
(price), and t (Unix seconds). This parser does not open a socket, initialize
an account, or invoke any trade API. Market classification remains explicit.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Mapping

from .chipa_adapter import ChipaMarketDataAdapter
from .models import MarketType
from .tick_quality import TickQualityGate


TICK_EVENT_CODE = 1


def ingest_tick_event(
    message: Mapping[str, Any],
    *,
    adapter: ChipaMarketDataAdapter,
    market_type: MarketType,
    quality_gate: TickQualityGate | None = None,
    received_at: datetime | None = None,
) -> int:
    """Validate and store ticks from one observed event-1 message.

    Returns the number of records stored. Unknown/malformed envelopes are
    rejected rather than guessed. The caller must classify the instrument
    using a separately verified source.
    """
    if not isinstance(message, Mapping):
        raise ValueError("message must be a mapping")
    if message.get("e") != TICK_EVENT_CODE:
        raise ValueError("message is not a tick update (event 1)")
    if not isinstance(market_type, MarketType):
        raise ValueError("market_type must be explicitly supplied")

    ticks = message.get("d")
    if not isinstance(ticks, list):
        raise ValueError("tick event data must be a list")

    stored = 0
    for index, tick in enumerate(ticks):
        if not isinstance(tick, Mapping):
            raise ValueError(f"tick {index} must be a mapping")
        symbol = tick.get("p")
        price = tick.get("q")
        timestamp = tick.get("t")

        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError(f"tick {index} has no valid pair field 'p'")
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            raise ValueError(f"tick {index} has no numeric price field 'q'")
        if not math.isfinite(float(price)) or float(price) <= 0:
            raise ValueError(f"tick {index} price must be finite and positive")
        if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)):
            raise ValueError(f"tick {index} has no numeric timestamp field 't'")
        if not math.isfinite(float(timestamp)):
            raise ValueError(f"tick {index} timestamp must be finite")

        # The upstream utility converts this field as Unix seconds (not ms).
        try:
            observed_at = datetime.fromtimestamp(float(timestamp), tz=timezone.utc)
        except (OverflowError, OSError, ValueError) as exc:
            raise ValueError(f"tick {index} timestamp is out of range") from exc

        if quality_gate is not None:
            quality_gate.accept(
                market_type=market_type,
                symbol=symbol,
                timestamp=observed_at,
                price=float(price),
                received_at=received_at,
            )

        adapter.ingest_tick(
            market_type=market_type,
            symbol=symbol,
            timestamp=observed_at,
            price=float(price),
        )
        stored += 1

    return stored
