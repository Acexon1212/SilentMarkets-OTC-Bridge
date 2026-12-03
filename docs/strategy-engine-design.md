# SilentMarkets strategy engine (design contract)

## Goal

SilentMarkets must support both automatic strategy selection and user-controlled strategy selection. Strategy selection is part of analysis only; this document does not enable trade execution.

## Separate market engines

Keep two independent strategy profiles and performance ledgers:

- **FTT / OTC:** CALL, PUT, or NO TRADE; supported expiry windows are 30s, 1m, 2m, 3m, 5m, 10m, and 15m. OTC data and outcomes must never be mixed with regular Forex data.
- **Forex:** BUY, SELL, or NO TRADE; analyse 15m and 1h entry context with 4h higher-timeframe context.

Do not assume OTC prices or outcomes can be validated by ordinary Forex feeds.

## Strategy library

The initial selectable library should include:

1. Trend Following
2. Support and Resistance
3. RSI Reversal
4. Bollinger Bands
5. MACD Momentum

Each strategy must expose its own explicit entry conditions, invalidation conditions, timeframe requirements, and reasons to abstain. Indicators are evidence, not standalone guarantees. A strategy must return NO TRADE when its required data is stale, incomplete, contradictory, or outside its tested conditions.

## Market-regime awareness

Before selecting a strategy, classify the current market regime using validated candles and features such as trend strength/direction, volatility, range/choppiness, momentum, and volume where the source genuinely supplies it.

The selector may rank strategies by their measured performance in the matching regime, market type, instrument, and timeframe. Example mappings are hypotheses to test, not hard-coded promises:

- Clear directional trend: evaluate Trend Following and MACD Momentum.
- Range-bound conditions: evaluate Support and Resistance and Bollinger Bands.
- Potential momentum exhaustion: evaluate RSI Reversal only with confirmation and strict invalidation.
- Unclear, unstable, or conflicting conditions: NO TRADE.

Regime labels must include an uncertainty/insufficient-data state. Never force a strategy choice just because one is available.

## Performance-based adaptation

Track outcomes separately by market type, instrument, strategy, regime, timeframe, and (for FTT) expiry. Store the signal timestamp, decision inputs, strategy version, entry reference, expiry/exit result, and whether the outcome was a win, loss, or unresolved. Avoid double-counting overlapping or duplicate signals.

Display at least:

- wins, losses, unresolved outcomes, and total resolved sample size;
- win rate with sample size (not win rate alone);
- average return / payout-adjusted expectancy where reliable outcome and payout data exist;
- recent rolling performance and longer-term performance;
- performance by market regime and timeframe;
- drawdown / losing streak diagnostics.

Adaptation safeguards:

- Do not rank or switch strategies using a tiny sample. Configure a minimum resolved sample threshold and show INSUFFICIENT DATA until it is met.
- Use rolling and longer-term windows together so one short winning streak does not dominate.
- Apply a confidence-aware comparison and a cooldown before changing the active strategy.
- Penalize strategies whose performance is unstable or whose sample is weak.
- If no strategy has credible positive evidence after costs/payout, select NO TRADE.
- Never interpret confidence as probability of winning or promise a target win rate.
- Backtests must be out-of-sample / walk-forward, avoid lookahead, enter at the next tradable price, and include realistic payout/settlement assumptions.

## User control

The user must be able to choose:

- AUTO — selector chooses among eligible strategies using regime and validated performance.
- MANUAL — user pins one strategy; the selector must not silently replace it.
- DISABLED — no strategy signals; monitoring/status may continue.

Manual controls must allow the user to choose a strategy independently for FTT/OTC and Forex. A future Telegram interface should expose the current mode, active strategy, available strategies, and a clear confirmation when settings change. The user's manual choice takes precedence over automatic ranking, but hard data-quality and risk gates still apply. The user can return to AUTO at any time.

Suggested future commands/buttons (not implemented here):

- /strategy — show current mode and active strategy
- /strategy auto
- /strategy manual <strategy>
- /strategy list
- /performance — show strategy results with sample sizes and market/regime breakdown

## Auditability and safety

For every signal, record why the strategy was selected, the detected regime, the relevant performance sample, why alternatives were not selected, and why the result was SIGNAL or NO TRADE. Keep a history of manual overrides and strategy changes.

No martingale, stake escalation, or automatic live order placement is part of this strategy engine. Future execution would require a separate design review and explicit approval.

## Implemented selector safeguards (research stage)

The initial selector implementation is in `src/silentmarkets_bridge/strategy_selector.py`.
It requires explicit `OTC` or `FOREX` market classification and supports
`AUTO`, `MANUAL`, and `DISABLED` analysis modes. The initial regime
classifier uses completed candles, EMA/RSI trend context, and a 10-candle
directional-efficiency ratio to label TREND, RANGE, MIXED, or
INSUFFICIENT_DATA.

Additional conservative gates:
- AUTO requires at least two eligible strategy evaluators to agree on direction.
- Conflicting eligible CALL and PUT groups cause NO TRADE.
- Trend-following and MACD are not eligible in RANGE; RSI and Bollinger
  mean-reversion are not eligible in TREND.
- MANUAL evaluates only the pinned strategy; it does not silently run another.
  Manual selection does not bypass data validation or regime eligibility.
