"""Frozen research selection. No trading calls or automatic strategy promotion."""
import argparse
import csv
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path

from cost_audit import audit_case
from evaluation_report import load_json

CONTROL = dict(name="signal-only", execution=0, fast=9, slow=21)
BASELINE = dict(name="baseline", execution=1, fast=9, slow=21)
CANDIDATES = [(7, 18), (9, 21), (12, 26), (15, 35)]
MODEL = "every_tick_generated"
COMMON = {
    "canonical_symbol": "EURUSD", "timeframe": "PERIOD_M15", "currency": "USD",
    "deposit": 10000, "leverage": 100, "model": MODEL, "execution_mode": "no_delay",
    "risk_pct": 0.5, "daily_loss_pct": 2, "max_lots": 0.1, "stop_atr": 2,
    "reward_ratio": 2,
}


def date(value):
    return datetime.strptime(value, "%Y.%m.%d")


def validate_plan(plan):
    if plan["schema"] != 1 or plan["model"] != MODEL:
        raise ValueError("Invalid research plan")
    expected = [dict(name=f"ema-{a}-{b}", execution=1, fast=a, slow=b) for a, b in CANDIDATES]
    if plan["candidates"] != expected:
        raise ValueError("Frozen candidate set changed")
    if plan["eligibility"] != dict(minimum_trades=20, maximum_equity_drawdown_pct=5, positive_net_profit=True):
        raise ValueError("Frozen eligibility policy changed")
    if [f["id"] for f in plan["folds"]] != ["fold-01", "fold-02"]:
        raise ValueError("Unexpected fold set")
    windows = []
    for index, fold in enumerate(plan["folds"], 1):
        for kind, role in (("train", "walk-forward-training"), ("forward", "walk-forward-evaluation")):
            w = fold[kind]
            if w["id"] != f"wf-{kind}-{index:02d}" or w["role"] != role:
                raise ValueError("Unexpected research window identity")
            windows.append(w)
    if plan["final"]["id"] != "wf-final" or plan["final"]["role"] != "reserved-final-evaluation":
        raise ValueError("Unexpected final window")
    windows.append(plan["final"])
    previous = date("2025.03.29")
    for w in windows:
        start, end = date(w["from"]), date(w["to"])
        if start < previous or end <= start or end > date("2026.12.07"):
            raise ValueError("Overlapping, observed or invalid research intervals")
        if start.weekday() != 0 or end.weekday() != 5:
            raise ValueError("Research windows must start Monday and end Saturday exclusive")
        previous = end


def spec(window, scenarios):
    return {"schema": 1, "windows": [window], "scenarios": scenarios}


def training_specs(plan):
    validate_plan(plan)
    return [spec(f["train"], [CONTROL, *plan["candidates"]]) for f in plan["folds"]]


def load_window(reports, run_spec, commit, *, audit=True):
    w = run_spec["windows"][0]
    directory = reports / "runs" / w["id"]
    rows = load_json(directory / "summary.json")
    return validate_rows(rows, run_spec, commit, directory if audit else None)


def validate_rows(rows, run_spec, commit, directory=None, *, expected_context=None, allow_no_trade=False):
    w = run_spec["windows"][0]
    cases = run_spec["scenarios"]
    if len(rows) != len(cases) or [r["scenario"] for r in rows] != [c["name"] for c in cases]:
        raise ValueError("Incomplete or unexpected research matrix")
    result = []
    history = None
    environment = None
    seen = set()
    for row, case in zip(rows, cases):
        expected = {
            **COMMON, **(expected_context or {}), "source_commit": commit, "window": w["id"], "window_role": w["role"],
            "from_requested": w["from"], "to_requested_exclusive": w["to"],
            "fast_ema": case["fast"], "slow_ema": case["slow"],
        }
        if any(row[k] != value for k, value in expected.items()) or row["execution_enabled"] is not bool(case["execution"]):
            raise ValueError("Research evidence mismatch")
        if row["run_id"] in seen:
            raise ValueError("Duplicate research run ID")
        seen.add(row["run_id"])
        env = tuple(row[k] for k in ("server", "symbol", "compiler_version"))
        cov = tuple(row[k] for k in ("ticks", "first_tick_server_time", "last_tick_server_time"))
        if environment is None:
            environment = env
            history = cov
        if env != environment or cov != history or row["ticks"] < 1000:
            raise ValueError("Research history or environment mismatch")
        first = datetime.strptime(cov[1], "%Y-%m-%d %H:%M:%S")
        last = datetime.strptime(cov[2], "%Y-%m-%d %H:%M:%S")
        start, end = date(w["from"]), date(w["to"])
        if not (start <= first < last <= end and (first-start).total_seconds() <= 86400 and (end-last).total_seconds() <= 172800):
            raise ValueError("Incomplete research history coverage")
        if not all(math.isfinite(row[k]) for k in ("net_profit", "max_equity_drawdown_pct", "expectancy")) or row["max_equity_drawdown_pct"] < 0:
            raise ValueError("Invalid research statistics")
        if not case["execution"]:
            if row["trades"] or row["deals"] or abs(row["net_profit"]) > 1e-6:
                raise ValueError("Inactive scenario traded")
        elif allow_no_trade and row["trades"] == 0:
            if row["deals"] or abs(row["net_profit"]) > 1e-6:
                raise ValueError("No-trade scenario contains activity")
        elif row["trades"] < 1 or row["deals"] < 2:
            raise ValueError("Execution path not exercised")
        if directory is not None:
            row = audit_case(directory / case["name"], row)
        result.append(row)
    return result


