"""Offline performance ledger and chronological backtesting utilities.

No broker connectivity, account access, or order execution is performed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
from typing import Iterable


OUTCOMES = {"WIN", "LOSS", "VOID", "UNRESOLVED"}
MARKETS = {"OTC", "FOREX"}


@dataclass(frozen=True)
class TradeResult:
    timestamp: datetime
    market_type: str
    instrument: str
    strategy: str
    strategy_version: str
    regime: str
    timeframe: str
    outcome: str
    stake: float
    payout_rate: float | None = None
    net_pnl: float | None = None
    expiry: str | None = None


@dataclass(frozen=True)
class PerformanceReport:
    status: str
    market_type: str
    total_records: int
    wins: int
    losses: int
    voids: int
    unresolved: int
    win_rate: float | None
    net_pnl: float
    expectancy_per_resolved_trade: float | None
    average_win: float | None
    average_loss: float | None
    profit_factor: float | None
    max_drawdown: float
    max_losing_streak: int


def _validate_trade(trade: TradeResult) -> None:
    if trade.market_type not in MARKETS:
        raise ValueError("market_type must be OTC or FOREX")
    if trade.outcome not in OUTCOMES:
        raise ValueError("unsupported outcome")
    if not isinstance(trade.timestamp, datetime) or trade.timestamp.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    for name in ("instrument", "strategy", "strategy_version", "regime", "timeframe"):
        if not getattr(trade, name):
            raise ValueError(f"{name} must be nonempty")
    if isinstance(trade.stake, bool) or not math.isfinite(float(trade.stake)) or trade.stake <= 0:
        raise ValueError("stake must be finite and positive")
    if trade.market_type == "OTC":
        if trade.outcome in {"WIN", "LOSS"}:
            if trade.payout_rate is None or not math.isfinite(float(trade.payout_rate)) or not 0 < trade.payout_rate <= 1:
                raise ValueError("resolved OTC trades require payout_rate in (0, 1]")
            if trade.net_pnl is not None:
                raise ValueError("OTC net_pnl is calculated from stake and payout_rate")
        elif trade.payout_rate is not None or trade.net_pnl is not None:
            raise ValueError("void/unresolved OTC trades must not carry P&L")
    else:
        if trade.outcome in {"WIN", "LOSS"}:
            if trade.net_pnl is None or not math.isfinite(float(trade.net_pnl)):
                raise ValueError("resolved Forex trades require net_pnl after costs")
        elif trade.net_pnl is not None:
            raise ValueError("void/unresolved Forex trades must not carry P&L")


def trade_pnl(trade: TradeResult) -> float | None:
    _validate_trade(trade)
    if trade.outcome in {"VOID", "UNRESOLVED"}:
        return None
    if trade.market_type == "OTC":
        return trade.stake * float(trade.payout_rate) if trade.outcome == "WIN" else -trade.stake
    return float(trade.net_pnl)


def performance_report(
    trades: Iterable[TradeResult],
    market_type: str,
    minimum_sample: int = 30,
) -> PerformanceReport:
    if market_type not in MARKETS:
        raise ValueError("market_type must be OTC or FOREX")
    if isinstance(minimum_sample, bool) or not isinstance(minimum_sample, int) or minimum_sample < 1:
        raise ValueError("minimum_sample must be a positive integer")
    rows = list(trades)
    for row in rows:
        _validate_trade(row)
    # Hard partition: never mix OTC and Forex results.
    rows = sorted((r for r in rows if r.market_type == market_type), key=lambda r: r.timestamp)
    wins = sum(r.outcome == "WIN" for r in rows)
    losses = sum(r.outcome == "LOSS" for r in rows)
    voids = sum(r.outcome == "VOID" for r in rows)
    unresolved = sum(r.outcome == "UNRESOLVED" for r in rows)
    resolved = wins + losses
    pnls = [trade_pnl(r) for r in rows if r.outcome in {"WIN", "LOSS"}]
    net = sum(float(p) for p in pnls)
    win_pnls = [float(p) for r, p in zip([r for r in rows if r.outcome in {"WIN", "LOSS"}], pnls) if r.outcome == "WIN"]
    loss_pnls = [float(p) for r, p in zip([r for r in rows if r.outcome in {"WIN", "LOSS"}], pnls) if r.outcome == "LOSS"]
    gross_profit = sum(p for p in pnls if p > 0)
    gross_loss = -sum(p for p in pnls if p < 0)
    equity = peak = drawdown = 0.0
    losing_streak = max_losing_streak = 0
    for row in rows:
        pnl = trade_pnl(row)
        if pnl is None:
            continue
        equity += pnl
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
        if row.outcome == "LOSS":
            losing_streak += 1
            max_losing_streak = max(max_losing_streak, losing_streak)
        else:
            losing_streak = 0
    return PerformanceReport(
        status="INSUFFICIENT_SAMPLE" if resolved < minimum_sample else "SAMPLE_THRESHOLD_MET",
        market_type=market_type,
        total_records=len(rows), wins=wins, losses=losses, voids=voids,
        unresolved=unresolved,
        win_rate=(wins / resolved) if resolved else None,
        net_pnl=round(net, 8),
        expectancy_per_resolved_trade=(round(net / resolved, 8) if resolved else None),
        average_win=(round(sum(win_pnls) / len(win_pnls), 8) if win_pnls else None),
        average_loss=(round(sum(loss_pnls) / len(loss_pnls), 8) if loss_pnls else None),
        profit_factor=(round(gross_profit / gross_loss, 8) if gross_loss else (math.inf if gross_profit else None)),
        max_drawdown=round(drawdown, 8),
        max_losing_streak=max_losing_streak,
    )


def chronological_split(
    trades: Iterable[TradeResult],
    train_fraction: float = 0.7,
) -> tuple[list[TradeResult], list[TradeResult]]:
    """Split chronologically; never shuffle future observations into training."""
    if isinstance(train_fraction, bool) or not isinstance(train_fraction, (int, float)) or not 0 < train_fraction < 1:
        raise ValueError("train_fraction must be strictly between 0 and 1")
    rows = list(trades)
    for row in rows:
        _validate_trade(row)
    rows.sort(key=lambda r: r.timestamp)
    split_at = int(len(rows) * train_fraction)
    return rows[:split_at], rows[split_at:]


def grouped_performance_reports(
    trades: Iterable[TradeResult],
    market_type: str,
    dimensions: tuple[str, ...] = ("instrument", "strategy", "strategy_version", "regime", "timeframe", "expiry"),
    minimum_sample: int = 30,
) -> dict[tuple[str, ...], PerformanceReport]:
    """Return isolated reports grouped by selected trade dimensions.

    The market partition is mandatory. OTC expiry can be included; Forex expiry
    is normally None. Groups with fewer than minimum_sample resolved trades
    remain visible with INSUFFICIENT_SAMPLE status.
    """
    allowed = {"instrument", "strategy", "strategy_version", "regime", "timeframe", "expiry"}
    if not dimensions or len(set(dimensions)) != len(dimensions):
        raise ValueError("dimensions must be a nonempty tuple without duplicates")
    if any(d not in allowed for d in dimensions):
        raise ValueError("unsupported grouping dimension")
    if market_type not in MARKETS:
        raise ValueError("market_type must be OTC or FOREX")
    rows = list(trades)
    for row in rows:
        _validate_trade(row)
    groups: dict[tuple[str, ...], list[TradeResult]] = {}
    for row in rows:
        if row.market_type != market_type:
            continue
        key = tuple(str(getattr(row, dimension) or "UNSPECIFIED") for dimension in dimensions)
        groups.setdefault(key, []).append(row)
    return {
        key: performance_report(group, market_type, minimum_sample)
        for key, group in sorted(groups.items())
    }


def walk_forward_splits(
    trades: Iterable[TradeResult],
    train_size: int,
    test_size: int,
    step_size: int | None = None,
    gap: int = 0,
) -> list[tuple[list[TradeResult], list[TradeResult]]]:
    """Build expanding-origin chronological folds with an explicit embargo gap.

    Each test fold occurs strictly after its training fold. The gap rows
    immediately before each test fold are excluded from both sets to reduce
    leakage from overlapping trade horizons. Sizes are record counts, not time.
    """
    for name, value in (("train_size", train_size), ("test_size", test_size), ("gap", gap)):
        if isinstance(value, bool) or not isinstance(value, int) or value < (0 if name == "gap" else 1):
            raise ValueError(f"{name} has an invalid value")
    step = test_size if step_size is None else step_size
    if isinstance(step, bool) or not isinstance(step, int) or step < 1:
        raise ValueError("step_size must be a positive integer")
    rows = list(trades)
    for row in rows:
        _validate_trade(row)
    rows.sort(key=lambda r: r.timestamp)
    folds: list[tuple[list[TradeResult], list[TradeResult]]] = []
    test_start = train_size + gap
    while test_start + test_size <= len(rows):
        train_end = test_start - gap
        train = rows[:train_end]
        test = rows[test_start:test_start + test_size]
        folds.append((train, test))
        test_start += step
    return folds
