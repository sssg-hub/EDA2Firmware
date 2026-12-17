import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from run_probe import build_report


class ProbeTests(unittest.TestCase):
    def test_probe_reports_missing_project_and_tools_without_failing(self):
        with tempfile.TemporaryDirectory() as directory:
            report = build_report(Path(directory), commands=["definitely-not-installed"])
        self.assertEqual(report["candidate_files"], [])
        self.assertFalse(report["commands"]["definitely-not-installed"]["found"])
        self.assertTrue(any("does not parse" in note for note in report["notes"]))


if __name__ == "__main__":
    unittest.main()

