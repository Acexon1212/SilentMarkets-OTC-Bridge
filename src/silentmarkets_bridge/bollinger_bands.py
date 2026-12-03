"""Bollinger-band mean-reversion evaluator with completed-candle confirmation.

A band excursion alone is not a signal. The evaluator requires a close back
inside the band plus directional price-action confirmation. Research only.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from statistics import mean, pstdev
from typing import Sequence


@dataclass(frozen=True)
class BollingerResult:
    decision: str
    direction: str | None
    upper_band: float | None
    middle_band: float | None
    lower_band: float | None
    entry_reference: str | None
    invalidation: float | None
    reason: str


def _bands(values: list[float], period: int, deviations: float) -> tuple[float, float, float]:
    window = values[-period:]
    middle = mean(window)
    width = deviations * pstdev(window)
    return middle + width, middle, middle - width


def evaluate_bollinger_bands(
    candles: Sequence[dict[str, float]],
    *,
    period: int = 20,
    deviations: float = 2.0,
    minimum_candles: int | None = None,
) -> BollingerResult:
    """Detect a completed close outside a band followed by confirmed re-entry.

    Bullish: prior close below its lower band; latest close back above its
    lower band, bullish candle and close above prior candle high.
    Bearish: mirrored conditions at the upper band.
    """
    required = max(period + 2, minimum_candles or period + 2)
    if period < 2 or not math.isfinite(deviations) or not 0.5 <= deviations <= 4:
        raise ValueError("invalid Bollinger strategy configuration")
    if required < period + 2:
        raise ValueError("minimum_candles must be at least period + 2")
    data = list(candles)
    if len(data) < required:
        return BollingerResult("NO_TRADE", None, None, None, None, None, None,
                               f"Need at least {required} completed candles.")

    closes: list[float] = []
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
        closes.append(c)

    previous_upper, _, previous_lower = _bands(closes[:-1][-period:], period, deviations)
    upper, middle, lower = _bands(closes, period, deviations)
    previous, last = data[-2], data[-1]
    previous_close = closes[-2]
    current_close = closes[-1]

    if previous_close < previous_lower and current_close > lower:
        confirmed = (current_close > float(last["open"])
                     and current_close > float(previous["high"]))
        if confirmed:
            return BollingerResult(
                "SETUP", "CALL", upper, middle, lower, "NEXT_TRADABLE_PRICE",
                float(last["low"]),
                "Price closed below the prior lower band, then re-entered with bullish close-through confirmation. Invalidate below signal-candle low.",
            )
        return BollingerResult("NO_TRADE", None, upper, middle, lower, None, None,
                               "Lower-band re-entry lacks bullish price-action confirmation.")

    if previous_close > previous_upper and current_close < upper:
        confirmed = (current_close < float(last["open"])
                     and current_close < float(previous["low"]))
        if confirmed:
            return BollingerResult(
                "SETUP", "PUT", upper, middle, lower, "NEXT_TRADABLE_PRICE",
                float(last["high"]),
                "Price closed above the prior upper band, then re-entered with bearish close-through confirmation. Invalidate above signal-candle high.",
            )
        return BollingerResult("NO_TRADE", None, upper, middle, lower, None, None,
                               "Upper-band re-entry lacks bearish price-action confirmation.")

    return BollingerResult("NO_TRADE", None, upper, middle, lower, None, None,
                           "No confirmed Bollinger-band excursion and re-entry.")