- DISABLED always returns NO TRADE.
- The selector records each evaluated strategy's SETUP/NO_TRADE result,
  selected strategy, regime, agreement list, and invalidation reference.

These initial regime thresholds and agreement rules are hypotheses, not
validated trading edges. They must be evaluated separately on clean,
instrument-specific out-of-sample data for OTC and Forex before any live use.


## Signal quality and risk filter (paper-review only)

The first implementation is `src/silentmarkets_bridge/risk_filter.py`.
It runs after strategy selection and before any future execution integration.
It checks:
- the strategy decision is SETUP and direction is valid;
- signal age is within the configured freshness limit;
- 14-period ATR as a percentage of the proposed next tradable entry is
  inside configured volatility bounds;
- invalidation is on the correct side of entry;
- invalidation distance does not exceed the configured percentage cap;
- when a target is explicitly supplied, reward/risk meets the configured
  minimum and the target lies in the signal direction.

The result is only `PAPER_REVIEW_ELIGIBLE` or `REJECT`. It does not approve a
stake, access a balance, calculate a bankroll fraction, connect to a broker,
or place an order. Missing target means reward/risk is not assessed; it is
never silently assumed. OTC fixed-payout contracts require separate payout
and expiry settlement modelling rather than blindly applying a Forex stop/
target ratio.

All thresholds are configurable research hypotheses. Validate them by
instrument and market type using clean out-of-sample data before considering
any live application.


## Offline performance and chronological evaluation engine

The initial `performance_engine.py` module accepts explicit, already-resolved trade records and calculates isolated OTC and Forex reports. It does not create trades, retrieve broker outcomes, or execute orders.

- OTC wins use the supplied payout rate: profit = stake × payout rate; losses = −stake.
- Forex resolved outcomes require caller-supplied net P&L after spread, commission, and slippage. The engine does not invent these costs.
- VOID and UNRESOLVED outcomes remain separately counted and are excluded from win-rate and expectancy denominators.
- Reports include resolved sample size status, win rate, net P&L, expectancy, average win/loss, profit factor, maximum drawdown, and maximum losing streak.
- Results are partitioned by the explicitly requested market type. Future reporting should add filters for instrument, strategy/version, regime, timeframe, and OTC expiry.
- Chronological split sorts records by timestamp and partitions train/test without random shuffling. It is a basic split utility, not yet a full rolling walk-forward runner.
- A sample threshold is a reporting guard, not proof of statistical significance or a profitable edge.
- Entry timing, signal generation, trade horizon, and overlap handling must be supplied by a future backtest harness. This module does not infer historical fills or claim no-lookahead performance by itself.


### Grouped reporting and walk-forward folds

The performance module now also exposes:
- `grouped_performance_reports()` to produce separate reports by instrument,
  strategy/version, regime, timeframe, and OTC expiry. The caller chooses
  dimensions; OTC and Forex remain hard-partitioned. Small groups remain visible
  but are marked INSUFFICIENT_SAMPLE.
- `walk_forward_splits()` to create chronological expanding-origin train/test
  folds with a configurable record-count embargo gap. The gap is excluded from
  both training and testing for each fold.

These are evaluation primitives, not a complete backtest runner. The embargo
must be set based on the longest trade horizon / label overlap in the dataset.
The functions do not generate signals, simulate fills, or settle historical
contracts. Results remain dependent on the quality and provenance of supplied
trade records.


### Initial historical candle replay harness

`src/silentmarkets_bridge/backtest_replay.py` adds a deterministic offline
replay harness:
- The signal callback receives only candles completed up to the current
  decision candle; it cannot see later candles through the supplied argument.
- Entries are modelled at the following candle's open, not the signal candle's
  close.
- OTC contracts settle against the close of the configured expiry candle using
  an explicit payout rate. Exact ties are VOID; unavailable expiry history is
  UNRESOLVED.
- Forex uses the supplied invalidation level and a configured target in R
  multiples. Stop is assumed first if stop and target are both touched in the
  same OHLC candle, a conservative bar-data assumption.
- Forex costs are explicit cash deductions per trade; the engine does not
  estimate spread, commission, or slippage from missing data.
- New entries are blocked while a simulated trade remains open.

Limitations: OHLC bars cannot reveal the true intrabar path or quote-level
fills. Forex stop/target ordering is therefore conservative but still
approximate. OTC payout must be supplied as historically observed data, not
today's payout copied backward. The caller must supply a signal function that
uses only closed candles and correct market-specific strategy rules. This is
a research simulator, not broker execution and not evidence of profitability.


## Strategy comparison (research-only)
- Compare strategies only within the same market, instrument, regime, timeframe, and expiry cohort.
- OTC and Forex remain strictly partitioned.
- A strategy is labelled EDGE_CANDIDATE only when the resolved sample threshold is met and observed expectancy is positive; otherwise it is NO_POSITIVE_EDGE or INSUFFICIENT_SAMPLE.
- The comparison utility does not select or activate a strategy. Positive historical expectancy is a candidate for further out-of-sample review, not proof of predictive edge.
- Compare versions separately. Do not combine results across different instruments, regimes, timeframes, or OTC expiries.