def eligible(row, policy):
    return (
        row["trades"] >= policy["minimum_trades"]
        and row["max_equity_drawdown_pct"] <= policy["maximum_equity_drawdown_pct"]
        and row["net_profit"] > 0
    )


def choose(training, plan):
    """Only receives the relevant training matrices; no evaluation inputs."""
    policy = plan["eligibility"]
    ranks = []
    for candidate in plan["candidates"]:
        rows = [next(r for r in matrix if r["scenario"] == candidate["name"]) for matrix in training]
        ranks.append({
            **candidate,
            "eligible": all(eligible(r, policy) for r in rows),
            "training_net_usd": round(sum(r["net_profit"] for r in rows), 8),
            "worst_training_drawdown_pct": max(r["max_equity_drawdown_pct"] for r in rows),
            "training_trades": sum(r["trades"] for r in rows),
        })
    # Equal-sized independent deposits; sum is a research ranking, not compounded P/L.
    ranks.sort(key=lambda r: (not r["eligible"], -r["training_net_usd"],
                              r["worst_training_drawdown_pct"], r["fast"], r["slow"]))
    chosen = next((r["name"] for r in ranks if r["eligible"]), None)
    return {"chosen": chosen, "ranking": ranks, "training_only": True}


def decision_specs(plan, decisions):
    windows = [f["forward"] for f in plan["folds"]] + [plan["final"]]
    result = []
    for w, decision in zip(windows, decisions):
        selected = next((c for c in plan["candidates"] if c["name"] == decision["chosen"]), None)
        chosen = {**(selected if selected is not None else CONTROL), "name": "selected"}
        result.append(spec(w, [CONTROL, BASELINE, chosen]))
    return result


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def lock_object(plan, training, commit, hashes):
    decisions = [choose([rows], plan) for rows in training] + [choose(training, plan)]
    return {
        "schema": 1, "source_commit": commit, "model": MODEL, "plan": plan,
        "training_hashes": hashes, "decisions": decisions,
        "evaluation_specs": decision_specs(plan, decisions),
        "automatic_promotion": False,
    }


def training_evidence(plan, reports, commit):
    matrices = []
    hashes = {}
    for run_spec in training_specs(plan):
        window = run_spec["windows"][0]["id"]
        directory = reports / "runs" / window
        matrices.append(load_window(reports, run_spec, commit))
        # Bind the lock to native evidence as well as validated summaries.
        for path in [directory / "summary.json", *sorted(directory.rglob("audit-*.csv")),
                     *sorted(directory.rglob("native-statistics.csv")), *sorted(directory.rglob("*.htm")),
                     *sorted(directory.rglob("history-evidence.log"))]:
            hashes[path.relative_to(reports).as_posix()] = digest(path)
    return matrices, hashes


def write_specs(directory, specs):
    directory.mkdir(parents=True, exist_ok=True)
    for s in specs:
        write_json(directory / (s["windows"][0]["id"] + ".json"), s)


