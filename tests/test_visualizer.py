import unittest

from tools.visualizer import TerminalVisualizer


class SpectrumHeatmapTests(unittest.TestCase):
    def test_rejects_invalid_dimensions(self):
        for slots, width in (([True] * 383, 64), ([True] * 385, 64),
                             ([True] * 384, 0), ([True] * 384, 97)):
            with self.subTest(length=len(slots), width=width):
                with self.assertRaises(ValueError):
                    TerminalVisualizer.render_spectrum_heatmap(slots, width)

    def test_valid_widths_preserve_exact_free_and_occupied_rows(self):
        slots = [True] * 96 + [False] * 96 + [True] * 192
        for width in (1, 64, 96):
            with self.subTest(width=width):
                lines = TerminalVisualizer.render_spectrum_heatmap(slots, width).splitlines()
                rows = [line.split("|")[1] for line in lines if line.startswith("  |")]
                self.assertEqual(rows, ["." * width, "@" * width, "." * width, "." * width])

    def test_last_slot_is_never_lost_to_rounding(self):
        slots = [True] * 383 + [False]
        for width in range(1, 97):
            with self.subTest(width=width):
                lines = TerminalVisualizer.render_spectrum_heatmap(slots, width).splitlines()
                rows = [line.split("|")[1] for line in lines if line.startswith("  |")]
                self.assertNotEqual(rows[-1][-1], ".")
