# Read-only Olymp Trade tick handshake review

## Review target

- Upstream repository: `ChipaDevTeam/OlympTradeAPI`
- Reviewed source revision: `bb509358e318ff5f4a8d7f37a19a7214abc1a427`
- Files reviewed: `olymptrade_ws/api/market.py`, `olymptrade_ws/core/client.py`,
  `olymptrade_ws/core/connection.py`, and `olymptrade_ws/core/protocol.py`.

This is an unofficial client for a private broker protocol. Its behavior may
change without notice, and use may be restricted by broker terms. Source review
is not proof that the protocol is stable or that a live subscription will work.

## What the source indicates

1. The documented getting-started flow calls `client.start()` and then
   `client.market.subscribe_ticks(pair)`. It does not call
   `initialize_session()` in that example.
2. `start()` opens the authenticated WebSocket and starts a receive-processing
   task and a ping task. The ping task sends event 90 periodically.
3. `subscribe_ticks(pair)` sends event 12 followed by event 280. Both calls
   use `requires_response=True`, so the client waits for UUID-matched replies.
4. Incoming event 1 messages are dispatched to callbacks registered with
   `register_callback(1, callback)`, provided they are not consumed as a
   UUID-matched request response.
5. `initialize_session()` is not a harmless market-data helper. It sends
   startup event-98 subscriptions, requests demo and real account information
   with event 1068, and requests account balance with event 1043.

## Safety decision

The proposed read-only sequence, subject to a separately approved live test, is:

1. Create the client with credentials held outside source control and logs.
2. Register an event-1 callback.
3. Call `client.start()`.
4. Call `client.market.subscribe_ticks(pair)`.
5. Verify a fresh event-1 tick for the exact requested pair.
6. Stop the client and record a sanitized test result.

The sequence must **not** call `initialize_session()`, balance APIs,
account-information APIs, profitability APIs, asset-selection APIs, or trade
APIs. No credentials, cookies, raw authenticated frames, or account data may
be written to logs.

## Unverified points and blockers

- No authenticated connection or live subscription has been attempted.
- The upstream source's UUID format is explicitly speculative, so the
  request/response handshake may fail even if the WebSocket connects.
- Event 12/280 response behavior and whether event 1 is emitted without the
  browser startup sequence remain unverified.
- The ping loop sends event 90 automatically after `start()`; this is a
  connection heartbeat, not an account or balance request, but it still needs
  to be observed during a controlled test.
- No reliable instrument metadata source has been established. A symbol name
  alone must never be used to classify OTC versus Forex.
- The upstream connection implementation uses a private access token in the
  WebSocket cookie. Credentials must remain in a secret store and must never
  be requested in chat or exposed in diagnostics.

## Decision

The source supports a **plausible read-only subscription path**, but not a
verified live connection. Keep the current mockable session and offline tests.
Do not enable a live connection until the user explicitly approves a bounded
read-only test and the instrument classification and credential-handling plan
are reviewed. Live trading remains out of scope.

## Local integration added

The branch now includes `ChipaReadOnlyClientSession`. It accepts an already
constructed client and does not create credentials or a connection during
construction. Its explicit `start()` method registers the event-1 callback,
calls the client's `start()`, and subscribes to the requested pair. Its
`stop()` method unregisters the callback and stops the client. Tests use a
fake client to verify the allowed call sequence and failure cleanup.

This wrapper is still an offline-tested integration contract, not a live
connection. The upstream client version must be pinned and reviewed before
any authenticated test. The client start method also launches its periodic
event-90 heartbeat task.
