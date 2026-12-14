"""CI-03: explicit dependency routes and exact-tree post-merge evidence."""
import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

DOC_ROOT = {"README.md", "SECURITY.md"}
SHA = re.compile(r"[0-9a-f]{40}\Z")
EXPERIMENTS = ("gold", "adx", "comparison", "regime", "breakout", "pullback", "data_audit")
JOBS = ("classify", "docs", "offline", "verify", "research", *EXPERIMENTS)
PYTHON_TESTS = {
    "scripts/ci/test_"+name+".py" for name in (
        "adx_research", "ci_policy", "cost_audit", "docs_check", "evaluation_report",
        "gold_research", "loss_analysis", "signal_context", "symbol_comparison",
        "symbol_resolver", "walkforward", "regime_research", "breakout_research", "pullback_research", "data_audit")
}
VERIFY_ONLY = {
    "mql5/Tests/MarketIrisConfigTests.mq5",
    "mql5/Include/MarketIris/Logging/Logger.mqh",
    "scripts/ci/test-broker-journal.ps1",
    "scripts/ci/test-comparison-history-retry.ps1",
    "scripts/ci/verify-mql5.ps1",
}
# Pure fixtures and presentation-only helpers need no broker access.
# Context/position validators are shared research dependencies, not mere presentation.
OFFLINE_ONLY = PYTHON_TESTS
DOC_CHECK = {"scripts/ci/docs_check.py", ".github/workflows/docs.yml"}
TARGETED = {
    "scripts/ci/adx_research.py": {"adx", "regime"},
    ".github/workflows/adx-research.yml": {"adx"},
    "scripts/ci/gold_research.py": {"gold", "adx", "regime", "breakout", "pullback"},
    "scripts/ci/loss_analysis.py": {"gold", "adx", "regime", "breakout"},
    "scripts/ci/signal_context.py": {"gold", "adx", "regime", "breakout", "pullback"},
    ".github/workflows/gold-research.yml": {"gold"},
    "scripts/ci/symbol_comparison.py": set(EXPERIMENTS),
    ".github/workflows/symbol-comparison.yml": {"comparison"},
    "scripts/ci/regime_research.py": {"regime"},
    "scripts/ci/breakout_research.py": {"breakout"},
    ".github/workflows/breakout-research.yml": {"breakout"},
    "scripts/ci/pullback_research.py": {"pullback"},
    ".github/workflows/pullback-research.yml": {"pullback"},
    "scripts/ci/data_audit.py": {"data_audit"},
    "scripts/ci/market_structure.py": {"data_audit"},
    ".github/workflows/data-audit.yml": {"data_audit"},
    ".github/workflows/regime-research.yml": {"regime"},
}
STANDARD = {
    "scripts/ci/evaluation-plan.json": set(),
    "scripts/ci/walkforward-plan.json": {"gold", "adx"},
    "scripts/ci/walkforward.py": {"gold", "adx", "regime", "breakout", "pullback"},
}
REUSE_CONTROL = {
    ".github/workflows/verify.yml", ".github/workflows/research.yml",
    "scripts/ci/ci_policy.py",
    *[f".github/workflows/{name}.yml" for name in
      ("gold-research", "adx-research", "symbol-comparison", "regime-research", "breakout-research", "pullback-research", "data-audit", "docs")],
}


def is_doc(path):
    return path in DOC_ROOT or (
        path.startswith("docs/") and path.endswith(".md")
        and ".." not in PurePosixPath(path).parts
    )


def route(paths):
    if not paths:
        return dict(mode="full", docs=True, **{k: True for k in EXPERIMENTS})
    level = 0
    docs = False
    experiments = set()
    for path in paths:
        if is_doc(path):
            docs = True
        elif path in DOC_CHECK:
            docs = True
            level = max(level, 1)
        elif path in OFFLINE_ONLY:
            level = max(level, 1)
        elif path in VERIFY_ONLY:
            level = max(level, 2)
        elif path in TARGETED:
            level = max(level, 1)
            experiments.update(TARGETED[path])
        elif path in STANDARD:
            level = 3
            experiments.update(STANDARD[path])
        else:
            # Unknown paths, risk/execution/strategy, shared infrastructure,
            # and changes to this gate itself are deliberately comprehensive.
            level = 3
            experiments.update(EXPERIMENTS)
    return dict(mode=("docs", "offline", "verify", "full")[level],
                docs=docs or level in (0, 3),
                **{k: k in experiments for k in EXPERIMENTS})


