"""The declared MIT license must accompany every source checkout."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]

class LicenseContract(unittest.TestCase):
    def test_declared_license_is_in_source(self):
        path=ROOT/"LICENSE"
        self.assertTrue(path.is_file(), "README declares MIT but source license is missing")
        text=path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("MIT License\n"))
        self.assertIn("Copyright (c) 2026 Aneesh Krishna", text)
        self.assertIn("Permission is hereby granted, free of charge",text)
        self.assertIn("The above copyright notice and this permission notice",text)
        self.assertIn('THE SOFTWARE IS PROVIDED "AS IS"',text)
        self.assertIn("IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE",text)
