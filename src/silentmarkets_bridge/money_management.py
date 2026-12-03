"""Offline stake-planning engine. No broker, account, or order integration.

Fixed Stake and Percentage Risk are baseline methods. Progression methods are
research-only simulations and cannot be approved for execution.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math
from typing import Literal

Method = Literal[
    "FIXED_STAKE", "PERCENTAGE_RISK", "ANTI_MARTINGALE",
    "PAROLI", "COMPOUNDING", "MARTINGALE", "FIBONACCI",
    "D_ALEMBERT", "RECOVERY",
]
MARKET_TYPES = {"OTC", "FOREX"}
SIMULATION_ONLY = {
    "ANTI_MARTINGALE", "PAROLI", "COMPOUNDING",
    "MARTINGALE", "FIBONACCI", "D_ALEMBERT", "RECOVERY",
}


@dataclass(frozen=True)
class MoneyManagementConfig:
    """Explicitly user-configured limits for one market type only."""
    market_type: str
    currency: str = "USD"
    account_mode: str = "DEMO"
    method: str = "FIXED_STAKE"
    fixed_stake: float = 1.0
    risk_percent: float = 1.0
    max_stake: float = 2.0
    max_instrument_exposure: float = 4.0
    daily_loss_limit: float = 5.0
    max_consecutive_losses: int = 3
    progression_unit_multiplier: float = 1.0
    max_progression_steps: int = 2


@dataclass(frozen=True)
class MoneyManagementState:
    """Caller-supplied paper ledger state; never fetched from a broker."""
    configured_bankroll: float
    daily_net_pnl: float = 0.0
    current_instrument_exposure: float = 0.0
    consecutive_losses: int = 0
    consecutive_wins: int = 0
    realised_profit_available: float = 0.0


@dataclass(frozen=True)
class StakePlan:
    status: str
    market_type: str
    method: str
    proposed_stake: float | None
    reasons: tuple[str, ...]
    simulation_only: bool
    note: str


def _finite_positive(name: str, value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or value <= 0:
        raise ValueError(f"{name} must be a finite positive number")


def plan_stake(config: MoneyManagementConfig, state: MoneyManagementState) -> StakePlan:
    """Return a paper stake proposal or abstain when risk inputs/limits fail.

    The function only uses explicitly supplied configuration and ledger data.
    It does not read balances, infer payouts, send orders, or authorise live use.
    """
    if config.market_type not in MARKET_TYPES:
        raise ValueError("market_type must be explicitly OTC or FOREX")
    if config.currency not in {"USD", "NGN"}:
        raise ValueError("currency must be USD or NGN")
    if config.account_mode not in {"DEMO", "LIVE"}:
        raise ValueError("account_mode must be DEMO or LIVE")
    if config.method not in {
        "FIXED_STAKE", "PERCENTAGE_RISK", "ANTI_MARTINGALE", "PAROLI",
        "COMPOUNDING", "MARTINGALE", "FIBONACCI", "D_ALEMBERT", "RECOVERY",
    }:
        raise ValueError("unsupported money-management method")

    for name, value in (
        ("configured_bankroll", state.configured_bankroll),
        ("max_stake", config.max_stake),
        ("max_instrument_exposure", config.max_instrument_exposure),
        ("daily_loss_limit", config.daily_loss_limit),
    ):
        _finite_positive(name, value)
    for name, value in (
        ("fixed_stake", config.fixed_stake),
        ("risk_percent", config.risk_percent),
        ("current_instrument_exposure", state.current_instrument_exposure),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or value < 0:
            raise ValueError(f"{name} must be finite and nonnegative")
    if not 0 < config.risk_percent <= 100:
        raise ValueError("risk_percent must be greater than 0 and at most 100")
    if config.max_consecutive_losses < 1 or config.max_progression_steps < 1:
        raise ValueError("loss and progression limits must be positive integers")
    if min(state.consecutive_losses, state.consecutive_wins) < 0:
        raise ValueError("streak counters cannot be negative")
    if not math.isfinite(float(state.daily_net_pnl)) or not math.isfinite(float(state.realised_profit_available)):
        raise ValueError("ledger values must be finite")
    if state.realised_profit_available < 0:
        raise ValueError("realised_profit_available cannot be negative")

    method = config.method
    simulation_only = method in SIMULATION_ONLY
    if config.account_mode == "LIVE":
        return StakePlan(
            "LIVE_DISABLED", config.market_type, method, None,
            ("live execution is not implemented or authorized in this version",),
            True,
            "LIVE is selected as a preference only. No broker account access or order placement occurs.",
        )
    reasons: list[str] = []

    if state.daily_net_pnl <= -config.daily_loss_limit:
        reasons.append("daily loss limit reached")
    if state.consecutive_losses >= config.max_consecutive_losses:
        reasons.append("maximum consecutive losses reached")
    if state.current_instrument_exposure >= config.max_instrument_exposure:
        reasons.append("instrument exposure limit reached")

    base = (
        config.fixed_stake
        if method in {"FIXED_STAKE", "ANTI_MARTINGALE", "PAROLI"}
        else state.configured_bankroll * config.risk_percent / 100.0
    )

    if method == "ANTI_MARTINGALE":
        steps = min(state.consecutive_wins, config.max_progression_steps)
        base *= config.progression_unit_multiplier ** steps
    elif method == "PAROLI":
        steps = min(state.consecutive_wins, config.max_progression_steps)
        base *= 2 ** steps
    elif method == "COMPOUNDING":
        # Compound only a fraction of realised profits; never unrealised gains.
        base += state.realised_profit_available * config.risk_percent / 100.0
    elif method in {"MARTINGALE", "FIBONACCI", "D_ALEMBERT", "RECOVERY"}:
        return StakePlan(
            "SIMULATION_ONLY", config.market_type, method, None,
            ("high-risk progression is intentionally not calculated for approval",),
            True,
            "Research-only. No stake proposal or execution permission is produced.",
        )

    if not math.isfinite(base) or base <= 0:
        reasons.append("calculated stake is invalid")
    if base > config.max_stake:
        reasons.append("proposed stake exceeds maximum stake")
    if state.current_instrument_exposure + base > config.max_instrument_exposure:
        reasons.append("proposed stake would exceed instrument exposure limit")

    if reasons:
        return StakePlan(
            "REJECT", config.market_type, method, None, tuple(reasons),
            simulation_only,
            "Rejected by hard risk controls. A signal cannot override these limits.",
        )

    if simulation_only:
        return StakePlan(
            "SIMULATION_ONLY", config.market_type, method, round(base, 8), (),
            True,
            "Simulation result only; progression methods are not execution-eligible.",
        )

    return StakePlan(
        "PAPER_REVIEW_ELIGIBLE", config.market_type, method, round(base, 8), (),
        False,
        "Paper-review proposal only. Not a live order or trading authorization.",
    )


def update_stake_settings(
    config: MoneyManagementConfig,
    *,
    fixed_stake: float | None = None,
    risk_percent: float | None = None,
    max_stake: float | None = None,
    max_instrument_exposure: float | None = None,
    daily_loss_limit: float | None = None,
) -> MoneyManagementConfig:
    """Return a validated updated configuration for this market only.

    Callers persist the returned object in their own settings store. OTC and
    Forex should each have a separate config. No Telegram or broker I/O occurs.
    """
    changes = {
        name: value for name, value in {
            "fixed_stake": fixed_stake,
            "risk_percent": risk_percent,
            "max_stake": max_stake,
            "max_instrument_exposure": max_instrument_exposure,
            "daily_loss_limit": daily_loss_limit,
        }.items() if value is not None
    }
    updated = replace(config, **changes)
    if updated.market_type not in MARKET_TYPES:
        raise ValueError("market_type must be explicitly OTC or FOREX")
    if updated.currency not in {"USD", "NGN"}:
        raise ValueError("currency must be USD or NGN")
    if updated.account_mode not in {"DEMO", "LIVE"}:
        raise ValueError("account_mode must be DEMO or LIVE")
    _finite_positive("max_stake", updated.max_stake)
    _finite_positive("max_instrument_exposure", updated.max_instrument_exposure)
    _finite_positive("daily_loss_limit", updated.daily_loss_limit)
    for name, value in (("fixed_stake", updated.fixed_stake),
                        ("risk_percent", updated.risk_percent)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or value < 0:
            raise ValueError(f"{name} must be finite and nonnegative")
    if not 0 < updated.risk_percent <= 100:
        raise ValueError("risk_percent must be greater than 0 and at most 100")
    if updated.fixed_stake > updated.max_stake:
        raise ValueError("fixed_stake cannot exceed max_stake")
    if updated.max_stake > updated.max_instrument_exposure:
        raise ValueError("max_stake cannot exceed max_instrument_exposure")
    return updated


def set_account_mode(config: MoneyManagementConfig, mode: str) -> MoneyManagementConfig:
    """Set the requested account mode; LIVE remains execution-locked."""
    if mode not in {"DEMO", "LIVE"}:
        raise ValueError("account mode must be DEMO or LIVE")
    return replace(config, account_mode=mode)
