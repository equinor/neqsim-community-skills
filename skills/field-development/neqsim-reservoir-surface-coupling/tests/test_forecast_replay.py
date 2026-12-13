"""Test annual replay without requiring a JVM or an OPM installation."""

import json
import tempfile
import unittest
from pathlib import Path

from reservoir_surface_coupling.summary import replay_forecast


class ReplayTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "annual.csv"
        self.path.write_text(
            "year,FOPR_Sm3_d,FWPR_Sm3_d,FGPR_Sm3_d,FPR_bara\n"
            "2030,75,25,900,210\n2031,0,0,0,190\n"
        )
        self.model = {"years": [{"year": 2030, "liftHead_bar": 8, "wax_C": 10}]}

    def replay(self, overall="success", **changes):
        def runner(payload):
            first, last = json.loads(payload)["years"]
            first.update(
                status="feasible",
                pressureMargin_bar=3,
                arrival_bara=40,
                arrival_C=12,
                arrivalWaxMargin_C=2,
            )
            first.update(changes)
            if first["status"] == "unresolved":
                first = {**json.loads(payload)["years"][0], "status": "unresolved"}
            last["status"] = "shut_in"
            return json.dumps({"status": overall, "years": [first, last]})

        return replay_forecast(self.path, "study", self.model, runner)

    def test_controls_and_shut_in(self):
        result = self.replay()
        first, last = result["response"]["years"]
        self.assertEqual(first["liftHead_bar"], 8)
        self.assertEqual(first["waterCut"], 0.25)
        self.assertEqual(last["status"], "shut_in")
        self.assertNotIn("wax_C", last)
        self.assertNotIn("arrival_C", result["request"]["years"][0])

    def test_unmatched_control(self):
        self.model["years"][0]["year"] = 2029
        with self.assertRaisesRegex(ValueError, "Unmatched"):
            self.replay()

    def test_bad_response(self):
        for change in [
            {"year": 2029},
            {"arrival_C": None},
            {"pressureMargin_bar": -2},
            {"arrivalWaxMargin_C": None},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.replay(**change)

    def test_retain_partial_and_infeasible(self):
        partial = self.replay("partial", status="unresolved")
        self.assertEqual(partial["response"]["status"], "partial")
        result = self.replay(
            status="infeasible", limitingElement="inflow", pressureMargin_bar=-1
        )
        self.assertEqual(result["response"]["years"][0]["status"], "infeasible")
