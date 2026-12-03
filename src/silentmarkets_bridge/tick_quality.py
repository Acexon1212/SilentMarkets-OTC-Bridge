"""Tick quality gate for freshness and duplicate suppression.

The gate is deliberately transport-agnostic. Callers must provide an explicit
market type and a trusted receive time; it does not infer OTC/Forex from symbols.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
import math

from .models import MarketType


class TickQualityGate:
    """Reject stale/future ticks and suppress exact repeated observations."""

    def __init__(
        self,
        *,
        max_age: timedelta = timedelta(seconds=15),
        max_future_skew: timedelta = timedelta(seconds=2),
        duplicate_capacity: int = 20_000,
    ) -> None:
        if max_age.total_seconds() <= 0:
            raise ValueError("max_age must be positive")
        if max_future_skew.total_seconds() < 0:
            raise ValueError("max_future_skew cannot be negative")
        if duplicate_capacity < 1:
            raise ValueError("duplicate_capacity must be at least 1")
        self.max_age = max_age
        self.max_future_skew = max_future_skew
        self.duplicate_capacity = duplicate_capacity
        self._seen: set[tuple[str, str, str, float]] = set()
        self._order: deque[tuple[str, str, str, float]] = deque()

    def accept(
        self,
        *,
        market_type: MarketType,
        symbol: str,
        timestamp: datetime,
        price: float,
        received_at: datetime | None = None,
    ) -> bool:
        """Return True for a fresh, nonduplicate tick; otherwise raise ValueError."""
        if not isinstance(market_type, MarketType):
            raise ValueError("market_type must be explicitly declared")
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("symbol must be non-empty")
        if not isinstance(timestamp, datetime) or timestamp.tzinfo is None:
            raise ValueError("timestamp must be timezone-aware")
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            raise ValueError("price must be finite and positive")
        price = float(price)
        if not math.isfinite(price) or price <= 0:
            raise ValueError("price must be finite and positive")

        now = received_at or datetime.now(timezone.utc)
        if not isinstance(now, datetime) or now.tzinfo is None:
            raise ValueError("received_at must be timezone-aware")
        age = now - timestamp
        if age > self.max_age:
            raise ValueError("stale tick rejected")
        if age < -self.max_future_skew:
            raise ValueError("future-dated tick rejected")

        key = (market_type.value, symbol.strip().upper(), timestamp.astimezone(timezone.utc).isoformat(), price)
        if key in self._seen:
            raise ValueError("duplicate tick rejected")
        self._seen.add(key)
        self._order.append(key)
        if len(self._order) > self.duplicate_capacity:
            expired = self._order.popleft()
            self._seen.discard(expired)
        return True
