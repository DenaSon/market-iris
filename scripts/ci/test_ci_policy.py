import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import os
import subprocess

from ci_policy import classify, changed_paths, gate_errors, route, expected_jobs, proof_matches, reuse_evidence


class RoutingTests(unittest.TestCase):
    def test_docs_only(self):
        self.assertEqual(classify(["README.md", "docs/MVP-02.md", "docs/CI.md"]), ("docs", True))

    def test_test_only(self):
        self.assertEqual(classify(["scripts/ci/test_cost_audit.py", "mql5/Tests/MarketIrisConfigTests.mq5"]), ("verify", False))

    def test_docs_and_tests(self):
        self.assertEqual(classify(["docs/CI.md", "scripts/ci/test_walkforward.py"]), ("offline", True))

    def test_trading_source(self):
        self.assertEqual(classify(["mql5/Experts/MarketIris.mq5"]), ("full", True))

    def test_risk_source(self):
        self.assertEqual(classify(["mql5/Include/MarketIris/Risk/RiskMath.mqh"]), ("full", True))

    def test_ci_and_research_plan(self):
        for path in ["scripts/ci/ci_policy.py", "scripts/ci/evaluation-plan.json",
                     "scripts/ci/walkforward-plan.json", ".github/workflows/verify.yml"]:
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


class SelectiveTests(unittest.TestCase):
    def test_offline_reporting_and_tests(self):
        for path in ("scripts/ci/test_loss_analysis.py","scripts/ci/test_signal_context.py","scripts/ci/test_adx_research.py"):
            self.assertEqual(route([path]),dict(mode="offline",docs=False,gold=False,adx=False,comparison=False,regime=False,breakout=False,pullback=False,data_audit=False))

    def test_shared_validators(self):
        for path in ("scripts/ci/loss_analysis.py","scripts/ci/signal_context.py"):
            self.assertEqual(route([path]),dict(mode="offline",docs=False,gold=True,adx=True,comparison=False,regime=True,breakout=True,pullback=path.endswith("signal_context.py"),data_audit=False))

    def test_docs_checker(self):
        self.assertEqual(classify(["scripts/ci/docs_check.py"]),("offline",True))

    def test_logging(self):
        self.assertEqual(classify(["mql5/Include/MarketIris/Logging/Logger.mqh"]),("verify",False))

    def test_adx_only(self):
        self.assertEqual(route(["scripts/ci/adx_research.py"]),dict(mode="offline",docs=False,gold=False,adx=True,comparison=False,regime=True,breakout=False,pullback=False,data_audit=False))
        self.assertEqual(route([".github/workflows/adx-research.yml"]),dict(mode="offline",docs=False,gold=False,adx=True,comparison=False,regime=False,breakout=False,pullback=False,data_audit=False))

    def test_gold_dependency(self):
        self.assertEqual(route(["scripts/ci/gold_research.py"]),dict(mode="offline",docs=False,gold=True,adx=True,comparison=False,regime=True,breakout=True,pullback=True,data_audit=False))

    def test_regime_only(self):
        self.assertEqual(route(["scripts/ci/regime_research.py",".github/workflows/regime-research.yml"]),
                         dict(mode="offline",docs=False,gold=False,adx=False,comparison=False,regime=True,breakout=False,pullback=False,data_audit=False))

    def test_breakout_only(self):
        self.assertEqual(route(["scripts/ci/breakout_research.py",".github/workflows/breakout-research.yml"]),dict(mode="offline",docs=False,gold=False,adx=False,comparison=False,regime=False,breakout=True,pullback=False,data_audit=False))

    def test_pullback_only(self):
        self.assertEqual(route(["scripts/ci/pullback_research.py",".github/workflows/pullback-research.yml"]),
                         dict(mode="offline",docs=False,gold=False,adx=False,comparison=False,regime=False,breakout=False,pullback=True,data_audit=False))

    def test_data_audit_only(self):
        self.assertEqual(route(["scripts/ci/data_audit.py","scripts/ci/market_structure.py",".github/workflows/data-audit.yml"]),
                         dict(mode="offline",docs=False,gold=False,adx=False,comparison=False,regime=False,breakout=False,pullback=False,data_audit=True))

    def test_shared_runner_and_risk(self):
        for p in ("scripts/ci/backtest-mql5.ps1","mql5/Include/MarketIris/Execution/DemoExecution.mqh",
                  "scripts/ci/cost_audit.py","scripts/ci/ci_policy.py"):
            self.assertEqual(route([p]),dict(mode="full",docs=True,gold=True,adx=True,comparison=True,regime=True,breakout=True,pullback=True,data_audit=True))

    def test_plan_specific(self):
        self.assertEqual(route(["scripts/ci/evaluation-plan.json"]),dict(mode="full",docs=True,gold=False,adx=False,comparison=False,regime=False,breakout=False,pullback=False,data_audit=False))

    def test_union(self):
        self.assertEqual(route(["scripts/ci/adx_research.py","scripts/ci/test-broker-journal.ps1","docs/CI.md"]),
                         dict(mode="verify",docs=True,gold=False,adx=True,comparison=False,regime=True,breakout=False,pullback=False,data_audit=False))


