"""Aggregate side attribution on the retained development sample from #43."""
from math import fsum, isclose, isfinite
from statistics import fmean

BASELINE = {"2026-08": (33, .03183), "2026-09": (36, .10317),
            "2026-10": (35, .09545), "2026-11": (29, .21548)}
COSTS = {"spread_only": 0., "primary": .05, "stress": .10}


def metrics(values):
    wins = [x for x in values if x > 0]
    losses = [x for x in values if x < 0]
    run = longest = 0
    for x in values:
        run = run + 1 if x < 0 else 0
        longest = max(longest, run)
    return dict(n=len(values), sum_r=fsum(values), mean_r=fmean(values),
                win_rate=len(wins)/len(values), mean_win_r=fmean(wins) if wins else None,
                mean_loss_r=fmean(losses) if losses else None,
                profit_factor=fsum(wins)/-fsum(losses) if losses else None,
                max_consecutive_losses=longest)


def split(rows):
    groups = {"buy": [], "sell": [], "combined": []}
    for row in rows:
        value = row["barrier_r"]
        groups["buy" if row["ema_side"] == 1 else "sell"].append(value)
        groups["combined"].append(value)
    result = {}
    for label, cost in COSTS.items():
        stats = {side: metrics([v-cost for v in values]) for side, values in groups.items()}
        buy, sell, total = stats["buy"], stats["sell"], stats["combined"]
        if (buy["n"] + sell["n"] != total["n"] or
                not isclose(buy["sum_r"] + sell["sum_r"], total["sum_r"], abs_tol=1e-10)):
            raise ValueError("EMA side contributions failed to reconcile")
        result[label] = stats
    return result


def report(collector, control):
    out = dict(schema=1, observed_development_only=True, actual_trades=False,
               automatic_promotion=False, extra_cost_r=COSTS, status="INCONCLUSIVE")
    if control["status"] not in ("DIRECTION_LEAD_ONLY", "DO_NOT_ADVANCE"):
        return dict(out, reason="direction_gate")
    by_month = {}
    for month, expected in BASELINE.items():
        rows = collector.studies.get(month, {}).get("families", {}).get("ema", {}).get("retained", [])
        if (len(rows) != expected[0] or not all(isfinite(r["barrier_r"]) for r in rows)
                or round(fmean(r["barrier_r"] for r in rows), 5) != expected[1]):
            return dict(out, reason="baseline_changed", month=month)
        if {r.get("ema_side") for r in rows} != {-1, 1}:
            return dict(out, reason="invalid_or_empty_side", month=month)
        by_month[month] = rows

    monthly = {m: split(rows) for m, rows in by_month.items()}
    pooled = split([r for rows in by_month.values() for r in rows])
    omitted = {m: split([r for k, rows in by_month.items() if k != m for r in rows])
               for m in by_month}
    primary = pooled["primary"]
    positive = [side for side in ("buy", "sell") if primary[side]["sum_r"] > 0]
    status = {0: "NEITHER_POSITIVE", 2: "BOTH_POSITIVE"}.get(len(positive))
    out.update(status=status or positive[0].upper() + "_ONLY_POSITIVE",
               monthly=monthly, pooled=pooled, excluding=omitted,
               positive_months={side: sum(m["primary"][side]["sum_r"] > 0
                                          for m in monthly.values()) for side in primary})
    return out


def lines(out):
    result = ["", "### EMA side attribution (observed quote paths only)", out["status"]]
    if "reason" in out:
        return result + [out["reason"]]
    result += ["Spread included. Primary subtracts .05 R per path, stress .10 R.",
               "Monthly and omission rows use primary costs. PF is based on quote R.", "",
               "|Period|Side|N|Sum R|Mean R|Win %|Mean win|Mean loss|PF|Loss streak|",
               "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    periods = {m: d["primary"] for m, d in out["monthly"].items()}
    periods.update(out["pooled"])
    periods.update({"omit " + m: d["primary"] for m, d in out["excluding"].items()})
    for period, sides in periods.items():
        for side, stats in sides.items():
            values = [stats["sum_r"], stats["mean_r"], 100*stats["win_rate"],
                      stats["mean_win_r"], stats["mean_loss_r"], stats["profit_factor"]]
            cells = "|".join("n/a" if v is None else f"{v:.5f}" for v in values)
            result.append(f"|{period}|{side}|{stats['n']}|{cells}|{stats['max_consecutive_losses']}|")
    return result
