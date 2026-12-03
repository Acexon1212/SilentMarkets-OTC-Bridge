"""MACD momentum crossover evaluator with completed-candle confirmation.

Uses EMA(12/26), a 9-period EMA signal line, and price-action confirmation.
A crossover alone is insufficient. Research signal only; no order placement.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence


@dataclass(frozen=True)
class MACDResult:
    decision: str
    direction: str | None
    macd: float | None
    signal: float | None
    histogram: float | None
    entry_reference: str | None
    invalidation: float | None
    reason: str


def _ema_series(values: list[float], period: int) -> list[float | None]:
    result: list[float | None] = [None] * len(values)
    if len(values) < period:
        return result
    current = sum(values[:period]) / period
    result[period - 1] = current
    alpha = 2.0 / (period + 1.0)
    for index in range(period, len(values)):
        current = alpha * values[index] + (1 - alpha) * current
        result[index] = current
    return result


def _macd_series(closes: list[float], fast: int, slow: int, signal_period: int):
    fast_ema = _ema_series(closes, fast)
    slow_ema = _ema_series(closes, slow)
    macd_values: list[float | None] = [
        (f - s) if f is not None and s is not None else None
        for f, s in zip(fast_ema, slow_ema)
    ]
    valid_start = next((i for i, value in enumerate(macd_values) if value is not None), len(closes))
    valid_macd = [float(v) for v in macd_values[valid_start:] if v is not None]
    signal_values = _ema_series(valid_macd, signal_period)
    aligned_signal: list[float | None] = [None] * valid_start + signal_values
    return macd_values, aligned_signal


def evaluate_macd_momentum(
    candles: Sequence[dict[str, float]],
    *,
    fast_period: int = 12,
    slow_period: int = 26,
    signal_period: int = 9,
    minimum_candles: int | None = None,
) -> MACDResult:
    """Require a fresh MACD/signal crossover and close-through confirmation."""
    if fast_period < 2 or slow_period <= fast_period or signal_period < 2:
        raise ValueError("invalid MACD periods")
    base_required = slow_period + signal_period - 1
    if minimum_candles is not None and minimum_candles < base_required:
        raise ValueError("minimum_candles is too small for MACD signal calculation")
    required = max(base_required, minimum_candles or base_required)
    data = list(candles)
    if len(data) < required:
        return MACDResult("NO_TRADE", None, None, None, None, None, None,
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

    macd_values, signal_values = _macd_series(closes, fast_period, slow_period, signal_period)
    previous_macd, current_macd = macd_values[-2], macd_values[-1]
    previous_signal, current_signal = signal_values[-2], signal_values[-1]
    if any(v is None for v in (previous_macd, current_macd, previous_signal, current_signal)):
        return MACDResult("NO_TRADE", None, None, None, None, None, None,
                          "MACD signal line is not fully initialized.")

    previous, last = data[-2], data[-1]
    histogram = float(current_macd) - float(current_signal)
    if float(previous_macd) <= float(previous_signal) and float(current_macd) > float(current_signal):
        confirmed = float(last["close"]) > float(last["open"]) and float(last["close"]) > float(previous["high"])
        if confirmed:
            return MACDResult("SETUP", "CALL", float(current_macd), float(current_signal),
                              histogram, "NEXT_TRADABLE_PRICE", float(last["low"]),
                              "Bullish MACD crossover confirmed by a bullish close above the prior high.")
        return MACDResult("NO_TRADE", None, float(current_macd), float(current_signal),
                          histogram, None, None, "Bullish MACD crossover lacks price-action confirmation.")

    if float(previous_macd) >= float(previous_signal) and float(current_macd) < float(current_signal):
        confirmed = float(last["close"]) < float(last["open"]) and float(last["close"]) < float(previous["low"])
        if confirmed:
            return MACDResult("SETUP", "PUT", float(current_macd), float(current_signal),
                              histogram, "NEXT_TRADABLE_PRICE", float(last["high"]),
                              "Bearish MACD crossover confirmed by a bearish close below the prior low.")
        return MACDResult("NO_TRADE", None, float(current_macd), float(current_signal),
                          histogram, None, None, "Bearish MACD crossover lacks price-action confirmation.")

    return MACDResult("NO_TRADE", None, float(current_macd), float(current_signal),
                      histogram, None, None, "No fresh confirmed MACD crossover.")
