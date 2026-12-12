"""Exercise the public CLI from outside the source checkout."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "tools" / "ferrule_cli.py"


class CliPathsTest(unittest.TestCase):
    def test_bundled_default_is_independent_of_working_directory(self):
        with tempfile.TemporaryDirectory() as work:
            output = subprocess.run(
                [sys.executable, str(CLI), "simulate", "--requests", "3"],
                cwd=work, capture_output=True, text=True, check=False,
            )
        self.assertEqual(output.returncode, 0, output.stderr)
        self.assertIn("NSFNET-14", output.stdout)
        self.assertIn("Total Demands Offered:  3", output.stdout)

    def test_explicit_relative_topology_still_uses_caller_directory(self):
        with tempfile.TemporaryDirectory() as work:
            Path(work, "mine.json").write_text(
                '{"name":"Custom network","nodes":[],"links":[]}', encoding="utf-8"
            )
            output = subprocess.run(
                [sys.executable, str(CLI), "simulate", "--topology", "mine.json"],
                cwd=work, capture_output=True, text=True, check=False,
            )
        self.assertEqual(output.returncode, 0, output.stderr)
        self.assertIn("Custom network", output.stdout)
