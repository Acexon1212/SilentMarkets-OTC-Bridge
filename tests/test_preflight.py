import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import preflight


class PreflightTests(unittest.TestCase):
    def test_reports_local_status_without_claiming_live_capability(self):
        source_path = str(Path(__file__).resolve().parents[1] / "src")
        with patch.object(sys, "path", [source_path, *sys.path]), contextlib.redirect_stdout(io.StringIO()) as output:
            exit_code = preflight.run_preflight()

        report = json.loads(output.getvalue())
        self.assertEqual(exit_code, 0)
        self.assertEqual(report["status"], "PREFLIGHT_OK")
        self.assertTrue(all(report["checks"].values()))
        self.assertFalse(report["broker_connection_attempted"])
        self.assertFalse(report["otc_data_verified"])
        self.assertFalse(report["trading_enabled"])

    def test_returns_failure_when_package_is_not_importable(self):
        with patch.object(preflight.importlib.util, "find_spec", return_value=None), contextlib.redirect_stdout(io.StringIO()):
            exit_code = preflight.run_preflight()
        self.assertEqual(exit_code, 1)


if __name__ == "__main__":
    unittest.main()
