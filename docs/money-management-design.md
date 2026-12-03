# SilentMarkets trading techniques and money-management library

## Purpose and separation of concerns

This library governs stake sizing and exposure only. It must never choose CALL/PUT or BUY/SELL, alter a signal's direction, or make a weak signal stronger. Signal analysis and money management are separate components.

Every decision should be explainable as:

- Analysis strategy: e.g. Support and Resistance
- Market/regime: e.g. OTC range-bound
- Signal: CALL, PUT, BUY, SELL, or NO TRADE
- Money-management method: e.g. Fixed Stake
- Risk-gate result: approved, reduced, or rejected

A valid signal can still be rejected by risk controls. A staking progression cannot create a trading edge or increase the underlying probability of a win.

## Technique catalogue

### Conservative baseline methods

1. **Fixed Stake** — use the same pre-set stake for each eligible trade. Simple to audit; it does not eliminate the risk of repeated losses.
2. **Percentage Risk** — size each position using a configured fraction of a defined bankroll and a valid loss estimate. For fixed-payout products, calculate the amount at risk from the stake and payout terms rather than assuming a Forex-style stop distance.

### Positive-progression methods

3. **Anti-Martingale** — increase stake after wins and reduce/reset after losses, subject to a hard cap.
4. **Paroli** — a limited positive progression after consecutive wins, with a predefined reset point and maximum progression length.
5. **Compounding** — periodically recalculate stake from a portion of realised gains; never compound unrealised gains or bypass stake caps.

These methods still increase exposure and must be evaluated against fixed-stake baselines.

### High-risk / research-only methods

6. **Martingale** — increase stake after losses to attempt to recover prior losses. This can escalate exposure rapidly and does not improve signal quality. Simulation-only by default.
7. **Fibonacci Progression** — change stake according to a Fibonacci sequence after outcomes. Loss sequences can still create large cumulative exposure. Simulation-only by default.
8. **D'Alembert** — increment stake after losses and decrement after wins according to a configured unit. It does not remove the risk of long losing sequences. Simulation-only by default.
9. **Recovery Trading** — size a later trade with the intention of recovering previous losses. Treat as a high-risk progression, not a separate source of edge. Simulation-only by default.
10. **Soros-style progression** — the term is used inconsistently across trading communities. Do not implement until the exact stake formula, reset rule, and exposure calculation are explicitly defined and tested. Do not assume it is equivalent to another named progression.

The catalogue is educational and does not endorse any progression as profitable.

## Modes and user controls

The money-management component should support:

- **AUTO recommendation:** recommend an eligible method based on validated risk constraints and evidence from simulation; never silently enable a high-risk progression.
- **MANUAL selection:** user chooses an available method separately for FTT/OTC and Forex.
- **DISABLED:** do not issue trade-size approvals; signals may still be shown as analysis-only if the user has enabled monitoring.

The user should be able to set a maximum stake, maximum exposure per instrument, daily loss limit, maximum consecutive losses, and a stop/pause switch. Changes must be recorded in an audit log. A manual choice cannot override hard safety limits.

## Mandatory risk gates

Before approving any stake:

1. Confirm market type, instrument, account mode, and product payout/contract terms from a trusted source.
2. Confirm the bankroll value and currency are explicitly configured by the user; do not infer or fetch account balance.
3. Validate the stake against minimum/maximum limits and available risk budget.
4. Check daily loss, cumulative exposure, and consecutive-loss stops.
5. Reject stale, incomplete, or inconsistent market/outcome data.
6. If payout, loss amount, or contract settlement is unknown, return **INSUFFICIENT DATA — NO STAKE APPROVAL**.
7. Never increase stake automatically to recover losses.
8. Never bypass a stop because a signal has a high confidence score.

Default posture: fixed stake or percentage-risk simulation, conservative caps, and no automatic stake escalation. The initial implementation must not read account balances or place orders.

## Evaluation and reporting

Compare each method against a fixed-stake baseline using identical signals and entry/exit assumptions. Keep separate ledgers for FTT/OTC and Forex, and segment results by instrument, strategy, regime, timeframe, and FTT expiry.

Report:

- starting and ending simulated bankroll;
- wins, losses, unresolved outcomes, and resolved sample size;
- total stake and maximum stake;
- net profit/loss and payout-adjusted expectancy where reliable;
- maximum drawdown, worst losing streak, and peak exposure;
- number of risk-limit rejections;
- results by method and market segment.

Use walk-forward / out-of-sample evaluation, no lookahead, next-tradable-price entries, and realistic payout/settlement assumptions. Include fees and payout changes where applicable. Do not compare methods on different signal sets without clearly labeling the difference. Small samples must be marked **INSUFFICIENT DATA**.

## Rollout restrictions

- Start with offline historical simulation, then demo/paper testing.
- Martingale, Fibonacci, D'Alembert, and recovery progressions remain simulation-only unless a separate safety review and explicit user approval authorizes a narrowly defined change.
- No live stake escalation is enabled by this document.
- No live order placement, account/balance access, or withdrawals are authorized.
- Any future live execution requires separate explicit approval of account type, instrument allowlist, stake limits, daily loss cap, stop switch, and audit logging.


## Initial implementation contract

The first offline module, `money_management.py`, accepts an explicit per-market configuration and caller-supplied paper-ledger state. It returns a proposed stake or a rejection; it does not fetch balances, infer account equity, query broker payouts, or place orders.

- Fixed Stake and Percentage Risk can return `PAPER_REVIEW_ELIGIBLE` only after all supplied hard limits pass.
- Anti-Martingale, Paroli, and Compounding return `SIMULATION_ONLY`; their progression calculations are bounded by stake and exposure caps.
- Martingale, Fibonacci, D'Alembert, and Recovery return `SIMULATION_ONLY` without an execution-eligible stake proposal.
- OTC and Forex must use separate configuration and ledger instances.
- A caller must provide a manually configured bankroll and current paper-ledger values. Missing or invalid inputs fail closed.
- `PAPER_REVIEW_ELIGIBLE` is not an order instruction or authorization for live trading.


## User-adjustable stake settings

The money-management API exposes `update_stake_settings()` so a user-facing settings layer can change fixed stake, percentage risk, maximum stake, per-instrument exposure, and daily loss limit. Each update returns a validated configuration; it does not silently persist or transmit settings. The application layer must save OTC and Forex configurations separately and show the active values back to the user before monitoring begins. Fixed stake cannot exceed the configured maximum stake, and maximum stake cannot exceed the instrument exposure cap.

The current Python module is the calculation/configuration layer. A Telegram `/stake` command and dashboard Settings controls still need to be wired to a persistent settings store; do not describe the amounts as changeable from Telegram until that integration is complete.


## Currency and account-mode preferences

Stake configurations support USD and NGN. Each market configuration has one selected currency; OTC and Forex can use different currencies. Amounts are never silently converted. Any future conversion display must use an explicitly sourced exchange rate and retain the original amount/currency.

Each configuration also stores an account-mode preference: DEMO or LIVE. In the current implementation, LIVE is deliberately locked: selecting it returns `LIVE_DISABLED` with no stake proposal. This is only a preference field, not a broker account switch, account verification, or authorization to place real orders. The current project has no broker account connection or order execution. A genuine demo/live account selector and any live execution require a separate reviewed integration and explicit approval; no live trading is enabled by this change.
