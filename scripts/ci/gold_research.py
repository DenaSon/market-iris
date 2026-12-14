"""MVP-02E-01: locked gold research, using the existing native runner and audits."""
import argparse
import csv
from pathlib import Path

import walkforward as wf
from cost_audit import actual_real_evidence
from evaluation_report import load_json
from symbol_comparison import quote_limits, resolution

CANONICAL = "XAUUSD"
COVERAGE = dict(id="gold-coverage", role="extended-real-tick-diagnostic",
                **{"from": "2026.11.02", "to": "2026.11.28"})
FROZEN_DATES = [
    ("2025.04.07", "2025.05.31"), ("2025.06.02", "2025.06.28"),
    ("2025.07.07", "2025.08.30"), ("2025.09.01", "2025.09.27"),
    ("2025.10.06", "2025.11.01"),
]


def research_plan():
    plan = load_json(Path(__file__).with_name("walkforward-plan.json"))
    wf.validate_plan(plan)
    windows = [w for f in plan["folds"] for w in (f["train"], f["forward"])] + [plan["final"]]
    if [(w["from"], w["to"]) for w in windows] != FROZEN_DATES:
        raise ValueError("Frozen gold research dates changed")
    if not (wf.date(plan["final"]["to"]) < wf.date(COVERAGE["from"]) < wf.date(COVERAGE["to"]) <= wf.date("2026.12.07")):
        raise ValueError("Gold coverage interval overlaps observed or research data")
    return plan


def instrument_spec(spec, instrument, model="generated"):
    spread, deviation = quote_limits(CANONICAL, instrument["properties"]["point"])
    return dict(**spec, canonical=CANONICAL, symbol=instrument["symbol"],
                tick_model=model, spread_points=spread, deviation_points=deviation)


def training_specs(plan, instrument):
    return [instrument_spec(s, instrument) for s in wf.training_specs(plan)]


def coverage_specs(plan, decision, instrument):
    candidate = next((c for c in plan["candidates"] if c["name"] == decision["chosen"]), None)
    selected = {**(candidate if candidate is not None else wf.CONTROL), "name": "selected"}
    base = wf.spec(COVERAGE, [wf.CONTROL, wf.BASELINE, selected])
    return [instrument_spec(base, instrument, model) for model in ("generated", "real")]


def filename(spec):
    window = spec["windows"][0]["id"]
    return window + ("-" + spec["tick_model"] if window == COVERAGE["id"] else "") + ".json"


def write_specs(root, specs):
    for spec in specs:
        wf.write_json(root / filename(spec), spec)


def require_specs(root, specs):
    if {p.name for p in root.glob("*.json")} != {filename(s) for s in specs}:
        raise ValueError("Missing or unexpected gold specification")
    for spec in specs:
        if load_json(root / filename(spec)) != spec:
            raise ValueError("Gold specification differs from locked plan")


def run_dir(root, spec):
    return root / "runs" / CANONICAL / spec["tick_model"] / spec["windows"][0]["id"]


def load_matrix(root, spec, instrument, commit):
    directory = run_dir(root, spec)
    context = dict(canonical_symbol=CANONICAL, symbol=instrument["symbol"],
                   server=instrument["server"], spread_points=spec["spread_points"],
                   deviation_points=spec["deviation_points"],
                   model=("every_tick_generated" if spec["tick_model"] == "generated"
                          else "every_tick_real_requested"))
    return wf.validate_rows(load_json(directory / "summary.json"), spec, commit, directory,
                            expected_context=context, allow_no_trade=True)


