"""Conservative trend-following setup evaluator over closed candles only.

A setup is a research signal, not an order. Entries are defined at the next
tradable price after confirmation; no intrabar or future candle is inspected.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .trend_context import classify_trend


@dataclass(frozen=True)
class TrendFollowingResult:
    decision: str
    direction: str | None
    entry_reference: str | None
    invalidation: float | None
    reason: str
    context: str


def evaluate_trend_following(
    candles: Sequence[dict[str, float]],
    *,
    minimum_candles: int = 55,
    pullback_lookback: int = 5,
    max_extension_fraction: float = 0.015,
) -> TrendFollowingResult:
    """Evaluate a closed-candle EMA trend + pullback-resumption hypothesis.

    Each candle must contain open/high/low/close. Confirmation requires a
    close back through the prior candle high/low after a pullback toward EMA20.
    """
    if minimum_candles < 55 or pullback_lookback < 2 or not 0 < max_extension_fraction <= 0.1:
        raise ValueError("invalid strategy configuration")
    data = list(candles)
    if len(data) < minimum_candles:
        return TrendFollowingResult("NO_TRADE", None, None, None,
                                    f"Need at least {minimum_candles} completed candles.", "INSUFFICIENT_DATA")
    for candle in data:
        if not isinstance(candle, dict) or not all(k in candle for k in ("open", "high", "low", "close")):
            raise ValueError("each candle must contain open, high, low and close")
        vals = [candle[k] for k in ("open", "high", "low", "close")]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in vals):
            raise ValueError("OHLC values must be numeric")
        o, h, l, c = map(float, vals)
        if not all(__import__("math").isfinite(v) and v > 0 for v in (o, h, l, c)):
            raise ValueError("OHLC values must be finite and positive")
        if h < max(o, l, c) or l > min(o, h, c):
            raise ValueError("inconsistent OHLC values")

    closes = [float(c["close"]) for c in data]
    context = classify_trend(closes)
    if context.status not in ("BULLISH", "BEARISH"):
        return TrendFollowingResult("NO_TRADE", None, None, None,
                                    "Trend context is not aligned.", context.status)

    last = data[-1]
    prior = data[-2]
    recent = data[-pullback_lookback-1:-1]
    if context.ema_fast is None or context.ema_slow is None:
        return TrendFollowingResult("NO_TRADE", None, None, None, "Indicator data unavailable.", context.status)

    extension = abs(closes[-1] - context.ema_fast) / context.ema_fast
    if extension > max_extension_fraction:
        return TrendFollowingResult("NO_TRADE", None, None, None,
                                    "Price is overextended from EMA20; wait for a pullback.", context.status)

    if context.status == "BULLISH":
        touched = any(float(c["low"]) <= context.ema_fast * 1.003 for c in recent)
        resumed = float(last["close"]) > float(prior["high"]) and float(last["close"]) > float(last["open"])
        if not (touched and resumed):
            return TrendFollowingResult("NO_TRADE", None, None, None,
                                        "No confirmed bullish pullback and close-through.", context.status)
        invalidation = min(float(c["low"]) for c in recent)
        return TrendFollowingResult("SETUP", "CALL", "NEXT_TRADABLE_PRICE", invalidation,
                                    "Bullish trend; pullback toward EMA20 and bullish close-through confirmed. Invalidate below pullback low.",
                                    context.status)

    touched = any(float(c["high"]) >= context.ema_fast * 0.997 for c in recent)
    resumed = float(last["close"]) < float(prior["low"]) and float(last["close"]) < float(last["open"])
    if not (touched and resumed):
        return TrendFollowingResult("NO_TRADE", None, None, None,
                                    "No confirmed bearish pullback and close-through.", context.status)
    invalidation = max(float(c["high"]) for c in recent)
    return TrendFollowingResult("SETUP", "PUT", "NEXT_TRADABLE_PRICE", invalidation,
                                "Bearish trend; pullback toward EMA20 and bearish close-through confirmed. Invalidate above pullback high.",
                                context.status)
