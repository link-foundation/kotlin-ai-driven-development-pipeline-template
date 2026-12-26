import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import recover


class RecoveryTest(unittest.TestCase):
    def test_checkout_config(self):
        config = "env:\n  GIT_CONFIG_COUNT: '1'\n  GIT_CONFIG_KEY_0: init.defaultBranch\n  GIT_CONFIG_VALUE_0: main"
        # Consumers may only copy the reusable workflow.
        for path in (ROOT / ".github/workflows").glob("*.yml"):
            text = path.read_text()
            if "actions/checkout@" in text:
                self.assertIn(config, text.split("jobs:", 1)[0], path)
        with tempfile.TemporaryDirectory() as cwd:
            env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                       GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="init.defaultBranch", GIT_CONFIG_VALUE_0="main")
            init = subprocess.run(["git", "init"], cwd=cwd, env=env, capture_output=True, check=True)
            self.assertNotIn(b"hint:", init.stderr)
            self.assertEqual(subprocess.check_output(["git", "symbolic-ref", "HEAD"], cwd=cwd), b"refs/heads/main\n")

    def test_required_verdict(self):
        workflow = ROOT / ".github/workflows/kotlin-quality.yml"
        if not workflow.exists():
            self.skipTest("Template workflow lives outside this project")
        verdict = workflow.read_text().split("- name: Check required results", 1)[1]
        script = textwrap.dedent(verdict.split("run: |", 1)[1])
        needs = {job: dict(result="success") for job in
                 ("plan", "docs", "workflow-lint", "dependency-audit", "fast", "test", "docker")}
        needs["plan"]["outputs"] = dict(docs="true", kotlin="true", workflow="true")
        for result in ("abandoned", "cancelled", "skipped", "success"):
            needs["fast"]["result"] = result
            env = dict(os.environ, NEEDS_JSON=json.dumps(needs), BUILD_DOCKER="true", FORCE_CHECKS="false")
            check = subprocess.run(["bash", "-eo", "pipefail", "-c", script], env=env, capture_output=True)
            self.assertEqual(check.returncode, 0 if result == "success" else 1, check.stderr)

    @patch.dict(os.environ, GITHUB_REPOSITORY="a/b")
    @patch("recover.api")
    def test_retry(self, api):
        run = dict(id=5, run_number=4, workflow_id=1, run_attempt=1, status="completed",
                   conclusion="failure", head_branch="topic", head_sha="abcdef", event="pull_request",
                   head_repository={"full_name": "a/b"}, pull_requests=[{"number": 7}],
                   path=".github/workflows/ci.yml")
        job = dict(id=8, name="quality / fast", conclusion="cancelled", steps=[], labels=["ubuntu-24.04"],
                   runner_name="", runner_id=0)
        verdict = dict(name="quality / Pipeline Status", conclusion="failure",
                       steps=[dict(name="Check required results", conclusion="failure")])
        failure = dict(annotation_level="failure", message=recover.SHORTAGE)
        pr = dict(state="open", head=dict(sha="abcdef"))

        def retries(candidate=job, errors=None, status=verdict, latest=run, head=pr, event=run):
            api.reset_mock()
            api.side_effect = [[{"jobs": [status]}, {"jobs": [candidate]}],
                               [[dict(annotation_level="notice")], errors or [failure]],
                               head, [{"workflow_runs": [latest]}], None]
            recover.recover(event)
            return any(c.args == ("actions/runs/5/rerun-failed-jobs", "--method", "POST")
                       for c in api.call_args_list)

        self.assertTrue(retries())
        self.assertTrue(retries(dict(job, conclusion="abandoned")))
        for change in [dict(steps=[{}]), dict(runner_name="host"), dict(conclusion="failure")]:
            self.assertFalse(retries(dict(job, **change)))
        self.assertFalse(retries(errors=[dict(failure, message=recover.SHORTAGE + "!")]))
        self.assertFalse(retries(status=dict(verdict, steps=verdict["steps"] * 2)))
        self.assertFalse(retries(latest=dict(run, run_number=5)))
        self.assertFalse(retries(latest=dict(run, run_attempt=2)))
        self.assertFalse(retries(event=dict(run, run_attempt=3)))
        self.assertFalse(retries(head=dict(pr, head=dict(sha="new"))))
