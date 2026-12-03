"""Non-network project preflight checks.

This script verifies the local Python environment and project package only. It
never attempts to authenticate or connect to a broker, and readiness does not
mean market data or OTC availability has been verified.
"""

from __future__ import annotations

import importlib.util
import json
import logging
import sys
from pathlib import Path
from typing import Any

logger = logging.getLogger("silentmarkets.preflight")
ROOT = Path(__file__).resolve().parent


def run_preflight() -> int:
    """Print a machine-readable report and return a process exit status."""
    checks: dict[str, bool] = {
        "python_supported": sys.version_info >= (3, 10),
        "project_structure": all(
            (ROOT / path).is_file()
            for path in (
                "pyproject.toml",
                "src/silentmarkets_bridge/__init__.py",
                "src/silentmarkets_bridge/models.py",
                "src/silentmarkets_bridge/storage.py",
            )
        ),
    }
    try:
        checks["package_importable"] = (
            importlib.util.find_spec("silentmarkets_bridge") is not None
        )
    except (ImportError, ModuleNotFoundError, ValueError):
        checks["package_importable"] = False

    ready = all(checks.values())
    report: dict[str, Any] = {
        "project": "SilentMarkets OTC Bridge",
        "status": "PREFLIGHT_OK" if ready else "PREFLIGHT_FAILED",
        "python_version": sys.version,
        "checks": checks,
        "broker_connection_attempted": False,
        "otc_data_verified": False,
        "trading_enabled": False,
    }
    print(json.dumps(report, indent=2))
    if not ready:
        logger.error("Preflight failed; see the checks in the JSON report.")
    return 0 if ready else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR)
    raise SystemExit(run_preflight())
