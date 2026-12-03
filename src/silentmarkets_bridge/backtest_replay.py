"""Deterministic historical candle replay; research only, no broker access."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
from typing import Callable, Sequence

from .performance_engine import TradeResult


@dataclass(frozen=True)
class ReplaySummary:
    trades: tuple[TradeResult, ...]
    skipped_overlaps: int
    unresolved_at_end: int


def _validate_candles(candles: Sequence[dict]) -> list[dict]:
    rows = list(candles)
    previous = None
    for row in rows:
        if not isinstance(row, dict) or not all(k in row for k in ("timestamp", "open", "high", "low", "close")):
            raise ValueError("each candle requires timestamp and OHLC")
        ts = row["timestamp"]
        if not isinstance(ts, datetime) or ts.tzinfo is None:
            raise ValueError("candle timestamp must be timezone-aware")
        if previous is not None and ts <= previous:
            raise ValueError("candles must be strictly chronological")
        previous = ts
        vals = [row[k] for k in ("open", "high", "low", "close")]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)) or v <= 0 for v in vals):
            raise ValueError("OHLC prices must be finite and positive")
        o, h, l, c = map(float, vals)
        if h < max(o, l, c) or l > min(o, h, c):
            raise ValueError("inconsistent OHLC")
    return rows


def replay_backtest(
    candles: Sequence[dict],
    *,
    signal_fn: Callable[[Sequence[dict]], object],
    market_type: str,
    instrument: str,
    strategy: str,
    strategy_version: str,
    regime: str,
    timeframe: str,
    stake: float,
    payout_rate: float | None = None,
    expiry_bars: int | None = None,
    target_r: float | None = None,
    cost_per_trade: float = 0.0,
    minimum_history: int = 55,
) -> ReplaySummary:
    """Replay signals on prefixes only, enter at next candle open, never overlap.

    OTC: settle direction against the close of the Nth candle after signal.
    Forex: stake is the cash risk at the invalidation level; target is target_r
    times initial price risk. If stop and target occur in one candle, stop wins
    (conservative ordering). cost_per_trade is an explicit cash deduction.
    """
    rows = _validate_candles(candles)
    if market_type not in ("OTC", "FOREX"):
        raise ValueError("market_type must be OTC or FOREX")
    if not instrument or not strategy or not strategy_version or not regime or not timeframe:
        raise ValueError("trade metadata must be nonempty")
    for name, value in (("stake", stake), ("cost_per_trade", cost_per_trade)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError(f"{name} must be finite")
    if stake <= 0 or cost_per_trade < 0:
        raise ValueError("stake must be positive and costs nonnegative")
    if isinstance(minimum_history, bool) or not isinstance(minimum_history, int) or minimum_history < 1:
        raise ValueError("minimum_history must be positive")
    if market_type == "OTC":
        if payout_rate is None or not math.isfinite(float(payout_rate)) or not 0 < payout_rate <= 1:
            raise ValueError("OTC replay requires payout_rate in (0, 1]")
        if isinstance(expiry_bars, bool) or not isinstance(expiry_bars, int) or expiry_bars < 1:
            raise ValueError("OTC replay requires positive expiry_bars")
        if target_r is not None:
            raise ValueError("target_r is Forex-only")
    else:
        if expiry_bars is not None or payout_rate is not None:
            raise ValueError("OTC payout/expiry settings cannot be used for Forex")
        if target_r is None or not math.isfinite(float(target_r)) or target_r <= 0:
            raise ValueError("Forex replay requires positive target_r")

    results: list[TradeResult] = []
    skipped_overlaps = 0
    next_available = 0
    unresolved = 0
    for signal_index in range(max(0, minimum_history - 1), len(rows) - 1):
        if signal_index < next_available:
            skipped_overlaps += 1
            continue
        prefix = tuple(rows[:signal_index + 1])
        signal = signal_fn(prefix)
        decision = getattr(signal, "decision", None) if not isinstance(signal, dict) else signal.get("decision")
        direction = getattr(signal, "direction", None) if not isinstance(signal, dict) else signal.get("direction")
        invalidation = getattr(signal, "invalidation", None) if not isinstance(signal, dict) else signal.get("invalidation")
        selected_regime = getattr(signal, "regime", regime) if not isinstance(signal, dict) else signal.get("regime", regime)
        selected_strategy = getattr(signal, "selected_strategy", strategy) if not isinstance(signal, dict) else signal.get("selected_strategy", strategy)
        if decision not in ("SETUP", "SIGNAL") or direction not in ("CALL", "PUT", "BUY", "SELL"):
            continue
        long_side = direction in ("CALL", "BUY")
        entry_index = signal_index + 1
        entry = float(rows[entry_index]["open"])
        if market_type == "OTC":
            settlement_index = entry_index + int(expiry_bars) - 1
            if settlement_index >= len(rows):
                unresolved += 1
                results.append(TradeResult(
                    rows[entry_index]["timestamp"], "OTC", instrument, selected_strategy,
                    strategy_version, selected_regime, timeframe, "UNRESOLVED", float(stake),
                    expiry=f"{expiry_bars} bars",
                ))
                next_available = len(rows)
                continue
            close = float(rows[settlement_index]["close"])
            if close == entry:
                outcome, payout = "VOID", None
            else:
                won = close > entry if long_side else close < entry
                outcome, payout = ("WIN", float(payout_rate)) if won else ("LOSS", float(payout_rate))
            results.append(TradeResult(
                rows[entry_index]["timestamp"], "OTC", instrument, selected_strategy,
                strategy_version, selected_regime, timeframe, outcome, float(stake),
                payout_rate=payout, expiry=f"{expiry_bars} bars",
            ))
            next_available = settlement_index + 1
            continue

        if invalidation is None or isinstance(invalidation, bool) or not isinstance(invalidation, (int, float)) or not math.isfinite(float(invalidation)):
            continue
        stop = float(invalidation)
        risk_distance = entry - stop if long_side else stop - entry
        if risk_distance <= 0:
            continue
        target = entry + float(target_r) * risk_distance if long_side else entry - float(target_r) * risk_distance
        outcome = "UNRESOLVED"
        net_pnl = None
        exit_index = len(rows) - 1
        for j in range(entry_index, len(rows)):
            bar = rows[j]
            if long_side:
                hit_stop = float(bar["low"]) <= stop
                hit_target = float(bar["high"]) >= target
            else:
                hit_stop = float(bar["high"]) >= stop
                hit_target = float(bar["low"]) <= target
            if hit_stop:
                outcome = "LOSS"
                net_pnl = -float(stake) - float(cost_per_trade)
                exit_index = j
                break
            if hit_target:
                outcome = "WIN"
                net_pnl = float(stake) * float(target_r) - float(cost_per_trade)
                exit_index = j
                break
        if outcome == "UNRESOLVED":
            unresolved += 1
        results.append(TradeResult(
            rows[entry_index]["timestamp"], "FOREX", instrument, selected_strategy,
            strategy_version, selected_regime, timeframe, outcome, float(stake),
            net_pnl=net_pnl,
        ))
        next_available = exit_index + 1 if outcome != "UNRESOLVED" else len(rows)

    return ReplaySummary(tuple(results), skipped_overlaps, unresolved)