def classify(paths):
    selected = route(paths)
    return selected["mode"], selected["docs"]


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.PIPE)


def changed_paths(event, base, head):
    if event not in {"pull_request", "push"}:
        return None
    if not SHA.fullmatch(base) or not SHA.fullmatch(head) or base == "0" * 40:
        return None
    try:
        # HEAD is the tested checkout (PR merge commit or pushed commit).
        if git("rev-parse", "HEAD").decode("ascii").strip() != head:
            raise RuntimeError("Unexpected checkout")
        # A missing base, rewritten history or ambiguous comparison needs full CI.
        git("merge-base", "--is-ancestor", base, head)
        raw = git("diff", "--no-ext-diff", "--no-renames", "--ignore-submodules=none",
                  "--name-only", "-z", base, head, "--")
        return [os.fsdecode(path) for path in raw.split(b"\0") if path]
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"CI diff unavailable ({type(exc).__name__}); requiring full suite")
        return None



def expected_jobs(selected):
    mode = selected["mode"]
    return dict(classify="success",
                docs="success" if selected["docs"] else "skipped",
                offline="success" if mode in {"offline","verify","full"} else "skipped",
                verify="success" if mode in {"verify","full"} else "skipped",
                research="success" if mode=="full" else "skipped",
                **{k:"success" if selected[k] else "skipped" for k in EXPERIMENTS})


def gate_errors(selected, results, reuse_run=""):
    mode = selected.get("mode")
    if mode not in {"docs","offline","verify","full","reuse"} or any(
        type(selected.get(k)) is not bool for k in ("docs", *EXPERIMENTS)
    ):
        return ["Invalid CI routing output"]
    if mode in {"docs","full"} and not selected["docs"]:
        return ["Invalid documentation requirement"]
    if mode in {"docs","reuse"} and any(selected[k] for k in EXPERIMENTS):
        return ["Invalid experiment requirement"]
    if mode=="reuse" and (selected["docs"] or not re.fullmatch(r"[1-9][0-9]*", reuse_run)):
        return ["Missing exact-tree reuse evidence"]
    if mode!="reuse" and reuse_run:
        return ["Unexpected reuse evidence"]
    return [f"{job}: expected {status}, got {results.get(job, 'missing')}"
            for job,status in expected_jobs(selected).items() if results.get(job)!=status]


def git_text(*args):
    return git(*args).decode("ascii").strip()


def gh_json(endpoint):
    return json.loads(subprocess.check_output(["gh","api",endpoint], stderr=subprocess.PIPE,timeout=30))


def proof_matches(proof, run, repo, base, parent, tree, selected):
    if not isinstance(proof, dict):
        return False
    tested = proof.get("tested_sha","")
    return (isinstance(tested,str) and bool(SHA.fullmatch(tested)) and
            run.get("event")=="pull_request" and run.get("status")=="completed" and
            run.get("conclusion")=="success" and
            run.get("path") in {".github/workflows/verify.yml"} and
            (run.get("head_repository") or {}).get("full_name")==repo and
            run.get("head_sha")==parent and
            proof == dict(schema=1, repository=repo, base=base, head=parent,
                          tree=tree, tested_sha=tested, run_id=run["id"],
                          attempt=run["run_attempt"], route=selected,
                          results=expected_jobs(selected)))


