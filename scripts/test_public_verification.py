import os
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

dispatch = runpy.run_path(str(Path(__file__).with_name("public-verification.py")))
launch = dispatch["launch"]


@patch.dict(os.environ, GITHUB_REPOSITORY="fixture/example", GITHUB_SHA="new")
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
