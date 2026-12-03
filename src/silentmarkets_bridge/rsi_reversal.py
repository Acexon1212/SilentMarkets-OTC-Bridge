"""RSI reversal evaluator with closed-candle price-action confirmation.

This is a research signal only. It does not forecast outcomes or place orders.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

from .trend_context import rsi_wilder


@dataclass(frozen=True)
class RSIReversalResult:
    decision: str
    direction: str | None
    rsi_previous: float | None
    rsi_current: float | None
    entry_reference: str | None
    invalidation: float | None
    reason: str


def evaluate_rsi_reversal(
    candles: Sequence[dict[str, float]],
    *,
    period: int = 14,
    oversold: float = 30.0,
    overbought: float = 70.0,
    minimum_candles: int | None = None,
) -> RSIReversalResult:
    """Require RSI to cross back inside an extreme and a confirming close.

    Bullish: prior RSI <= oversold, current RSI > oversold, bullish candle
    closing above the previous candle high.
    Bearish: prior RSI >= overbought, current RSI < overbought, bearish candle
    closing below the previous candle low.
    """
    required = max(period + 2, minimum_candles or period + 2)
    if (period < 2 or not 0 < oversold < 50 < overbought < 100
            or required < period + 2):
        raise ValueError("invalid RSI strategy configuration")
    data = list(candles)
    if len(data) < required:
        return RSIReversalResult("NO_TRADE", None, None, None, None, None,
                                 f"Need at least {required} completed candles.")
    closes: list[float] = []
    for candle in data:
        if not isinstance(candle, dict) or not all(k in candle for k in ("open", "high", "low", "close")):
            raise ValueError("each candle must contain open, high, low and close")
        vals = [candle[k] for k in ("open", "high", "low", "close")]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in vals):
            raise ValueError("OHLC values must be numeric")
        o, h, l, c = map(float, vals)
        if not all(math.isfinite(v) and v > 0 for v in (o, h, l, c)):
            raise ValueError("OHLC values must be finite and positive")
        if h < max(o, l, c) or l > min(o, h, c):
            raise ValueError("inconsistent OHLC values")
        closes.append(c)

    previous_rsi = rsi_wilder(closes[:-1], period)
    current_rsi = rsi_wilder(closes, period)
    previous, last = data[-2], data[-1]
    if previous_rsi <= oversold and current_rsi > oversold:
        confirmed = (float(last["close"]) > float(last["open"])
                     and float(last["close"]) > float(previous["high"]))
        if confirmed:
            return RSIReversalResult(
                "SETUP", "CALL", previous_rsi, current_rsi,
                "NEXT_TRADABLE_PRICE", float(last["low"]),
                "RSI recovered above oversold and a bullish candle closed above the prior high. Invalidate below signal-candle low.",
            )
        return RSIReversalResult("NO_TRADE", None, previous_rsi, current_rsi,
                                 None, None, "Oversold recovery lacks bullish price-action confirmation.")

    if previous_rsi >= overbought and current_rsi < overbought:
        confirmed = (float(last["close"]) < float(last["open"])
                     and float(last["close"]) < float(previous["low"]))
        if confirmed:
            return RSIReversalResult(
                "SETUP", "PUT", previous_rsi, current_rsi,
                "NEXT_TRADABLE_PRICE", float(last["high"]),
                "RSI fell below overbought and a bearish candle closed below the prior low. Invalidate above signal-candle high.",
            )
        return RSIReversalResult("NO_TRADE", None, previous_rsi, current_rsi,
                                 None, None, "Overbought rejection lacks bearish price-action confirmation.")

    return RSIReversalResult("NO_TRADE", None, previous_rsi, current_rsi,
                             None, None, "No confirmed RSI extreme-to-neutral reversal.")
