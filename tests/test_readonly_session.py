"""Offline tests for the read-only tick session; no network is used."""

import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from silentmarkets_bridge.chipa_adapter import ChipaMarketDataAdapter
from silentmarkets_bridge.models import MarketType
from silentmarkets_bridge.readonly_session import ReadOnlyTickSession
from silentmarkets_bridge.storage import JsonlMarketStore


class FakeSocket:
    def __init__(self, messages=(), close_error=None):
        self.messages = list(messages)
        self.closed = False
        self.close_error = close_error

    def __aiter__(self):
        self._iterator = iter(self.messages)
        return self

    async def __anext__(self):
        try:
            return next(self._iterator)
        except StopIteration:
            raise StopAsyncIteration

    async def close(self):
        self.closed = True
        if self.close_error is not None:
            raise self.close_error


class ReadOnlyTickSessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.adapter = ChipaMarketDataAdapter(JsonlMarketStore(self.root))
        self.requests = []

        async def request(event_code, payload):
            self.requests.append((event_code, payload))
            return {"ok": True}

        self.request = request

    def tearDown(self):
        self.temp.cleanup()

    def test_only_tick_subscription_events_are_sent(self):
        async def scenario():
            socket = FakeSocket()
            session = ReadOnlyTickSession(
                websocket=socket, request=self.request, adapter=self.adapter,
                market_type=MarketType.FOREX,
            )
            await session.subscribe_ticks("EURUSD")
            self.assertEqual([event for event, _ in self.requests], [12, 280])
            self.assertEqual(self.requests[0][1], [{"pair": "EURUSD"}])
            await session.stop()
            self.assertTrue(socket.closed)
        asyncio.run(scenario())

    def test_forbidden_outbound_event_is_blocked(self):
        async def scenario():
            session = ReadOnlyTickSession(
                websocket=FakeSocket(), request=self.request, adapter=self.adapter,
                market_type=MarketType.FOREX,
            )
            with self.assertRaises(PermissionError):
                await session._send_allowed(23, {})
            self.assertEqual(self.requests, [])
            await session.stop()
        asyncio.run(scenario())


    def test_receiver_is_cancelled_even_if_socket_close_fails(self):
        async def scenario():
            socket = FakeSocket(close_error=RuntimeError("close failed"))
            session = ReadOnlyTickSession(
                websocket=socket, request=self.request, adapter=self.adapter,
                market_type=MarketType.FOREX,
            )
            task = session.start()
            await asyncio.sleep(0)
            with self.assertRaisesRegex(RuntimeError, "close failed"):
                await session.stop()
            self.assertTrue(task.done())
            self.assertTrue(socket.closed)
        asyncio.run(scenario())

    def test_receives_and_stores_event_one_tick(self):
        async def scenario():
            message = json.dumps({
                "e": 1, "d": [{"p": "EURUSD", "q": 1.0825, "t": 1796256000}]
            })
            socket = FakeSocket([message, json.dumps({"e": 55, "d": []}), "not-json"])
            session = ReadOnlyTickSession(
                websocket=socket, request=self.request, adapter=self.adapter,
                market_type=MarketType.FOREX,
            )
            await session.run()
            self.assertEqual(session.received_messages, 3)
            self.assertEqual(session.stored_ticks, 1)
            self.assertEqual(session.rejected_messages, 1)
            self.assertTrue((self.root / "forex" / "records.jsonl").exists())
            self.assertEqual(self.requests, [])
            await session.stop()
        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
