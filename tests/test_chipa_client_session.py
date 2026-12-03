"""Offline tests for the Chipa read-only client integration."""

import asyncio
import tempfile
import unittest
from pathlib import Path

from silentmarkets_bridge.chipa_client_session import ChipaReadOnlyClientSession
from silentmarkets_bridge.chipa_adapter import ChipaMarketDataAdapter
from silentmarkets_bridge.models import MarketType
from silentmarkets_bridge.storage import JsonlMarketStore


class FakeMarket:
    def __init__(self, calls):
        self.calls = calls

    async def subscribe_ticks(self, pair):
        self.calls.append(("subscribe_ticks", pair))


class FakeClient:
    def __init__(self):
        self.calls = []
        self.callbacks = {}
        self.market = FakeMarket(self.calls)

    def register_callback(self, event, callback):
        self.calls.append(("register_callback", event))
        self.callbacks[event] = callback

    def unregister_callback(self, event, callback):
        self.calls.append(("unregister_callback", event))
        if self.callbacks.get(event) is callback:
            del self.callbacks[event]

    async def start(self):
        self.calls.append(("start",))

    async def stop(self):
        self.calls.append(("stop",))


class ChipaReadOnlyClientSessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.adapter = ChipaMarketDataAdapter(JsonlMarketStore(self.root))

    def tearDown(self):
        self.temp.cleanup()

    def test_start_uses_only_read_only_client_operations(self):
        async def scenario():
            client = FakeClient()
            session = ChipaReadOnlyClientSession(
                client=client,
                adapter=self.adapter,
                market_type=MarketType.FOREX,
                pair="EURUSD",
            )
            await session.start()
            self.assertEqual(
                client.calls,
                [
                    ("register_callback", 1),
                    ("start",),
                    ("subscribe_ticks", "EURUSD"),
                ],
            )
            self.assertNotIn("initialize_session", [call[0] for call in client.calls])
            await session.stop()
            self.assertEqual(client.calls[-2:], [("unregister_callback", 1), ("stop",)])
        asyncio.run(scenario())

    def test_event_one_callback_stores_tick(self):
        async def scenario():
            client = FakeClient()
            session = ChipaReadOnlyClientSession(
                client=client,
                adapter=self.adapter,
                market_type=MarketType.FOREX,
                pair="EURUSD",
            )
            await session.start()
            await client.callbacks[1](
                {"e": 1, "d": [{"p": "EURUSD", "q": 1.08, "t": 1796256000}]}
            )
            self.assertEqual(session.received_events, 1)
            self.assertEqual(session.stored_ticks, 1)
            self.assertEqual(session.rejected_events, 0)
            self.assertTrue((self.root / "forex" / "records.jsonl").exists())
            await session.stop()
        asyncio.run(scenario())

    def test_subscription_failure_unregisters_and_stops_client(self):
        async def scenario():
            client = FakeClient()

            async def fail_subscription(pair):
                raise TimeoutError("subscription response timed out")

            client.market.subscribe_ticks = fail_subscription
            session = ChipaReadOnlyClientSession(
                client=client,
                adapter=self.adapter,
                market_type=MarketType.FOREX,
                pair="EURUSD",
            )
            with self.assertRaises(TimeoutError):
                await session.start()
            self.assertNotIn(1, client.callbacks)
            self.assertEqual(client.calls[-2:], [("unregister_callback", 1), ("stop",)])
        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
