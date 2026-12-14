"""Conservative CI routing and final merge gate. Standard library only."""
import argparse
import os
import re
import subprocess
from pathlib import PurePosixPath

DOC_ROOT = {"README.md", "SECURITY.md"}
TEST_ONLY = {
    "mql5/Tests/MarketIrisConfigTests.mq5",
    "scripts/ci/test-broker-journal.ps1",
    "scripts/ci/test_symbol_resolver.py",
    "scripts/ci/test_evaluation_report.py",
    "scripts/ci/test_cost_audit.py",
    "scripts/ci/test_walkforward.py",
    "scripts/ci/test_ci_policy.py",
    "scripts/ci/test_docs_check.py",
}
SHA = re.compile(r"[0-9a-f]{40}\Z")


def is_doc(path):
    return path in DOC_ROOT or (
        path.startswith("docs/") and path.endswith(".md")
        and ".." not in PurePosixPath(path).parts
    )


def classify(paths):
    """Unknown paths, missing diff and empty diff require the complete suite."""
    if not paths:
        return "full", True
    if all(is_doc(path) for path in paths):
        return "docs", True
    if all(is_doc(path) or path in TEST_ONLY for path in paths):
        return "verify", any(is_doc(path) for path in paths)
    return "full", True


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


def gate_errors(mode, docs, results):
    if results["classify"] != "success":
        return ["Classification did not succeed"]
    if mode not in {"docs", "verify", "full"} or docs not in {"true", "false"}:
        return ["Invalid CI routing output"]
    if mode in {"docs", "full"} and docs != "true":
        return ["Invalid documentation requirement"]
    expected = {
        "docs": "success" if docs == "true" else "skipped",
        "verify": "success" if mode in {"verify", "full"} else "skipped",
        "research": "success" if mode == "full" else "skipped",
    }
    return [
        f"{job}: expected {status}, got {results[job]}"
        for job, status in expected.items() if results[job] != status
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("classify", "gate"))
    args = parser.parse_args()
    if args.command == "classify":
        paths = changed_paths(os.getenv("CI_EVENT", ""), os.getenv("CI_BASE", ""), os.getenv("CI_HEAD", ""))
        mode, docs = classify(paths)
        flag = str(docs).lower()
        print(f"CI ROUTE: {mode}; docs={flag}; changed_paths={len(paths) if paths is not None else 'unknown'}")
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
            file.write(f"mode={mode}\ndocs={flag}\n")
        return
    mode, docs = os.getenv("CI_MODE", ""), os.getenv("CI_DOCS", "")
    results = {job: os.getenv(job.upper() + "_RESULT", "") for job in ("classify", "docs", "verify", "research")}
    errors = gate_errors(mode, docs, results)
    lines = ["## CI integration gate", "", f"Route: **{mode or 'unknown'}**", "",
             "| Stage | Actual result |", "| --- | --- |"]
    for job, result in results.items():
        lines.append(f"| {job} | {result or 'missing'} |")
    lines += ["", "Skipped stages are not executed tests.", ""]
    lines += errors if errors else ["All required stages succeeded."]
    summary = "\n".join(lines) + "\n"
    print(summary)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as file:
            file.write(summary)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