def validate_combined(matrices):
    rows = [r for matrix in matrices for r in matrix]
    if not rows or len({r["run_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate or missing gold native run IDs")
    if len({(r["server"], r["symbol"], r["compiler_version"]) for r in rows}) != 1:
        raise ValueError("Gold research environment changed")
    return rows


def training_evidence(plan, root, instrument, commit):
    specs = training_specs(plan, instrument)
    require_specs(root / "training-specs", specs)
    matrices = [load_matrix(root, s, instrument, commit) for s in specs]
    validate_combined(matrices)
    hashes = {}
    files = [root / "symbols" / CANONICAL / "symbol-resolution.json"]
    for spec in specs:
        directory = run_dir(root, spec)
        files.extend([directory / "summary.json", *sorted(directory.rglob("audit-*.csv")),
                      *sorted(directory.rglob("native-statistics.csv")), *sorted(directory.rglob("*.htm")),
                      *sorted(directory.rglob("history-evidence.log"))])
    for path in files:
        hashes[path.relative_to(root).as_posix()] = wf.digest(path)
    return matrices, hashes


def locked_selection(plan, matrices, commit, hashes, instrument):
    lock = wf.lock_object(plan, matrices, commit, hashes)
    lock["canonical"] = CANONICAL
    lock["instrument"] = instrument
    lock["evaluation_specs"] = [instrument_spec(s, instrument) for s in lock["evaluation_specs"]]
    lock["coverage_specs"] = coverage_specs(plan, lock["decisions"][-1], instrument)
    return lock


def prepare(root, plan, instrument):
    for name in ("selection-lock.json", "runs", "training-specs", "evaluation-specs", "coverage-specs"):
        if (root / name).exists():
            raise ValueError("Gold research output must be fresh")
    write_specs(root / "training-specs", training_specs(plan, instrument))


def freeze(root, plan, instrument, commit):
    for name in ("selection-lock.json", "evaluation-specs", "coverage-specs"):
        if (root / name).exists():
            raise ValueError("Gold selection already exists")
    # Reject even partial evaluation directories before the lock, not just completed summaries.
    eval_windows = [f["forward"] for f in plan["folds"]] + [plan["final"], COVERAGE]
    for model in ("generated", "real"):
        for window in eval_windows:
            if (root / "runs" / CANONICAL / model / window["id"]).exists():
                raise ValueError("Unexpected or premature evaluation evidence")
    allowed = {run_dir(root, s) / "summary.json" for s in training_specs(plan, instrument)}
    if set((root / "runs").rglob("summary.json")) != allowed:
        raise ValueError("Unexpected or premature evaluation evidence")
    matrices, hashes = training_evidence(plan, root, instrument, commit)
    lock = locked_selection(plan, matrices, commit, hashes, instrument)
    wf.write_json(root / "selection-lock.json", lock)
    write_specs(root / "evaluation-specs", lock["evaluation_specs"])
    write_specs(root / "coverage-specs", lock["coverage_specs"])
    print("GOLD SELECTION LOCKED: training only; evaluation and coverage specs frozen")


def metrics(row):
    return dict(trades=row["trades"], net_usd=row["net_profit"],
                return_pct=100 * row["net_profit"] / row["deposit"],
                profit_factor=row["profit_factor"], win_rate_pct=row["win_rate_pct"],
                equity_drawdown_pct=row["max_equity_drawdown_pct"],
                commission_usd=row["commission_usd"], swap_usd=row["swap_usd"], fee_usd=row["fee_usd"],
                expectancy=row["expectancy"])


def report(root, plan, instrument, commit):
    training, hashes = training_evidence(plan, root, instrument, commit)
    lock = load_json(root / "selection-lock.json")
    if lock != locked_selection(plan, training, commit, hashes, instrument):
        raise ValueError("Gold selection lock or training evidence changed")
    evaluation = lock["evaluation_specs"]
    coverage = lock["coverage_specs"]
    require_specs(root / "evaluation-specs", evaluation)
    require_specs(root / "coverage-specs", coverage)
    all_specs = training_specs(plan, instrument) + evaluation + coverage
    if set((root / "runs").rglob("summary.json")) != {run_dir(root, s) / "summary.json" for s in all_specs}:
        raise ValueError("Incomplete or unexpected gold research run directories")
    evaluated = [load_matrix(root, s, instrument, commit) for s in evaluation]
    diagnostic = [load_matrix(root, s, instrument, commit) for s in coverage]
    rows = validate_combined(training + evaluated + diagnostic)
    if len(rows) != 25:
        raise ValueError("Expected 25 unique gold native runs")
    forwards = []
    for spec, matrix, decision in zip(evaluation, evaluated, lock["decisions"]):
        _, baseline, selected = matrix
        forwards.append(dict(window=spec["windows"][0], chosen=decision["chosen"],
                             baseline=metrics(baseline), selected=metrics(selected),
                             selected_execution_enabled=selected["execution_enabled"]))
    real_evidence = {g["scenario"]: actual_real_evidence(g, r) for g, r in zip(*diagnostic)}
    coverage_verified = all(real_evidence.values())
    diagnostics = [
        dict(scenario=g["scenario"], generated=metrics(g), real_requested=metrics(r),
             real_tick_coverage=r["real_tick_coverage"],
             actual_real_evidence=real_evidence[g["scenario"]],
             verified_net_difference_usd=r["net_profit"] - g["net_profit"] if real_evidence[g["scenario"]] else None)
        for g, r in zip(*diagnostic)
    ]
    # Each generated forward/final run has an independent deposit. Never present
    # their sum as a continuous equity curve or count overlapping real/generated data twice.
    selected_trades = sum(f["selected"]["trades"] for f in forwards)
    selected_net = sum(f["selected"]["net_usd"] for f in forwards)
    selected_positive_all = all(f["chosen"] and f["selected"]["trades"] > 0 and
                                f["selected"]["net_usd"] > 0 for f in forwards)
    wf.write_json(root / "gold-research.json", {
        "schema": 1, "source_commit": commit, "canonical": CANONICAL,
        "instrument": instrument, "run_count": len(rows), "decisions": lock["decisions"],
        "generated_forward_and_final": forwards, "coverage_diagnostic": diagnostics,
        "verified_real_replay_in_diagnostic": coverage_verified,
        "full_real_tick_coverage_proven": False, "selected_generated_trades": selected_trades,
        "sum_independent_selected_net_usd": selected_net,
        "selected_positive_in_every_generated_evaluation": selected_positive_all,
        "phase02_acceptance": False, "automatic_promotion": False,
    })
    with (root / "gold-runs.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    lines = ["# MVP-02E-01 — gold extended research", "",
             "25 native runs: 10 training, 9 generated forward/final, 6 matched coverage diagnostic.",
             "Independent USD 10,000 accounts; unchanged engine and risk ceilings; generated 2025 history is not real-tick proof.",
             "The November 2026 real-mode request is a separate diagnostic, not another independent training or final sample.",
             "Training-only choices; no eligible candidate means no trade. No automatic promotion.", "",
             "| Evaluation | Locked EMA | Baseline net USD | Selected net USD | Selected trades | PF | Equity DD % |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for f in forwards:
        s = f["selected"]
        pf = "N/A" if s["profit_factor"] is None else f'{s["profit_factor"]:.3f}'
        lines.append(f'| {f["window"]["id"]} | {f["chosen"] or "NO_TRADE"} | {f["baseline"]["net_usd"]:.2f} | {s["net_usd"]:.2f} | {s["trades"]} | {pf} | {s["equity_drawdown_pct"]:.2f} |')
    lines += ["", f"Selected generated evaluation trades: {selected_trades}.",
              f"Sum of independent selected net results: USD {selected_net:.2f} (not compounded).",
              f"Positive in every generated evaluation: {selected_positive_all}.",
              "", "| November diagnostic | Generated USD | Real requested USD | Verified replay |",
              "| --- | ---: | ---: | --- |"]
    for d in diagnostics:
        lines.append(f'| {d["scenario"]} | {d["generated"]["net_usd"]:.2f} | {d["real_requested"]["net_usd"]:.2f} | {d["actual_real_evidence"]} |')
    lines += ["", f"Verified actual replay for all diagnostic cases: {coverage_verified}.",
              "A false value means the real-tick research evidence is incomplete; fallback never counts as real replay.",
              "Phase 02 acceptance remains blocked pending independent evidence, cost stress, operational checks and prospective demo."]
    (root / "gold-research.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("GOLD RESEARCH EVIDENCE PASS: 25 native runs; locked training, evaluation and coverage audit")
    print(f"GOLD COVERAGE VERIFIED={coverage_verified}; PROFITABILITY_ACCEPTANCE=False")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("prepare", "lock", "report"))
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    plan = research_plan()
    instrument = resolution(args.reports, CANONICAL)
    if args.stage == "prepare":
        prepare(args.reports, plan, instrument)
    elif args.stage == "lock":
        freeze(args.reports, plan, instrument, args.commit)
    else:
        report(args.reports, plan, instrument, args.commit)


if __name__ == "__main__":
    main()
