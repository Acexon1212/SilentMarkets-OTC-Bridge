"""Contract checks for the WebSocket API used by the inspected Chipa source.

These tests validate dependency API compatibility only. They don't import Chipa,
open a network connection, or establish that Olymp Trade accepts the protocol.
"""

import inspect
import unittest
import warnings

import websockets
from websockets.exceptions import WebSocketException


class ChipaWebSocketCompatibilityTests(unittest.TestCase):
    def test_expected_websockets_version_is_pinned(self):
        self.assertEqual(websockets.__version__, "13.1")

    def test_legacy_connect_accepts_extra_headers(self):
        parameters = inspect.signature(websockets.connect).parameters
        self.assertIn("extra_headers", parameters)

    def test_legacy_protocol_exposes_closed_property(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            protocol = websockets.WebSocketClientProtocol
        self.assertTrue(hasattr(protocol, "closed"))

    def test_expected_connection_exception_is_available(self):
        self.assertTrue(issubclass(WebSocketException, Exception))


if __name__ == "__main__":
    unittest.main()
