"""Explicit opt-in bridge from the reviewed Chipa client to local tick storage.

This wrapper does not construct a client or read credentials. Calling start()
is the only operation that asks the injected client to connect. The wrapper
uses only client.start(), event-1 callback registration, tick subscription,
callback removal, and client.stop(). It never initializes an account.
"""

from __future__ import annotations

from typing import Any

from .chipa_adapter import ChipaMarketDataAdapter
from .chipa_ticks import ingest_tick_event
from .models import MarketType


class ChipaReadOnlyClientSession:
    """Thin, mockable integration for a preconfigured Chipa client instance."""

    def __init__(
        self,
        *,
        client: Any,
        adapter: ChipaMarketDataAdapter,
        market_type: MarketType,
        pair: str,
    ) -> None:
        if not isinstance(market_type, MarketType):
            raise ValueError("market_type must be explicitly supplied")
        if not isinstance(pair, str) or not pair.strip():
            raise ValueError("pair must be a non-empty string")
        self._client = client
        self._adapter = adapter
        self._market_type = market_type
        self._pair = pair.strip()
        self._started = False
        self._tick_callback = self._on_tick
        self.received_events = 0
        self.stored_ticks = 0
        self.rejected_events = 0

    async def _on_tick(self, message: dict[str, Any]) -> None:
        self.received_events += 1
        try:
            self.stored_ticks += ingest_tick_event(
                message,
                adapter=self._adapter,
                market_type=self._market_type,
            )
        except (ValueError, TypeError, OverflowError):
            self.rejected_events += 1

    async def start(self) -> None:
        """Connect and subscribe to one pair; never initialize account state."""
        if self._started:
            raise RuntimeError("session is already started")

        self._client.register_callback(1, self._tick_callback)
        try:
            await self._client.start()
            await self._client.market.subscribe_ticks(self._pair)
            self._started = True
        except Exception:
            self._client.unregister_callback(1, self._tick_callback)
            try:
                await self._client.stop()
            except Exception:
                pass
            raise

    async def stop(self) -> None:
        """Unregister the tick callback and stop the injected client."""
        if not self._started:
            return
        self._started = False
        self._client.unregister_callback(1, self._on_tick)
        await self._client.stop()