class GateTests(unittest.TestCase):
    def check(self, selected):
        actual=expected_jobs(selected)
        self.assertEqual(gate_errors(selected,actual),[])
        for job,status in actual.items():
            for wrong in ("success","skipped","failure","cancelled",""):
                if wrong!=status:
                    self.assertTrue(gate_errors(selected,{**actual,job:wrong}), (job,wrong))

    def test_routes(self):
        for paths in (["docs/CI.md"],["scripts/ci/loss_analysis.py"],["mql5/Tests/MarketIrisConfigTests.mq5"],
                      ["scripts/ci/adx_research.py"],["scripts/ci/regime_research.py"],["scripts/ci/pullback_research.py"],["scripts/ci/data_audit.py"],["scripts/ci/evaluation-plan.json"],None):
            self.check(route(paths))

    def test_invalid_route(self):
        selected=route(None)
        self.assertTrue(gate_errors({**selected,"mode":"unknown"},expected_jobs(selected)))
        self.assertTrue(gate_errors({**selected,"docs":False},expected_jobs(selected)))
        self.assertTrue(gate_errors({**selected,"adx":"true"},expected_jobs(selected)))

    def test_reuse_gate(self):
        selected=dict(mode="reuse",docs=False,gold=False,adx=False,comparison=False,regime=False,breakout=False,pullback=False,data_audit=False)
        actual=expected_jobs(selected)
        self.assertEqual(gate_errors(selected,actual,"123"),[])
        self.assertTrue(gate_errors(selected,actual))
        self.assertTrue(gate_errors(selected,{**actual,"research":"success"},"123"))


class ReuseTests(unittest.TestCase):
    def fixture(self):
        repo="owner/repo"
        base,head,tree="a"*40,"b"*40,"c"*40
        selected=route(["mql5/Experts/MarketIris.mq5"])
        run=dict(id=1,run_attempt=2,event="pull_request",status="completed",conclusion="success",
                 path=".github/workflows/verify.yml",head_sha=head,head_repository=dict(full_name=repo))
        proof=dict(schema=1,repository=repo,base=base,head=head,tree=tree,tested_sha="d"*40,
                   run_id=1,attempt=2,route=selected,results=expected_jobs(selected))
        return proof,run,repo,base,head,tree,selected

    def test_exact_proof(self):
        self.assertTrue(proof_matches(*self.fixture()))

    def test_wrong_tree_base_attempt_or_gate(self):
        proof,run,*rest=self.fixture()
        for key,value in (("tree","e"*40),("base","e"*40),("attempt",1),("results",{}),("tested_sha","")):
            self.assertFalse(proof_matches({**proof,key:value},run,*rest))
        for key,value in (("event","push"),("conclusion","failure"),("head_repository",{"full_name":"fork/repo"}),("head_sha","e"*40)):
            self.assertFalse(proof_matches(proof,{**run,key:value},*rest))

    def test_no_reuse_for_policy_manual_or_pr(self):
        with patch.dict(os.environ,{"GH_TOKEN":"fixture","GITHUB_REPOSITORY":"owner/repo"}):
            for paths,event in ((["scripts/ci/ci_policy.py"],"push"),(["mql5/Experts/MarketIris.mq5"],"pull_request"),
                                (None,"push"),(["docs/CI.md"],"push"),(["mql5/Experts/MarketIris.mq5"],"workflow_dispatch")):
                self.assertEqual(reuse_evidence(paths,route(paths),event,"a"*40,"b"*40),"")

    def test_reuse_verified_commit_and_fallback(self):
        import json
        proof,run,repo,base,parent,tree,selected=self.fixture()
        head="f"*40
        paths=["mql5/Experts/MarketIris.mq5"]
        def download(args, **kwargs):
            Path(args[args.index("--dir")+1],"proof.json").write_text(json.dumps(proof),encoding="utf-8")
            return b""
        valid=dict(tree=dict(sha=tree),parents=[dict(sha=base),dict(sha=parent)])
        for commit,expected in ((valid,"1"),({**valid,"tree":{"sha":"e"*40}},"")):
            with patch.dict(os.environ,{"GH_TOKEN":"fixture","GITHUB_REPOSITORY":repo}), \
                 patch("ci_policy.git_text",side_effect=[f"{head} {base} {parent}",tree]), \
                 patch("ci_policy.gh_json",side_effect=[{"workflow_runs":[run]},commit]), \
                 patch("ci_policy.subprocess.check_output",side_effect=download):
                self.assertEqual(reuse_evidence(paths,selected,"push",base,head),expected)

    @patch("ci_policy.git_text",return_value="b"*40+" "+"a"*40)
    def test_single_parent_falls_back(self,_):
        with patch.dict(os.environ,{"GH_TOKEN":"fixture","GITHUB_REPOSITORY":"owner/repo"}):
            paths=["mql5/Experts/MarketIris.mq5"]
            self.assertEqual(reuse_evidence(paths,route(paths),"push","a"*40,"b"*40),"")


if __name__ == "__main__":
    unittest.main()
