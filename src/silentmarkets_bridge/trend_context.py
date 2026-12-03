"""Deterministic trend-context indicators over CLOSED candle closes only.

This module classifies context; it does not issue entries, predict outcomes,
or imply that indicator alignment is a profitable strategy.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence


@dataclass(frozen=True)
class TrendContext:
    status: str
    last_close: float | None
    ema_fast: float | None
    ema_slow: float | None
    rsi: float | None
    reason: str


def _validate_closes(closes: Sequence[float]) -> list[float]:
    values = list(closes)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)) or float(v) <= 0 for v in values):
        raise ValueError("closes must contain finite positive numbers")
    return [float(v) for v in values]


def ema(values: Sequence[float], period: int) -> float:
    data = _validate_closes(values)
    if period < 1 or len(data) < period:
        raise ValueError("not enough values for EMA period")
    result = sum(data[:period]) / period
    alpha = 2.0 / (period + 1.0)
    for value in data[period:]:
        result = alpha * value + (1.0 - alpha) * result
    return result


def rsi_wilder(values: Sequence[float], period: int = 14) -> float:
    data = _validate_closes(values)
    if period < 1 or len(data) < period + 1:
        raise ValueError("not enough values for RSI period")
    changes = [data[i] - data[i - 1] for i in range(1, len(data))]
    gains = [max(change, 0.0) for change in changes]
    losses = [max(-change, 0.0) for change in changes]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for gain, loss in zip(gains[period:], losses[period:]):
        avg_gain = ((period - 1) * avg_gain + gain) / period
        avg_loss = ((period - 1) * avg_loss + loss) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    relative_strength = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + relative_strength))


def classify_trend(closes: Sequence[float]) -> TrendContext:
    """Use the latest completed close; return insufficient until 50 closes exist."""
    data = _validate_closes(closes)
    if len(data) < 50:
        return TrendContext("INSUFFICIENT_DATA", data[-1] if data else None,
                            None, None, None, "At least 50 closed candles are required.")
    fast = ema(data, 20)
    slow = ema(data, 50)
    momentum = rsi_wilder(data, 14)
    last = data[-1]
    if last > fast > slow and 50.0 < momentum < 70.0:
        return TrendContext("BULLISH", last, fast, slow, momentum,
                            "Price is above aligned EMAs; RSI confirms positive but not extreme momentum.")
    if last < fast < slow and 30.0 < momentum < 50.0:
        return TrendContext("BEARISH", last, fast, slow, momentum,
                            "Price is below aligned EMAs; RSI confirms negative but not extreme momentum.")
    return TrendContext("NEUTRAL", last, fast, slow, momentum,
                        "Trend and momentum conditions are not sufficiently aligned.")
