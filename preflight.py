import sys
import importlib.util
import json
from datetime import datetime, timezone

REQUIRED_PACKAGES = [
    "websockets",
    "requests",
]

def run_preflight():
    results = {}

    for package in REQUIRED_PACKAGES:
        results[package] = (
            importlib.util.find_spec(package) is not None
        )

    report = {
        "project": "SilentMarkets OTC Bridge",
        "status": "READY" if all(results.values()) else "DEPENDENCIES_MISSING",
        "python_version": sys.version,
        "packages": results,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "trading_enabled": False
    }

    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    run_preflight()
