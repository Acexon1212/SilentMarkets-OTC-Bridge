"""SilentMarkets market-data separation foundation."""

__version__ = "0.1.0"

from .chipa_adapter import ChipaMarketDataAdapter
from .models import MarketRecord, MarketType
from .storage import JsonlMarketStore

__all__ = [
    "ChipaMarketDataAdapter",
    "JsonlMarketStore",
    "MarketRecord",
    "MarketType",
    "__version__",
]
