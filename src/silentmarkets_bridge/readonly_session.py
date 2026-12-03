"""Mockable, read-only tick session for a pre-connected Chipa websocket.

This module deliberately does not create a socket, read credentials, initialize
an account, request balances, or expose trade operations. The caller injects a
pre-connected websocket and a request function so protocol behavior can be
tested with fakes before any live connection is attempted.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from .chipa_adapter import ChipaMarketDataAdapter
from .chipa_ticks import ingest_tick_event
from .models import MarketType


ALLOWED_OUTBOUND_EVENTS = frozenset({12, 280})


class AsyncWebSocket(Protocol):
    def __aiter__(self): ...
    async def close(self) -> None: ...


RequestFunction = Callable[[int, Any], Awaitable[Any]]


class ReadOnlyTickSession:
    """Consume tick events and permit only the two observed tick subscriptions.

    The request callable is injected because the upstream request/UUID response
    handshake has not yet been independently verified. No connection setup or
    account/session initialization is performed here.
    """

    def __init__(
        self,
        *,
        websocket: AsyncWebSocket,
        request: RequestFunction,
        adapter: ChipaMarketDataAdapter,
        market_type: MarketType,
    ) -> None:
        if not isinstance(market_type, MarketType):
            raise ValueError("market_type must be explicitly supplied")
        self._websocket = websocket
        self._request = request
        self._adapter = adapter
        self._market_type = market_type
        self._stopped = False
        self._receiver_task: asyncio.Task | None = None
        self.received_messages = 0
        self.stored_ticks = 0
        self.rejected_messages = 0

    async def _send_allowed(self, event_code: int, payload: Any) -> Any:
        if event_code not in ALLOWED_OUTBOUND_EVENTS:
            raise PermissionError(f"outbound event {event_code} is not permitted")
        if self._stopped:
            raise RuntimeError("session is stopped")
        return await self._request(event_code, payload)

    async def subscribe_ticks(self, pair: str) -> None:
        """Subscribe using only observed tick events 12 and 280."""
        if not isinstance(pair, str) or not pair.strip():
            raise ValueError("pair must be a non-empty string")
        payload = [{"pair": pair.strip()}]
        await self._send_allowed(12, payload)
        await self._send_allowed(280, payload)

    async def run(self) -> None:
        """Receive until the websocket closes; malformed messages are rejected."""
        if self._stopped:
            raise RuntimeError("session is stopped")
        async for raw in self._websocket:
            if self._stopped:
                break
            self.received_messages += 1
            try:
                message = json.loads(raw) if isinstance(raw, (str, bytes, bytearray)) else raw
                if not isinstance(message, dict) or message.get("e") != 1:
                    continue
                self.stored_ticks += ingest_tick_event(
                    message,
                    adapter=self._adapter,
                    market_type=self._market_type,
                )
            except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
                self.rejected_messages += 1

    def start(self) -> asyncio.Task:
        """Start the receive loop once and return its task."""
        if self._receiver_task is not None:
            raise RuntimeError("receiver is already running")
        if self._stopped:
            raise RuntimeError("session is stopped")
        self._receiver_task = asyncio.create_task(self.run())
        return self._receiver_task

    async def stop(self) -> None:
        """Stop receiving and close the injected websocket safely."""
        if self._stopped:
            return
        self._stopped = True
        # Always cancel/await the receiver even if websocket.close() raises.
        try:
            await self._websocket.close()
        finally:
            task = self._receiver_task
            if task is not None and task is not asyncio.current_task():
                if not task.done():
                    task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