def reuse_evidence(paths, selected, event, base, head):
    # Optimization only: any unavailable/mismatched evidence falls back to
    # executing the ordinary route. No credentials in artifacts.
    if event!="push" or not paths or selected["mode"]=="docs" or set(paths)&REUSE_CONTROL:
        return ""
    if not os.getenv("GH_TOKEN") or not os.getenv("GITHUB_REPOSITORY"):
        return ""
    repo=os.environ["GITHUB_REPOSITORY"]
    try:
        parts=git_text("rev-list","--parents","-n","1",head).split()
        if len(parts)!=3 or parts[0]!=head or parts[1]!=base:
            return ""
        parent=parts[2]
        tree=git_text("rev-parse",head+"^{tree}")
        runs=gh_json(f"repos/{repo}/actions/workflows/verify.yml/runs?event=pull_request&head_sha={parent}&status=success&per_page=20")
        for run in runs.get("workflow_runs",[]):
            if (run.get("head_sha")!=parent or run.get("conclusion")!="success" or
                run.get("event")!="pull_request" or (run.get("head_repository") or {}).get("full_name")!=repo):
                continue
            with tempfile.TemporaryDirectory() as folder:
                try:
                    subprocess.check_output(["gh","run","download",str(run["id"]),
                        "--repo",repo,"--name",f"ci-proof-{run['run_attempt']}","--dir",folder],
                        stderr=subprocess.PIPE,timeout=60)
                    proof=json.loads((Path(folder)/"proof.json").read_text(encoding="utf-8"))
                    if proof_matches(proof,run,repo,base,parent,tree,selected):
                        # Verify the retained tested commit itself, not just its JSON claim.
                        tested=gh_json(f"repos/{repo}/git/commits/{proof['tested_sha']}")
                        if (tested.get("tree",{}).get("sha")==tree and
                            [v.get("sha") for v in tested.get("parents",[])]==[base,parent]):
                            return str(run["id"])
                except (OSError,ValueError,KeyError,subprocess.SubprocessError):
                    continue
    except (OSError,ValueError,KeyError,subprocess.SubprocessError):
        print("Exact-tree reuse unavailable; executing required stages")
    return ""


def env_route():
    mode=os.getenv("CI_MODE","")
    flags={k:os.getenv("CI_"+k.upper(),"") for k in ("docs",*EXPERIMENTS)}
    return dict(mode=mode, **{k: {"true":True,"false":False}.get(v) for k,v in flags.items()})


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=("classify","gate"))
    args=parser.parse_args()
    if args.command=="classify":
        event,base,head=[os.getenv(k,"") for k in ("CI_EVENT","CI_BASE","CI_HEAD")]
        paths=changed_paths(event,base,head)
        selected=route(paths)
        reuse=reuse_evidence(paths,selected,event,base,head)
        if reuse:
            selected=dict(mode="reuse",docs=False,**{k:False for k in EXPERIMENTS})
        print(f"CI ROUTE: {selected}; reused PR run={reuse or 'none'}")
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as file:
            for k,v in selected.items():
                file.write(f"{k}={str(v).lower()}\n")
            file.write(f"reuse_run={reuse}\n")
        return
    selected=env_route()
    results={job:os.getenv(job.upper()+"_RESULT","") for job in JOBS}
    reuse=os.getenv("CI_REUSE_RUN","")
    errors=gate_errors(selected,results,reuse)
    lines=["## CI integration gate","",f"Route: **{selected['mode']}**","",
           "| Stage | Actual result |","| --- | --- |"]
    lines += [f"| {job} | {result or 'missing'} |" for job,result in results.items()]
    lines += ["","Skipped stages are not executed tests."]
    if reuse:
        lines += [f"Exact-tree evidence reused from successful PR run {reuse}."]
    lines += errors if errors else ["All required stages succeeded or were explicitly routed out."]
    summary="\n".join(lines)+"\n"
    print(summary)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as file:
            file.write(summary)
    if errors:
        raise SystemExit(1)
    # Publish proof only for trusted PRs, never push, manual or fork runs.
    if os.getenv("CI_PROOF_TRUSTED")=="true" and selected["mode"]!="reuse":
        proof=dict(schema=1,repository=os.environ["GITHUB_REPOSITORY"],
                   base=os.environ["CI_PR_BASE"],head=os.environ["CI_PR_HEAD"],
                   tree=git_text("rev-parse","HEAD^{tree}"),tested_sha=git_text("rev-parse","HEAD"),
                   run_id=int(os.environ["GITHUB_RUN_ID"]),attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]),
                   route=selected,results=results)
        Path("ci-proof").mkdir(exist_ok=True)
        Path("ci-proof/proof.json").write_text(json.dumps(proof,sort_keys=True)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
