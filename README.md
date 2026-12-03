# SilentMarkets OTC Bridge

A small, account-free Python foundation for handling caller-provided market records while keeping OTC and regular Forex data in separate storage paths.

**This project does not connect to Olymp Trade, verify OTC availability, collect live data, or place trades.** The new Chipa-named adapter is only a local normalization boundary; it is not a live Chipa connector.

## Status and safety

- The implemented behavior is explicit record validation, local JSON Lines storage, and a read-only normalization boundary for caller-supplied tick/candle observations.
- Market category must be supplied explicitly as MarketType.OTC or MarketType.FOREX. The package does not infer a category from symbol names or provide a symbol list.
- No broker endpoints, credentials, passwords, access tokens, network clients, or trade execution are part of this project.
- PREFLIGHT_OK means the local Python package structure is importable; it is not evidence of broker connectivity or valid market data.
- All sample records in tests are synthetic fixtures, not market observations.

The unofficial ChipaDevTeam/OlympTradeAPI source was reviewed, but its runtime package is not installed or invoked. Its candle request/response details and live tick flow remain unverified for this project. The adapter accepts already-normalized observations only; it does not import the client, open a WebSocket, request account/balance data, or expose trading methods. No account or live connection was used. A separate CI-only compatibility pin (`requirements/chipa-compat.txt`) selects `websockets==13.1`, because the inspected Chipa source calls the legacy `extra_headers` argument and accesses the legacy protocol's `closed` property. A contract test checks those expected APIs. This pin does not install Chipa or make the transport live-ready.

## Requirements and setup

- Python 3.10 or newer.
- No runtime dependencies.

Create and activate a virtual environment, then install and test the package:

    python -m venv .venv
    python -m pip install -e .
    python preflight.py
    python -m unittest discover -s tests -v

Preflight prints a JSON report. It exits nonzero when the interpreter, project files, or installed-package check fails. It performs no network requests.

## Basic use

Callers must supply records and explicitly classify them. This example demonstrates the interface only; it does not contain real market data:

    from datetime import datetime, timezone
    from silentmarkets_bridge import JsonlMarketStore, MarketRecord, MarketType

    record = MarketRecord(
        market_type=MarketType.OTC,  # Caller declaration; not verified by the package
        symbol="your-verified-symbol",
        timestamp=datetime.now(timezone.utc),
        values={"example_field": "replace-with-validated-data"},
    )
    path = JsonlMarketStore("data").append(record)
    print(path)  # data/otc/records.jsonl

Forex records are written to data/forex/records.jsonl. Do not classify a symbol as OTC based on its spelling; only use a category after checking a trustworthy source. Keep credentials and unrelated sensitive data out of record values and logs.

## Project layout

    src/silentmarkets_bridge/  Record model, category-separated storage, and read-only normalization boundary
    tests/                     Account-free unittest suite using synthetic fixtures
    .github/workflows/         CI install, preflight, and test workflow
    preflight.py               Local, non-network environment/project checks
    pyproject.toml             Installable project metadata (no runtime dependencies)

## CI and test coverage

GitHub Actions installs the package and the isolated WebSocket compatibility pin, runs preflight, and runs the unittest suite on pull requests, pushes to main, and manual dispatch. Tests cover explicit categories, timestamp and payload validation, separate OTC/Forex output files, preflight's truthful status, and the specific WebSocket API signatures expected by the inspected Chipa code. The compatibility test does not open a socket or validate broker protocol behavior. No tests require an Olymp Trade account or contact a broker.

## Not implemented yet

A verified transport integration, live collector, Chipa-specific payload parser, scheduling, retention policy, and end-to-end data verification remain out of scope until the source protocol and OTC classification can be established safely. This project intentionally has no trading functionality.
