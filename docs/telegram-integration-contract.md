# Telegram integration contract (design only)

## Purpose

Telegram remains the SilentMarkets user interface. This document defines the boundary between a future read-only market-data collector, the analysis engine, and the existing Telegram bot. It does not implement a live connector or modify the bot.

## Data flow

`Olymp Trade read-only market feed -> collector -> validated market records -> SilentMarkets analysis -> existing Telegram bot`

OTC and Forex must remain separate from ingestion through analysis and reporting. A symbol must never be classified as OTC from its name alone.

## Normalized record

The collector may submit only validated market observations:

- `market_type`: exactly `otc` or `forex`
- `symbol`: source-verified instrument identifier
- `timestamp`: timezone-aware UTC timestamp
- `kind`: `tick` or `candle`
- `values`: finite numeric price fields; candles require internally consistent OHLC values

Every record must also include source identity and ingestion time. Reject stale, malformed, non-finite, or unclassified observations. Never mix records across market types.

## Telegram command contract

The existing bot remains the front end. Planned command behavior:

- `/status`: collector and analysis health, selected market mode, last data timestamp
- `/price`: latest validated price for the selected mode and instrument
- `/trend`: analysis summary, timeframe, and data-freshness status
- `/signals`: qualified analysis only; return `NO TRADE` when evidence is insufficient
- `/run`: start monitoring for the explicitly selected mode
- `/stop`: stop monitoring without deleting collected data

Existing commands and dashboard buttons must be preserved. FTT/OTC and Forex remain distinct modes and use their own data, strategies, and output formats.

## Safety constraints

- Analysis and alerts only. No order placement, trade execution, stake sizing, martingale, or balance access.
- Do not call Chipa's `initialize_session()`; the inspected implementation requests demo/real account information and account balance.
- Do not call balance or trade APIs.
- Chipa's client currently constructs balance, market, and trade helper objects together. Object construction is not proof of account access, but the transport still requires an access token in a Cookie header. Treat that token as a secret and never expose it in chat, logs, Telegram messages, source control, or test fixtures.
- The Chipa repository is unofficial and its protocol and market event schemas are not independently verified. A successful socket handshake alone is not proof of valid live market data.
- The inspected candle request contains explicitly unverified payload assumptions. Do not use it for production candles until verified against actual read-only responses.
- No live connector, live source validation, or Telegram deployment is claimed by this document.

## Release gates

Before enabling live collection:

1. Review a narrow read-only transport implementation that does not initialize account state.
2. Test message parsing and subscription behavior with mocked WebSocket fixtures.
3. Confirm exact event payloads and timestamp/price fields from documented or safely obtained read-only market messages.
4. Validate freshness, reconnect limits, duplicate handling, and OTC/Forex separation.
5. Verify live ticks without invoking account or trading operations.
6. Deploy the collector behind a protected HTTPS interface and connect the existing Apps Script bot using server-side secrets.
7. Run end-to-end tests for every Telegram command and existing dashboard button before enabling monitoring.

Until all gates pass, the bot must clearly report that live market data is unavailable rather than fabricate prices or signals.
