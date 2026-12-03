"""Closed-candle quality checks; timestamps are explicitly candle OPEN times."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math

from .models import MarketType


class CandleQualityGate:
    """Validate OHLC shape, timeframe alignment, closure and duplicate identity."""

    def __init__(self, *, max_closed_age: timedelta = timedelta(minutes=5)) -> None:
        if max_closed_age.total_seconds() <= 0:
            raise ValueError("max_closed_age must be positive")
        self.max_closed_age = max_closed_age
        self._seen: set[tuple[str, str, str, int]] = set()

    def accept(
        self,
        *,
        market_type: MarketType,
        symbol: str,
        open_time: datetime,
        timeframe_seconds: int,
        open: float,
        high: float,
        low: float,
        close: float,
        volume: float | None = None,
        received_at: datetime | None = None,
    ) -> bool:
        if not isinstance(market_type, MarketType):
            raise ValueError("market_type must be explicitly declared")
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("symbol must be non-empty")
        if not isinstance(open_time, datetime) or open_time.tzinfo is None:
            raise ValueError("open_time must be timezone-aware")
        if isinstance(timeframe_seconds, bool) or not isinstance(timeframe_seconds, int) or timeframe_seconds <= 0:
            raise ValueError("timeframe_seconds must be a positive integer")

        prices = (open, high, low, close)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)) for v in prices):
            raise ValueError("OHLC values must be finite numbers")
        o, h, l, c = map(float, prices)
        if h < max(o, l, c) or l > min(o, h, c):
            raise ValueError("inconsistent OHLC values")
        if volume is not None:
            if isinstance(volume, bool) or not isinstance(volume, (int, float)) or not math.isfinite(float(volume)) or volume < 0:
                raise ValueError("volume must be finite and nonnegative")

        now = received_at or datetime.now(timezone.utc)
        if not isinstance(now, datetime) or now.tzinfo is None:
            raise ValueError("received_at must be timezone-aware")
        start = open_time.astimezone(timezone.utc)
        epoch = start.timestamp()
        if epoch % timeframe_seconds != 0:
            raise ValueError("candle open_time is not aligned to its timeframe")
        close_time = start + timedelta(seconds=timeframe_seconds)
        if close_time > now.astimezone(timezone.utc):
            raise ValueError("unfinished candle rejected")
        if now.astimezone(timezone.utc) - close_time > self.max_closed_age:
            raise ValueError("stale candle rejected")

        key = (market_type.value, symbol.strip().upper(), start.isoformat(), timeframe_seconds)
        if key in self._seen:
            raise ValueError("duplicate candle rejected")
        self._seen.add(key)
        return True