def summarize(plan, reports, commit):
    training, hashes = training_evidence(plan, reports, commit)
    locked = load_json(reports / "selection-lock.json")
    expected = lock_object(plan, training, commit, hashes)
    if locked != expected:
        raise ValueError("Selection lock changed or training evidence mutated")
    results = []
    seen = set()
    env = None
    for matrix in training:
        for row in matrix:
            if row["run_id"] in seen:
                raise ValueError("Duplicate run across research windows")
            seen.add(row["run_id"])
            current = tuple(row[k] for k in ("server", "symbol", "compiler_version"))
            if env is None:
                env = current
            if current != env:
                raise ValueError("Cross-window research environment changed")
    for run_spec, decision in zip(locked["evaluation_specs"], locked["decisions"]):
        window = run_spec["windows"][0]
        if load_json(reports / "evaluation-specs" / (window["id"] + ".json")) != run_spec:
            raise ValueError("Evaluation specification differs from locked selection")
        rows = load_window(reports, run_spec, commit)
        for row in rows:
            if row["run_id"] in seen or tuple(row[k] for k in ("server", "symbol", "compiler_version")) != env:
                raise ValueError("Repeated run or changed environment")
            seen.add(row["run_id"])
        control, baseline, selected = rows
        results.append({
            "window": window["id"], "role": window["role"], "chosen": decision["chosen"],
            "selected_execution_enabled": selected["execution_enabled"],
            "selected_net_usd": selected["net_profit"], "baseline_net_usd": baseline["net_profit"],
            "selected_minus_baseline_usd": round(selected["net_profit"] - baseline["net_profit"], 8),
            "selected_trades": selected["trades"], "baseline_trades": baseline["trades"],
            "selected_drawdown_pct": selected["max_equity_drawdown_pct"],
            "baseline_drawdown_pct": baseline["max_equity_drawdown_pct"],
            "selected_commission_usd": selected["commission_usd"],
            "baseline_commission_usd": baseline["commission_usd"],
        })
    if len(seen) != 19:
        raise ValueError("Incomplete walk-forward run count")
    write_json(reports / "walkforward.json", {
        "schema": 1, "source_commit": commit, "model": MODEL, "run_count": len(seen),
        "decisions": locked["decisions"], "results": results, "profitability_gate": False,
        "automatic_promotion": False, "full_real_tick_coverage_proven": False,
    })
    with (reports / "walkforward.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    lines = ["# MVP-02C — walk-forward research", "",
             "Generated ticks, no delay; each window starts with an independent USD 10,000.",
             "Selections use training only; no eligible candidate means signal-only. Final interval reserved before execution.",
             "No automatic promotion. CI verifies evidence, not profitability.", "",
             "| Window | Locked candidate | Selected net USD | Baseline net USD | Difference USD | Selected trades | Selected equity DD % |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for row in results:
        lines.append(f'| {row["window"]} | {row["chosen"] or "NO_TRADE"} | {row["selected_net_usd"]:.2f} | {row["baseline_net_usd"]:.2f} | {row["selected_minus_baseline_usd"]:.2f} | {row["selected_trades"]} | {row["selected_drawdown_pct"]:.2f} |')
    lines += ["", "These are historical research results, not a continuous account or proof of live performance.",
              "The previously observed January–March 2025 and recent coverage diagnostic are excluded from selection."]
    (reports / "walkforward.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("WALK FORWARD PASS: 19 native runs; 2 training-only folds and locked final evaluation")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("prepare", "lock", "report"))
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    plan = load_json(Path(__file__).with_name("walkforward-plan.json"))
    validate_plan(plan)
    root = args.reports
    root.mkdir(parents=True, exist_ok=True)
    if args.stage == "prepare":
        if (root / "selection-lock.json").exists() or (root / "runs").exists():
            raise ValueError("Research output must be fresh")
        write_specs(root / "training-specs", training_specs(plan))
    elif args.stage == "lock":
        if (root / "selection-lock.json").exists():
            raise ValueError("Selection already locked")
        if any((root / "runs" / w["id"]).exists() for w in [f["forward"] for f in plan["folds"]] + [plan["final"]]):
            raise ValueError("Evaluation evidence exists before selection lock")
        matrices, hashes = training_evidence(plan, root, args.commit)
        locked = lock_object(plan, matrices, args.commit, hashes)
        write_json(root / "selection-lock.json", locked)
        write_specs(root / "evaluation-specs", locked["evaluation_specs"])
        print("WALK FORWARD SELECTION LOCKED: training only; no evaluation data read")
    else:
        summarize(plan, root, args.commit)


if __name__ == "__main__":
    main()
