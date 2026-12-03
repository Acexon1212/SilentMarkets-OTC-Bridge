"""Pre-execution signal quality gate. Analysis only; never sizes or places trades."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence


@dataclass(frozen=True)
class RiskFilterResult:
    approved_for_paper_review: bool
    decision: str
    rejection_reasons: tuple[str, ...]
    atr_percent: float | None
    stop_distance_percent: float | None
    risk_reward_ratio: float | None
    note: str


def _validate_candles(candles: Sequence[dict[str, float]]) -> list[dict[str, float]]:
    data = list(candles)
    if len(data) < 15:
        raise ValueError("at least 15 completed candles are required")
    for item in data:
        if not isinstance(item, dict) or not all(k in item for k in ("open", "high", "low", "close")):
            raise ValueError("each candle must contain OHLC values")
        values = [item[k] for k in ("open", "high", "low", "close")]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
            raise ValueError("OHLC values must be numeric")
        o, h, l, c = map(float, values)
        if not all(math.isfinite(v) and v > 0 for v in (o, h, l, c)):
            raise ValueError("OHLC values must be finite and positive")
        if h < max(o, l, c) or l > min(o, h, c):
            raise ValueError("inconsistent OHLC values")
    return data


def _atr(data: list[dict[str, float]], period: int = 14) -> float:
    true_ranges = []
    for i in range(1, len(data)):
        high, low = float(data[i]["high"]), float(data[i]["low"])
        previous_close = float(data[i - 1]["close"])
        true_ranges.append(max(high - low, abs(high - previous_close),
                               abs(low - previous_close)))
    recent = true_ranges[-period:]
    if len(recent) < period:
        raise ValueError("insufficient candles for ATR")
    return sum(recent) / period


def evaluate_signal_quality(
    candles: Sequence[dict[str, float]],
    *,
    decision: str,
    direction: str | None,
    entry_price: float,
    invalidation: float | None,
    signal_age_seconds: float,
    max_signal_age_seconds: float = 30.0,
    min_atr_percent: float = 0.01,
    max_atr_percent: float = 2.0,
    max_stop_distance_percent: float = 1.5,
    target_price: float | None = None,
    minimum_risk_reward: float = 1.5,
) -> RiskFilterResult:
    """Gate a proposed paper setup using live-entry reference and completed OHLC.

    entry_price must be the next currently tradable quote supplied by caller.
    target_price is optional; if supplied, minimum risk/reward is enforced.
    No account balance, stake, broker state, or order API is accessed.
    """
    data = _validate_candles(candles)
    numeric = {
        "entry_price": entry_price,
        "signal_age_seconds": signal_age_seconds,
        "max_signal_age_seconds": max_signal_age_seconds,
        "min_atr_percent": min_atr_percent,
        "max_atr_percent": max_atr_percent,
        "max_stop_distance_percent": max_stop_distance_percent,
        "minimum_risk_reward": minimum_risk_reward,
    }
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v))
           for v in numeric.values()):
        raise ValueError("risk filter settings must be finite numbers")
    if entry_price <= 0 or signal_age_seconds < 0 or max_signal_age_seconds <= 0:
        raise ValueError("entry price and age limits must be positive; signal age cannot be negative")
    if min_atr_percent < 0 or max_atr_percent <= min_atr_percent:
        raise ValueError("invalid ATR percentage bounds")
    if max_stop_distance_percent <= 0 or minimum_risk_reward <= 0:
        raise ValueError("stop distance and reward/risk limits must be positive")
    if target_price is not None and (
        isinstance(target_price, bool) or not isinstance(target_price, (int, float))
        or not math.isfinite(float(target_price)) or target_price <= 0
    ):
        raise ValueError("target_price must be finite and positive")

    reasons: list[str] = []
    if decision != "SETUP":
        reasons.append("strategy layer did not produce a confirmed SETUP")
    if direction not in ("CALL", "PUT", "BUY", "SELL"):
        reasons.append("direction is missing or unsupported")
    if signal_age_seconds > max_signal_age_seconds:
        reasons.append("signal is stale")

    atr = _atr(data)
    atr_percent = atr / float(entry_price) * 100.0
    if not min_atr_percent <= atr_percent <= max_atr_percent:
        reasons.append("volatility is outside configured ATR percentage bounds")

    stop_distance_percent = None
    reward_ratio = None
    if invalidation is None or isinstance(invalidation, bool) or not isinstance(invalidation, (int, float)) or not math.isfinite(float(invalidation)):
        reasons.append("valid invalidation level is missing")
    else:
        stop = float(invalidation)
        if direction in ("CALL", "BUY"):
            distance = float(entry_price) - stop
            if stop >= float(entry_price):
                reasons.append("long invalidation must be below entry")
        elif direction in ("PUT", "SELL"):
            distance = stop - float(entry_price)
            if stop <= float(entry_price):
                reasons.append("short invalidation must be above entry")
        else:
            distance = 0.0
        if distance > 0:
            stop_distance_percent = distance / float(entry_price) * 100.0
            if stop_distance_percent > max_stop_distance_percent:
                reasons.append("invalidation distance exceeds configured maximum")
            if target_price is not None:
                reward = (float(target_price) - float(entry_price)) if direction in ("CALL", "BUY") else (float(entry_price) - float(target_price))
                if reward <= 0:
                    reasons.append("target is not beyond entry in the signal direction")
                else:
                    reward_ratio = reward / distance
                    if reward_ratio < minimum_risk_reward:
                        reasons.append("potential reward/risk is below configured minimum")

    return RiskFilterResult(
        not reasons,
        "PAPER_REVIEW_ELIGIBLE" if not reasons else "REJECT",
        tuple(reasons),
        atr_percent,
        stop_distance_percent,
        reward_ratio,
        "Paper-review eligibility only; this is not stake approval or trade authorization.",
    )
