"""Route feasibility is enforced at the northbound API boundary."""
import io
import json
import unittest
from unittest.mock import patch

from tools.server import FerruleRpcHandler


class RouteTest(unittest.TestCase):
    def request(self, payload):
        body = json.dumps(payload).encode()
        handler = object.__new__(FerruleRpcHandler)
        handler.path = "/api/v1/route"
        handler.headers = {"Content-Length": str(len(body))}
        handler.rfile = io.BytesIO(body)
        answers = []
        handler._send_json = lambda code, data: answers.append((code, data))
        handler.do_POST()
        self.assertEqual(len(answers), 1)
        return answers[0]

    def test_invalid_distance_or_rate(self):
        for field in ("distance_km", "bitrate_gbps"):
            for value in (0, -1, True, float("nan"), float("inf")):
                with self.subTest(field=field, value=value):
                    code, data = self.request({field: value})
                    self.assertEqual(code, 400, data)

    def test_no_feasible_modulation_is_not_provisioned(self):
        code, data = self.request({"distance_km": 6000})
        self.assertEqual(code, 422, data)
        with patch("tools.server.OpticalPhysicsBridge.evaluate_gsnr_db", return_value=6):
            code, data = self.request({"distance_km": 100})
            self.assertEqual(code, 422, data)

    def test_spectrum_capacity_is_enforced(self):
        code, data = self.request({"distance_km": 100, "bitrate_gbps": 100000})
        self.assertEqual(code, 422, data)
        code, data = self.request({"distance_km": 100, "bitrate_gbps": 100})
        self.assertEqual(code, 200, data)
        self.assertTrue(2 <= data["slots_allocated"] <= 384)
