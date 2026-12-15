import os
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

dispatch = runpy.run_path(str(Path(__file__).with_name("public-verification.py")))
launch = dispatch["launch"]


@patch.dict(os.environ, GITHUB_REPOSITORY="fixture/example", GITHUB_SHA="new", PLAN_ONLY="false")
class DispatchTests(unittest.TestCase):
    def test_no_duplicate_work(self):
        for state, status in (("success","Unchanged"), ("failure","Blocked")):
            with patch.dict(launch.__globals__, run=lambda *cmd: (
                '[{"status":"completed","conclusion":"'+state+'","headSha":"old","url":"old"}]'
                if cmd[0]=="gh" else "")):
                self.assertTrue(launch(("fixture",["input"])).startswith(status))

    def test_active(self):
        with patch.dict(launch.__globals__, run=lambda *cmd: '[{"status":"queued","url":"existing"}]'):
            self.assertIn("Active",launch(("fixture",[])))

    def test_changed_head(self):
        def reply(*cmd):
            if cmd[:2]==("gh","run"):
                return "[]"
            if cmd[:2]==("gh","api"):
                return "moved"
            self.fail("unexpected dispatch")
        with patch.dict(launch.__globals__, run=reply):
            with self.assertRaises(RuntimeError):
                launch(("fixture",[]))

    def test_workflows_exist(self):
        root = Path(__file__).resolve().parents[1]/".github/workflows"
        for lane in {**dispatch["LANES"], **dispatch["APPLE"]}:
            self.assertTrue((root/(lane+".yml")).is_file(),lane)

    @patch.dict(os.environ, PLAN_ONLY="true")
    def test_plan_never_launches(self):
        def reply(*cmd):
            if cmd[:2] == ("gh", "run"):
                return "[]"
            self.fail("plan dispatched or tried to mutate state")
        with patch.dict(launch.__globals__, run=reply):
            self.assertTrue(launch(("fixture", [])).startswith("Pending"))

    def test_cancelled_does_not_hide_receipt(self):
        def reply(*cmd):
            if cmd[:2] == ("gh", "run"):
                return ('[{"status":"completed","conclusion":"cancelled"},'
                        '{"status":"completed","conclusion":"success","url":"prior","headSha":"verified"}]')
            if cmd[:4] == ("git", "diff", "--name-only", "verified"):
                return ""
            self.fail("repeated immutable work")
        with patch.dict(launch.__globals__, run=reply):
            self.assertIn("prior", launch(("fixture", [])))

    def test_default_lanes_only_use_linux(self):
        import re
        root = Path(__file__).resolve().parents[1]/".github/workflows"
        self.assertFalse(set(dispatch["APPLE"]).intersection(dispatch["LANES"]))
        for lane in dispatch["LANES"]:
            runners = re.findall(r"^\s*runs-on:\s*(\S+)", (root/(lane+".yml")).read_text(), re.M)
            self.assertTrue(runners and all(r.startswith("ubuntu-") for r in runners), lane)
