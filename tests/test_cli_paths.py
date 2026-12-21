"""Exercise the public CLI from outside the source checkout."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "tools" / "ferrule_cli.py"


class CliPathsTest(unittest.TestCase):
    def test_example_reports_do_not_claim_runtime_verification(self):
        cases = {
            "defrag": ("Example: spectrum defragmentation", "Illustrative service disruption"),
            "otn": ("Example: G.709 framing", "Example framing signal"),
            "protect": ("Example: fiber protection failover", "Illustrative switch time"),
        }
        with tempfile.TemporaryDirectory() as work:
            for command, statements in cases.items():
                with self.subTest(command=command):
                    result = subprocess.run(
                        [sys.executable, str(CLI), command], cwd=work,
                        capture_output=True, text=True, check=False, timeout=10,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    for statement in statements:
                        self.assertIn(statement, result.stdout)
                    self.assertIn("No live measurements or simulation were run.", result.stdout)

    def test_bundled_default_is_independent_of_working_directory(self):
        with tempfile.TemporaryDirectory() as work:
            output = subprocess.run(
                [sys.executable, str(CLI), "simulate", "--requests", "3"],
                cwd=work, capture_output=True, text=True, check=False,
            )
        self.assertEqual(output.returncode, 0, output.stderr)
        self.assertIn("NSFNET-14", output.stdout)
        self.assertRegex(output.stdout, r"Total Demands Offered:\s+3")

    def test_estimate_distinguishes_probability_from_rounded_counts(self):
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run(
                [sys.executable, str(CLI), "simulate", "--load", "65", "--requests", "3"],
                cwd=work, capture_output=True, text=True, check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Analytic traffic estimate", result.stdout)
        self.assertRegex(result.stdout, r"Model blocking probability:\s+0\.04500")
        self.assertRegex(result.stdout, r"Estimated blocked requests:\s+0 \(0\.00%\)")
        self.assertNotIn("Simulation Completed", result.stdout)
        self.assertNotIn("Mean Service Latency", result.stdout)
        self.assertNotIn("Max Link Utilization", result.stdout)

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

    def test_estimate_rejects_invalid_topology_before_printing_results(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, "invalid.json")
            cases = (
                ({"nodes": [], "links": []}, "Topology name must be a nonempty string"),
                ({"name": " ", "nodes": [], "links": []}, "Topology name must be a nonempty string"),
                ({"name": "Broken network"}, "Topology must contain nodes and links arrays"),
                ({"name": "Broken network", "nodes": {}, "links": []},
                 "Topology must contain nodes and links arrays"),
                ({"name": "Broken network", "nodes": [{"id": "A"}, {"id": "B"}],
                  "links": [{"src": "A", "tgt": "B", "length_km": True}]},
                 "length_km must be a number"),
                ({"name": "Broken network", "nodes": [{"id": "A"}],
                  "links": [{"src": "A", "tgt": "B", "length_km": 80}]},
                 "invalid endpoints or length"),
            )
            for topology, diagnostic in cases:
                with self.subTest(topology=topology):
                    path.write_text(json.dumps(topology), encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, str(CLI), "simulate", "--topology", str(path)],
                        cwd=temp, capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                    self.assertIn(diagnostic, result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertEqual(result.stdout, "")

    def test_out_of_range_link_length_is_a_clean_cli_error(self):
        with tempfile.TemporaryDirectory() as work:
            layout = Path(work, "out-of-range.json")
            layout.write_text(json.dumps({
                "name": "Example", "nodes": [{"id": "A"}, {"id": "B"}],
                "links": [{"src": "A", "tgt": "B", "length_km": 10**400}],
            }), encoding="utf-8")
            for command in ("simulate", "topology"):
                with self.subTest(command=command):
                    result = subprocess.run(
                        [sys.executable, str(CLI), command, "--topology", str(layout)],
                        cwd=work, capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn("invalid endpoints or length", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertEqual(result.stdout, "")

    def test_route_validates_numeric_inputs_before_model_execution(self):
        with tempfile.TemporaryDirectory() as work:
            for flag, value, diagnostic in (
                ("--bitrate", "0", "must be a finite, positive bitrate"),
                ("--bitrate", "-2", "must be a finite, positive bitrate"),
                ("--bitrate", "nan", "must be a finite, positive bitrate"),
                ("--bitrate", "inf", "must be a finite, positive bitrate"),
                ("--power", "nan", "must be a finite optical power"),
                ("--power", "inf", "must be a finite optical power"),
            ):
                with self.subTest(flag=flag, value=value):
                    output = subprocess.run(
                        [sys.executable, str(CLI), "route", f"{flag}={value}"],
                        cwd=work, capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(output.returncode, 2, output.stdout + output.stderr)
                    self.assertIn(diagnostic, output.stderr)
                    self.assertNotIn("Traceback", output.stderr)
                    self.assertEqual(output.stdout, "")

    def test_route_reports_optical_model_overflow_without_a_traceback(self):
        with tempfile.TemporaryDirectory() as work:
            output = subprocess.run(
                [sys.executable, str(CLI), "route", "--power=1100"],
                cwd=work, capture_output=True, text=True, check=False, timeout=10,
            )
        self.assertEqual(output.returncode, 2, output.stdout + output.stderr)
        self.assertIn("outside the optical model's numerical range", output.stderr)
        self.assertNotIn("Traceback", output.stderr)
        self.assertEqual(output.stdout, "")

    def test_route_accepts_fractional_bitrate_and_negative_dbm(self):
        with tempfile.TemporaryDirectory() as work:
            output = subprocess.run(
                [sys.executable, str(CLI), "route", "--source", "SEA", "--target", "SCL",
                 "--bitrate=80.5", "--power=-2.25"],
                cwd=work, capture_output=True, text=True, check=False,
            )
        self.assertEqual(output.returncode, 0, output.stderr)
        self.assertIn("(80.5 Gbps)", output.stdout)
        self.assertIn("800.0 km", output.stdout)

    def test_route_uses_weighted_topology_instead_of_inventing_a_distance(self):
        with tempfile.TemporaryDirectory() as work:
            Path(work, "mine.json").write_text(
                '{"nodes":[{"id":"A"},{"id":"B"},{"id":"C"},{"id":"D"}],'
                '"links":[{"src":"A","tgt":"B","length_km":100},'
                '{"src":"C","tgt":"B","length_km":125},'
                '{"src":"A","tgt":"C","length_km":900}]}', encoding="utf-8"
            )
            def route(src, tgt):
                return subprocess.run(
                    [sys.executable, str(CLI), "route", "--topology", "mine.json",
                     "--source", src, "--target", tgt],
                    cwd=work, capture_output=True, text=True, check=False,
                )
            success = route("A", "C")
            self.assertEqual(success.returncode, 0, success.stderr)
            self.assertIn("A -> B -> C", success.stdout)
            self.assertIn("225.0 km", success.stdout)
            self.assertNotIn("(verified)", success.stdout)
            for src, tgt, error in [("A", "D", "No route from A to D"),
                                    ("A", "MISSING", "Unknown topology node: MISSING")]:
                with self.subTest(src=src, tgt=tgt):
                    result = route(src, tgt)
                    self.assertEqual(result.returncode, 2, result.stdout)
                    self.assertIn(error, result.stderr)
                    self.assertEqual(result.stdout, "")

    def test_route_does_not_claim_unreachable_modulation(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work / "long.json").write_text(json.dumps({
                "nodes": [{"id": "A"}, {"id": "B"}],
                "links": [{"src": "A", "tgt": "B", "length_km": 12000}],
            }), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(CLI), "route", "--topology", "long.json",
                 "--source", "A", "--target", "B"],
                cwd=work, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("No feasible modulation", result.stderr)
            self.assertIn("12000.0 km", result.stderr)
            self.assertNotIn("Selected Modulation", result.stdout)

    def test_file_based_commands_reject_missing_and_invalid_json_before_output(self):
        with tempfile.TemporaryDirectory() as work:
            Path(work, "bad.json").write_text('{"name":', encoding="utf-8")
            for command in ("route", "simulate", "topology"):
                for path, diagnostic in (("missing.json", "missing.json"), ("bad.json", "Expecting value")):
                    with self.subTest(command=command, path=path):
                        result = subprocess.run(
                            [sys.executable, str(CLI), command, "--topology", path],
                            cwd=work, capture_output=True, text=True, timeout=10,
                        )
                        self.assertEqual(result.returncode, 2, result.stderr)
                        self.assertIn(diagnostic, result.stderr)
                        self.assertNotIn("Traceback", result.stderr)
                        self.assertEqual(result.stdout, "")

    def test_topology_rejects_bad_links_even_when_not_displayed(self):
        nodes = [{"id": "A"}, {"id": "B"}]
        valid = {"src": "A", "tgt": "B", "length_km": 80}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, "topology.json")
            cases = [
                (nodes, {**valid, "tgt": "UNKNOWN"}, "invalid endpoints or length"),
                (nodes, {**valid, "length_km": -1}, "invalid endpoints or length"),
                (nodes + [{"id": "A"}], valid, "Duplicate topology node"),
            ]
            for vertices, link, diagnostic in cases:
                path.write_text(json.dumps({"nodes": vertices, "links": [valid] * 12 + [link]}),
                                encoding="utf-8")
                with self.subTest(link=link, diagnostic=diagnostic):
                    result = subprocess.run(
                        [sys.executable, str(CLI), "topology", "--topology", str(path)],
                        capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                    self.assertIn(diagnostic, result.stderr)
                    self.assertEqual(result.stdout, "")

    def test_topology_accepts_the_same_length_format_as_route(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, "topology.json")
            path.write_text(json.dumps({
                "nodes": [{"id": "A"}, {"id": "B"}],
                "links": [{"src": "A", "tgt": "B", "length_km": "80.25", "srlgs": [7]}],
            }), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(CLI), "topology", "--topology", str(path)],
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("80.2 km, SRLGs: [7]", result.stdout)

    def test_route_rejects_requests_larger_than_the_entire_grid(self):
        result = subprocess.run(
            [sys.executable, str(CLI), "route", "--source", "SEA", "--target", "SCL",
             "--bitrate", "40000"], capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("requires 461 slots; the C-band grid has 384", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_route_can_render_an_exactly_full_grid(self):
        result = subprocess.run(
            [sys.executable, str(CLI), "route", "--source", "SEA", "--target", "SCL",
             "--bitrate", "33350"], capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("384 contiguous", result.stdout)
        rows = [line for line in result.stdout.splitlines() if line.startswith("  |")]
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(line.split("|")[1] == "@" * 64 for line in rows), rows)

    def test_route_rejects_ambiguous_node_names(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work / "duplicates.json").write_text(json.dumps({
                "nodes": [{"id": "A"}, {"id": "A"}, {"id": "B"}],
                "links": [{"src": "A", "tgt": "B", "length_km": 80}],
            }), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(CLI), "route", "--topology", "duplicates.json",
                 "--source", "A", "--target", "B"],
                cwd=work, capture_output=True, text=True, timeout=10,
            )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("Duplicate topology node: A", result.stderr)
        self.assertEqual(result.stdout, "")
