"""Like-for-like strategy comparison; research only, never an automatic selector."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .performance_engine import (
    MARKETS,
    PerformanceReport,
    TradeResult,
    _validate_trade,
    performance_report,
)


@dataclass(frozen=True)
class StrategyComparisonRow:
    strategy: str
    strategy_version: str
    report: PerformanceReport
    assessment: str


def compare_strategies(
    trades: Iterable[TradeResult],
    market_type: str,
    minimum_sample: int = 30,
) -> dict[tuple[str, str, str, str, str], tuple[StrategyComparisonRow, ...]]:
    """Compare strategies only inside identical market/instrument/regime/timeframe/expiry cohorts.

    The market is a hard partition. No winner is selected: a strategy is merely
    labelled EDGE_CANDIDATE when its resolved sample threshold is met and its
    observed expectancy is positive. This is descriptive, not proof of an edge.
    """
    if market_type not in MARKETS:
        raise ValueError("market_type must be OTC or FOREX")
    if isinstance(minimum_sample, bool) or not isinstance(minimum_sample, int) or minimum_sample < 1:
        raise ValueError("minimum_sample must be a positive integer")

    rows = list(trades)
    for row in rows:
        _validate_trade(row)

    cohorts: dict[tuple[str, str, str, str, str], dict[tuple[str, str], list[TradeResult]]] = {}
    for row in rows:
        if row.market_type != market_type:
            continue
        cohort = (row.instrument, row.regime, row.timeframe, row.expiry or "NONE", row.market_type)
        strategy_key = (row.strategy, row.strategy_version)
        cohorts.setdefault(cohort, {}).setdefault(strategy_key, []).append(row)

    result: dict[tuple[str, str, str, str, str], tuple[StrategyComparisonRow, ...]] = {}
    for cohort, strategies in sorted(cohorts.items()):
        comparisons = []
        for (strategy, version), strategy_trades in sorted(strategies.items()):
            report = performance_report(strategy_trades, market_type, minimum_sample)
            if report.status == "INSUFFICIENT_SAMPLE":
                assessment = "INSUFFICIENT_SAMPLE"
            elif report.expectancy_per_resolved_trade is not None and report.expectancy_per_resolved_trade > 0:
                assessment = "EDGE_CANDIDATE"
            else:
                assessment = "NO_POSITIVE_EDGE"
            comparisons.append(StrategyComparisonRow(strategy, version, report, assessment))
        result[cohort] = tuple(comparisons)
    return result
