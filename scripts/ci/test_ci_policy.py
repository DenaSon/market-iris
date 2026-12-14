import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import os
import subprocess

from ci_policy import classify, changed_paths, gate_errors


class RoutingTests(unittest.TestCase):
    def test_docs_only(self):
        self.assertEqual(classify(["README.md", "docs/MVP-02.md", "docs/CI.md"]), ("docs", True))

    def test_test_only(self):
        self.assertEqual(classify(["scripts/ci/test_cost_audit.py", "mql5/Tests/MarketIrisConfigTests.mq5"]), ("verify", False))

    def test_docs_and_tests(self):
        self.assertEqual(classify(["docs/CI.md", "scripts/ci/test_walkforward.py"]), ("verify", True))

    def test_trading_source(self):
        self.assertEqual(classify(["mql5/Experts/MarketIris.mq5"]), ("full", True))

    def test_risk_source(self):
        self.assertEqual(classify(["mql5/Include/MarketIris/Risk/RiskMath.mqh"]), ("full", True))

    def test_ci_and_research_plan(self):
        for path in [".github/workflows/docs.yml", "scripts/ci/ci_policy.py", "scripts/ci/evaluation-plan.json",
                     "scripts/ci/walkforward-plan.json", "scripts/ci/docs_check.py"]:
            with self.subTest(path=path):
                self.assertEqual(classify([path]), ("full", True))

    def test_unknown_paths_fail_closed(self):
        for path in ["LICENSE", "scripts/ci/test_new_unreviewed.py", "docs/helper.py", "docs/../README.md", "mql5/Tests/new.mq5"]:
            with self.subTest(path=path):
                self.assertEqual(classify([path]), ("full", True))

    def test_docs_do_not_hide_code_change(self):
        self.assertEqual(classify(["README.md", "scripts/ci/backtest-mql5.ps1"]), ("full", True))

    def test_unavailable_or_empty_diff_is_full(self):
        self.assertEqual(classify(None), ("full", True))
        self.assertEqual(classify([]), ("full", True))

    def test_manual_always_full(self):
        self.assertIsNone(changed_paths("workflow_dispatch", "a" * 40, "b" * 40))

    def test_missing_base(self):
        self.assertIsNone(changed_paths("push", "0" * 40, "b" * 40))
        self.assertIsNone(changed_paths("pull_request", "", "b" * 40))

    @patch("ci_policy.git", side_effect=subprocess.CalledProcessError(1, ["git"]))
    def test_git_failure_requires_full(self, _):
        self.assertEqual(classify(changed_paths("push", "a" * 40, "b" * 40)), ("full", True))

    def test_real_git_diff_includes_rename_source(self):
        # A move from runtime source to docs is not a docs-only change.
        with tempfile.TemporaryDirectory() as tmp:
            original = Path.cwd()
            try:
                os.chdir(tmp)
                def git(*args):
                    return subprocess.check_output(["git", *args], stderr=subprocess.PIPE).decode().strip()
                git("init")
                git("config", "user.email", "ci-test@example.invalid")
                git("config", "user.name", "CI fixture")
                Path("runtime.py").write_text("print('fixture')\n", encoding="utf-8")
                git("add", "runtime.py")
                git("commit", "-m", "base")
                base = git("rev-parse", "HEAD")
                Path("docs").mkdir()
                git("mv", "runtime.py", "docs/moved.md")
                git("commit", "-m", "move")
                head = git("rev-parse", "HEAD")
                paths = changed_paths("push", base, head)
                self.assertEqual(set(paths), {"runtime.py", "docs/moved.md"})
                self.assertEqual(classify(paths), ("full", True))
            finally:
                os.chdir(original)


class GateTests(unittest.TestCase):
    def results(self, docs="success", verify="success", research="success", classify="success"):
        return dict(classify=classify, docs=docs, verify=verify, research=research)

    def test_docs_route_only_expected_skips(self):
        self.assertEqual(gate_errors("docs", "true", self.results(verify="skipped", research="skipped")), [])

    def test_verify_route(self):
        self.assertEqual(gate_errors("verify", "false", self.results(docs="skipped", research="skipped")), [])
        self.assertEqual(gate_errors("verify", "true", self.results(research="skipped")), [])

    def test_full_route(self):
        self.assertEqual(gate_errors("full", "true", self.results()), [])

    def test_required_skip_rejected(self):
        for job in ("docs", "verify", "research"):
            self.assertTrue(gate_errors("full", "true", self.results(**{job: "skipped"})))

    def test_failure_cancel_and_missing_rejected(self):
        for result in ("failure", "cancelled", ""):
            self.assertTrue(gate_errors("full", "true", self.results(research=result)))

    def test_classifier_failure_rejected(self):
        self.assertTrue(gate_errors("docs", "true", self.results(classify="failure", verify="skipped", research="skipped")))

    def test_invalid_route_rejected(self):
        self.assertTrue(gate_errors("unknown", "true", self.results()))
        self.assertTrue(gate_errors("full", "false", self.results(docs="skipped")))
        self.assertTrue(gate_errors("docs", "unknown", self.results()))

    def test_unexpected_execution_rejected(self):
        self.assertTrue(gate_errors("docs", "true", self.results(research="skipped")))


if __name__ == "__main__":
    unittest.main()
