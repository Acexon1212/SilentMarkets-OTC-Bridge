"""Conservative regime-aware selector for the five research strategies.

Selection is analysis-only. It requires independent strategy agreement,
uses a next-tradable-price reference, and abstains on weak/unclear evidence.
No broker connection, sizing, or order execution is performed here.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

from .trend_context import classify_trend
from .trend_following import evaluate_trend_following
from .support_resistance import evaluate_support_resistance
from .rsi_reversal import evaluate_rsi_reversal
from .bollinger_bands import evaluate_bollinger_bands
from .macd_momentum import evaluate_macd_momentum


STRATEGIES = (
    "TREND_FOLLOWING",
    "SUPPORT_RESISTANCE",
    "RSI_REVERSAL",
    "BOLLINGER_BANDS",
    "MACD_MOMENTUM",
)


@dataclass(frozen=True)
class StrategySelection:
    decision: str
    direction: str | None
    regime: str
    selected_strategy: str | None
    agreeing_strategies: tuple[str, ...]
    strategy_results: dict[str, str]
    entry_reference: str | None
    invalidation: float | None
    reason: str


def _validate(candles: Sequence[dict[str, float]]) -> list[dict[str, float]]:
    data = list(candles)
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
    return data


def _efficiency_ratio(closes: list[float], period: int = 10) -> float:
    window = closes[-period-1:]
    movement = abs(window[-1] - window[0])
    path = sum(abs(window[i] - window[i-1]) for i in range(1, len(window)))
    return movement / path if path else 0.0


def classify_regime(candles: Sequence[dict[str, float]]) -> str:
    """Classify TREND, RANGE, MIXED, or INSUFFICIENT_DATA from closed candles."""
    data = _validate(candles)
    if len(data) < 50:
        return "INSUFFICIENT_DATA"
    closes = [float(c["close"]) for c in data]
    context = classify_trend(closes)
    er = _efficiency_ratio(closes)
    if context.status in ("BULLISH", "BEARISH") and er >= 0.25:
        return "TREND"
    if context.status == "NEUTRAL" and er < 0.25:
        return "RANGE"
    return "MIXED"


def select_strategy(
    candles: Sequence[dict[str, float]],
    *,
    market_type: str,
    mode: str = "AUTO",
    manual_strategy: str | None = None,
    minimum_agreement: int = 2,
) -> StrategySelection:
    """Evaluate strategy candidates, then apply regime and confluence gates.

    market_type must be explicitly OTC or FOREX. This function deliberately
    does not infer an instrument's category from its symbol.
    """
    if market_type not in ("OTC", "FOREX"):
        raise ValueError("market_type must be explicitly OTC or FOREX")
    if mode not in ("AUTO", "MANUAL", "DISABLED"):
        raise ValueError("mode must be AUTO, MANUAL or DISABLED")
    if minimum_agreement < 2 or minimum_agreement > len(STRATEGIES):
        raise ValueError("minimum_agreement must be between 2 and 5")
    if mode == "MANUAL" and manual_strategy not in STRATEGIES:
        raise ValueError("MANUAL mode requires a valid manual_strategy")
    data = _validate(candles)
    regime = classify_regime(data)
    if mode == "DISABLED":
        return StrategySelection("NO_TRADE", None, regime, None, (), {},
                                 None, None, "Strategy signals are disabled by user setting.")
    if regime == "INSUFFICIENT_DATA":
        return StrategySelection("NO_TRADE", None, regime, None, (), {},
                                 None, None, "Insufficient closed-candle history for regime classification.")

    evaluators = {
        "TREND_FOLLOWING": lambda: evaluate_trend_following(data),
        "SUPPORT_RESISTANCE": lambda: evaluate_support_resistance(data),
        "RSI_REVERSAL": lambda: evaluate_rsi_reversal(data),
        "BOLLINGER_BANDS": lambda: evaluate_bollinger_bands(data),
        "MACD_MOMENTUM": lambda: evaluate_macd_momentum(data),
    }
    results = {}
    setups: dict[str, tuple[str, float | None]] = {}
    names = [manual_strategy] if mode == "MANUAL" else list(STRATEGIES)
    for name in names:
        result = evaluators[name]()
        results[name] = result.decision
        if result.decision != "SETUP":
            continue
        direction = getattr(result, "direction", None)
        direction = {"BULLISH": "CALL", "BEARISH": "PUT"}.get(direction, direction)
        if direction not in ("CALL", "PUT"):
            continue
        setups[name] = (direction, getattr(result, "invalidation", None))

    eligible = {}
    for name, (direction, invalidation) in setups.items():
        if regime == "TREND" and name in ("RSI_REVERSAL", "BOLLINGER_BANDS"):
            continue
        if regime == "RANGE" and name in ("TREND_FOLLOWING", "MACD_MOMENTUM"):
            continue
        eligible[name] = (direction, invalidation)

    direction_counts = {
        direction: [name for name, item in eligible.items() if item[0] == direction]
        for direction in ("CALL", "PUT")
    }
    required_agreement = 1 if mode == "MANUAL" else minimum_agreement
    if (len(direction_counts["CALL"]) >= required_agreement
            and len(direction_counts["PUT"]) >= required_agreement):
        return StrategySelection("NO_TRADE", None, regime, None, (), results,
                                 None, None, "Conflicting strategy directions; abstaining.")
    winning_direction = max(direction_counts, key=lambda d: len(direction_counts[d]))
    agreeing = direction_counts[winning_direction]
    if len(agreeing) < required_agreement:
        return StrategySelection(
            "NO_TRADE", None, regime, None, tuple(agreeing), results, None, None,
            f"Insufficient eligible agreement: {len(agreeing)} setup(s); require {required_agreement}.",
        )
    if len(direction_counts["CALL"]) == len(direction_counts["PUT"]) and len(agreeing) < minimum_agreement:
        return StrategySelection("NO_TRADE", None, regime, None, tuple(agreeing), results,
                                 None, None, "Conflicting strategy directions.")
    # Stable preference: trend-following / S&R / RSI / Bollinger / MACD.
    priority = list(STRATEGIES)
    selected = next(name for name in priority if name in agreeing)
    invalidation = eligible[selected][1]
    return StrategySelection(
        "SETUP", winning_direction, regime, selected, tuple(agreeing), results,
        "NEXT_TRADABLE_PRICE", invalidation,
        f"{len(agreeing)} eligible strategies agree on {winning_direction} in {regime} regime. This is a research signal, not a win-probability estimate.",
    )
