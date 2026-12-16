"""Lab 01: reconcile same-revision evidence. Never select or trade a strategy."""
import argparse
import hashlib
import json
import math
import os
import re
from pathlib import Path

MONTHS = ("2026-08", "2026-09", "2026-10", "2026-11")
AUDIT = "mql5-data-audit/symbols/XAUUSD/"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def number(value):
    require(type(value) in (float, int) and math.isfinite(value), "Nonfinite or missing metric")
    return value


def count(value):
    require(type(value) is int and value >= 0, "Invalid sample size")
    return value


def close(actual, expected, tolerance=.000001):
    require(abs(number(actual)-number(expected)) <= tolerance, "Aggregate disagreement")


def decision(report):
    item = report["decision"]
    if item is None and report.get("status") == "DATA_INADEQUATE":
        return dict(verdict="INCONCLUSIVE", failed=["native_data"])
    checks = item["checks"] or {}
    require(re.fullmatch("[A-Z0-9_]+", item["verdict"]) and
            all(re.fullmatch("[a-z0-9_]+", k) and type(v) is bool for k, v in checks.items()),
            "Invalid decision")
    return dict(verdict=item["verdict"], failed=[k for k, passed in checks.items() if not passed])


def total(items):
    trades = sum(count(m["trades"]) for m in items)
    net = sum(number(m["net_usd"]) for m in items)
    return dict(trades=trades, net_usd=round(net, 2), net_per_trade=net/trades if trades else None,
                profitable_windows=sum(m["net_usd"] > 0 for m in items),
                worst_equity_dd_pct=max(number(m["equity_drawdown_pct"]) for m in items))


def matched(name, report):
    if name == "gold":
        windows = report["generated_forward_and_final"]
        expected = ["wf-forward-01", "wf-forward-02", "wf-final"]
        pairs = [(r["baseline"], r["selected"]) for r in windows]
        net, n = report["sum_independent_selected_net_usd"], report["selected_generated_trades"]
        status = dict(verdict="DESCRIPTIVE", failed=[])
    else:
        expected = [f"{name}-eval-{i:02}" for i in range(1, 4)]
        windows = [m for m in report["matrices"] if m["window"]["id"] != name+"-coverage"]
        candidate = {"adx":"adx25", "breakout":"breakout20"}[name]
        pairs = []
        for m in windows:
            cases = {c["scenario"]: c["metrics"] for c in m["cases"]}
            require(m["model"] == "generated" and len(cases) == len(m["cases"]) == 3
                    and "signal-only" in cases, "Unexpected model or cases")
            pairs.append((cases["baseline"], cases[candidate]))
        d = report["decision"]
        net, n = ((d["candidate_net_usd"], d["candidate_trades"]) if name == "adx"
                  else (d["candidate"]["net_usd"], d["candidate"]["trades"]))
        status = decision(report)
    require([m["window"]["id"] for m in windows] == expected, "Unexpected evaluation windows")
    baseline, candidate = [total(group) for group in zip(*pairs)]
    close(candidate["net_usd"], net, .02)
    require(candidate["trades"] == count(n), "Trade count disagreement")
    if name != "gold":
        close(baseline["net_usd"], d["baseline_net_usd"] if name == "adx" else d["baseline"]["net_usd"], .02)
        close(candidate["worst_equity_dd_pct"], d["candidate_worst_drawdown_pct"])
    diff = round(candidate["net_usd"]-baseline["net_usd"], 2)
    return dict(**status, baseline=baseline, candidate=candidate, delta_usd=diff,
                windows=[dict(id=m["window"]["id"], start=m["window"]["from"], end=m["window"]["to"],
                              delta_usd=round(c["net_usd"]-b["net_usd"], 2))
                         for m, (b,c) in zip(windows, pairs)])


def exit_screen(data):
    require(data["months_requested"] == list(MONTHS) and data["policy"]["horizon_seconds"] == 7200
            and data["policy"]["minimum_retained_month"] == 30
            and data["policy"]["minimum_path_fraction"] == .85, "Unexpected 08A-04 policy")
    if data["status"] != "DESCRIPTIVE_COMPLETE":
        return dict(verdict="INCONCLUSIVE", reason="Native inventory incomplete")
    pooled = data["pooled"]["M15"]["ema"]
    cells = {}
    for month in MONTHS:
        item = data["monthly"]["M15"][month]["families"]["ema"]
        n, usable, detected = [count(item[k]) for k in ("retained","path_available","detected")]
        require(n <= usable <= detected, "Invalid quote path counts")
        fraction = usable/detected if detected else None
        failed = []
        if n < 30:
            failed.append("count")
        if fraction is None or fraction < .85:
            failed.append("availability")
        if n:
            close(number(item["mean_barrier_r"])-number(item["mean_horizon_r"]), item["mean_difference_r"])
        cells[month] = dict(pairs=n, available=usable, detected=detected, failed=failed,
                            barrier_r=item["mean_barrier_r"], timed_r=item["mean_horizon_r"])
    size = sum(v["pairs"] for v in cells.values())
    require(size == count(pooled["retained"]), "Pooled count disagreement")
    adequate = not any(v["failed"] for v in cells.values())
    require(data["decisions"]["ema"]["adequacy"]["M15"] is adequate, "Adequacy disagreement")
    if size:
        for key, source in (("barrier_r","mean_barrier_r"),("timed_r","mean_horizon_r")):
            close(sum(v[key]*v["pairs"] for v in cells.values() if v["pairs"])/size, pooled[source])
        close(pooled["mean_barrier_r"]-pooled["mean_horizon_r"], pooled["mean_difference_r"])
    return dict(verdict="DESCRIPTIVE" if adequate else "INCONCLUSIVE", months=cells, pairs=size,
                barrier_r=pooled["mean_barrier_r"], timed_r=pooled["mean_horizon_r"],
                delta_r=pooled["mean_difference_r"])


