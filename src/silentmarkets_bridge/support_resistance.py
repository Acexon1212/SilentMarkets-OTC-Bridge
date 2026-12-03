"""Support/resistance breakout-retest evaluator using completed candles only.

Levels are formed from confirmed historical swing points. The final two
candles are reserved for breakout and retest confirmation, preventing those
candles from defining the level they are supposed to break.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence


@dataclass(frozen=True)
class SupportResistanceResult:
    decision: str
    direction: str | None
    level: float | None
    entry_reference: str | None
    invalidation: float | None
    touches: int
    reason: str


def _validate(candles: Sequence[dict[str, float]]) -> list[dict[str, float]]:
    data = list(candles)
    for candle in data:
        if not isinstance(candle, dict) or not all(k in candle for k in ("open", "high", "low", "close")):
            raise ValueError("each candle must contain open, high, low and close")
        values = [candle[k] for k in ("open", "high", "low", "close")]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
            raise ValueError("OHLC values must be numeric")
        o, h, l, c = map(float, values)
        if not all(math.isfinite(v) and v > 0 for v in (o, h, l, c)):
            raise ValueError("OHLC values must be finite and positive")
        if h < max(o, l, c) or l > min(o, h, c):
            raise ValueError("inconsistent OHLC values")
    return data


def _clusters(values: list[float], tolerance: float, minimum_touches: int) -> list[tuple[float, int]]:
    groups: list[list[float]] = []
    for value in sorted(values):
        for group in groups:
            centre = sum(group) / len(group)
            if abs(value - centre) / centre <= tolerance:
                group.append(value)
                break
        else:
            groups.append([value])
    return [(sum(group) / len(group), len(group))
            for group in groups if len(group) >= minimum_touches]


def _pivot_levels(candles: list[dict[str, float]], side: str, left: int, right: int,
                  tolerance: float, minimum_touches: int) -> list[tuple[float, int]]:
    key = "high" if side == "resistance" else "low"
    pivots: list[float] = []
    for i in range(left, len(candles) - right):
        value = float(candles[i][key])
        neighbours = [float(candles[j][key])
                      for j in range(i - left, i + right + 1) if j != i]
        if side == "resistance" and all(value > other for other in neighbours):
            pivots.append(value)
        elif side == "support" and all(value < other for other in neighbours):
            pivots.append(value)
    return _clusters(pivots, tolerance, minimum_touches)


def evaluate_support_resistance(
    candles: Sequence[dict[str, float]],
    *,
    minimum_candles: int = 20,
    pivot_left: int = 2,
    pivot_right: int = 2,
    level_tolerance: float = 0.003,
    retest_tolerance: float = 0.002,
    minimum_touches: int = 2,
    lookback: int = 80,
) -> SupportResistanceResult:
    """Return SETUP only after a closed-candle breakout followed by a retest.

    Candle -2 is the breakout candle; candle -1 is the completed retest candle.
    The entry reference is the next tradable price, never the retest close.
    """
    if (minimum_candles < 10 or pivot_left < 1 or pivot_right < 1
            or not 0 < level_tolerance <= 0.05
            or not 0 < retest_tolerance <= 0.05
            or minimum_touches < 2 or lookback < minimum_candles):
        raise ValueError("invalid strategy configuration")
    data = _validate(candles)
    if len(data) < minimum_candles:
        return SupportResistanceResult("NO_TRADE", None, None, None, None, 0,
                                        f"Need at least {minimum_candles} completed candles.")

    base = data[-lookback:-2]
    if len(base) < pivot_left + pivot_right + 3:
        return SupportResistanceResult("NO_TRADE", None, None, None, None, 0,
                                        "Not enough historical candles to confirm swing levels.")

    breakout, retest = data[-2], data[-1]
    prior_close = float(data[-3]["close"])
    breakout_close = float(breakout["close"])
    retest_close = float(retest["close"])
    resistance = _pivot_levels(base, "resistance", pivot_left, pivot_right,
                               level_tolerance, minimum_touches)
    support = _pivot_levels(base, "support", pivot_left, pivot_right,
                            level_tolerance, minimum_touches)

    candidates = [(level, touches) for level, touches in resistance
                  if prior_close <= level and breakout_close > level]
    if candidates:
        level, touches = min(candidates, key=lambda item: item[0])
        retest_low = float(retest["low"])
        touched = level * (1 - retest_tolerance) <= retest_low <= level * (1 + retest_tolerance)
        held = retest_close > level and retest_close > float(retest["open"])
        if touched and held:
            return SupportResistanceResult(
                "SETUP", "BULLISH", level, "NEXT_TRADABLE_PRICE",
                retest_low, touches,
                "Resistance was broken on a completed candle and held on a bullish retest. Invalidate below retest low.",
            )
        return SupportResistanceResult("NO_TRADE", None, level, None, None, touches,
                                        "Breakout detected, but the retest did not hold convincingly.")

    candidates = [(level, touches) for level, touches in support
                  if prior_close >= level and breakout_close < level]
    if candidates:
        level, touches = max(candidates, key=lambda item: item[0])
        retest_high = float(retest["high"])
        touched = level * (1 - retest_tolerance) <= retest_high <= level * (1 + retest_tolerance)
        held = retest_close < level and retest_close < float(retest["open"])
        if touched and held:
            return SupportResistanceResult(
                "SETUP", "BEARISH", level, "NEXT_TRADABLE_PRICE",
                retest_high, touches,
                "Support was broken on a completed candle and rejected on a bearish retest. Invalidate above retest high.",
            )
        return SupportResistanceResult("NO_TRADE", None, level, None, None, touches,
                                        "Breakdown detected, but the retest did not hold convincingly.")

    return SupportResistanceResult("NO_TRADE", None, None, None, None, 0,
                                    "No confirmed breakout of a repeatedly tested swing level.")