def build(root, revision):
    require(re.fullmatch("[0-9a-f]{40}", revision), "Expected tested commit SHA")
    digests = {}

    def read(path):
        raw = (root/path).read_bytes()
        doc = json.loads(raw)
        require(doc["schema"] == 1 and doc["source_commit"] == revision, "Mixed evidence or unknown schema")
        if path.startswith(AUDIT):
            require(doc["symbol"] == "XAUUSD_o" and doc["actual_trades"] is False
                    and doc["observed_development_only"] is True, "Unexpected observation population")
        digests[path] = hashlib.sha256(raw).hexdigest()
        return doc

    def experiment(key):
        return read(f"mql5-{key}-research/{key}-research.json")

    tests = {key: matched(key, experiment(key)) for key in ("gold", "adx", "breakout")}
    pullback = experiment("pullback")
    studies = [s for s in pullback["studies"] if s["window"] != "pullback-coverage"]
    require([s["window"] for s in studies] == [f"pullback-eval-{i:02}" for i in range(1,9)]
            and all(s["model"] == "generated" for s in studies), "Unexpected pullback inventory")
    observations = sum(len(s["primary"]) for s in studies)
    require(observations == pullback["decision"]["primary"]["n"], "Event count disagreement")
    return dict(schema=1, tested_sha=revision, input_sha256=digests, automatic_promotion=False,
                generated=tests, pullback=dict(**decision(pullback), observations=observations),
                ema_m15=exit_screen(read(AUDIT+"timeframe-comparison.json")),
                tight_channel=decision(read(AUDIT+"tight-channel-direction.json")),
                range_edge=decision(read(AUDIT+"trading-range-edge.json")))


def render(report):
    lines = ["## Strategy lab · gold", "", f"Tested revision `{report['tested_sha']}`.", "",
             "### Simulated trades on generated ticks", "",
             "Compare each candidate only to its matched baseline. Windows differ across experiments.",
             "Net sums use separate accounts. Drawdown is the worst individual window.", "",
             "| Experiment | Trades | Net USD | Baseline USD | Difference USD | Positive windows | Worst DD | Decision |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    titles = {"gold":"Locked EMA selection", "adx":"ADX 25", "breakout":"Breakout 20"}
    for key, row in report["generated"].items():
        c = row["candidate"]
        lines.append(f"| {titles[key]} | {c['trades']} | {c['net_usd']:.2f} | {row['baseline']['net_usd']:.2f} "
                     f"| {row['delta_usd']:+.2f} | {c['profitable_windows']}/3 | {c['worst_equity_dd_pct']:.2f}% "
                     f"| {row['verdict']} |")
    lines += ["", "### Historical EMA 9/21 quote paths · M15", ""]
    pair = report["ema_m15"]
    lines.append(f"**{pair['verdict']}**. Spread included. No executions, commissions or slippage measured.")
    if pair.get("pairs"):
        lines += ["", f"Mean on {pair['pairs']} matched observations in units of initial risk (R). "
                  f"Barriers {pair['barrier_r']:+.4f}, timed exit {pair['timed_r']:+.4f}, "
                  f"paired difference {pair['delta_r']:+.4f}.", "",
                  "| Month | Retained (min 30) | Available (min 85%) | Failed checks |",
                  "| --- | ---: | ---: | --- |"]
        for month, m in pair["months"].items():
            availability = f"{m['available']/m['detected']:.1%}" if m['detected'] else "unknown"
            lines.append(f"| {month} | {m['pairs']} | {availability} | {', '.join(m['failed']) or 'none'} |")
    else:
        lines += ["", "No usable paired observations."]
    lines += ["", "### Observational studies", "",
              f"- Pullback ({report['pullback']['observations']} generated events) — {report['pullback']['verdict']}",
              f"- Tight channel — {report['tight_channel']['verdict']}",
              f"- Range edge — {report['range_edge']['verdict']}", "",
              "The separate prospective 09A study is excluded. No strategy is approved by this report."]
    return "\n".join(lines)+"\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    evidence = build(args.root, args.revision)
    summary = render(evidence)
    payload = json.dumps(evidence, indent=2, allow_nan=False, sort_keys=True)+"\n"
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out/"lab.json").write_text(payload, encoding="utf-8")
    (args.out/"lab.md").write_text(summary, encoding="utf-8")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as file:
            file.write(summary)
    print(summary)


if __name__ == "__main__":
    main()
