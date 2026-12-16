"""Entry-time partitions of #44. Retain timestamps in memory only."""
from datetime import datetime, timezone
from math import isclose

from ema_sides import BASELINE, COSTS, metrics

BUCKETS = ("asia", "london", "overlap", "new_york", "other")


def bucket(utc):
    """Fixed UTC mapping for the observed 2026 calendar, including the offset gap."""
    if utc.tzinfo != timezone.utc or utc.strftime("%Y-%m") not in BASELINE:
        raise ValueError("Outside frozen UTC calendar")
    london_open = 7 if utc < datetime(2026, 10, 25, 1, tzinfo=timezone.utc) else 8
    ny_open = 12 if utc < datetime(2026, 11, 1, 6, tzinfo=timezone.utc) else 13
    london = london_open <= utc.hour < london_open + 9
    ny = ny_open <= utc.hour < ny_open + 9
    if london:
        return "overlap" if ny else "london"
    if ny:
        return "new_york"
    return "asia" if utc.hour < 9 else "other"


def partition(rows, cost):
    def group(name, include):
        values = [v-cost for b, v in rows if (b == name) == include]
        return metrics(values) if values else None

    groups = {b: group(b, True) for b in BUCKETS}
    omitted = {b: group(b, False) for b in BUCKETS}
    total = metrics([v-cost for b, v in rows])
    active = [g for g in groups.values() if g]
    if (sum(g["n"] for g in active) != total["n"] or
            not isclose(sum(g["sum_r"] for g in active), total["sum_r"], abs_tol=1e-10)):
        raise ValueError("Unreconciled session totals")
    return dict(groups=groups, omitted=omitted, total=total)


def contrast(rows):
    a = [v-COSTS["primary"] for b,v in rows if b == "overlap"]
    b = [v-COSTS["primary"] for b,v in rows if b != "overlap"]
    return sum(a)/len(a) - sum(b)/len(b) if a and b else None


def decision(primary, monthly, delta, without):
    for group, minimum in [(primary, 20)] + [(m, 3) for m in monthly.values()]:
        for key in ("groups", "omitted"):
            stats = group[key]["overlap"]
            if not stats or stats["n"] < minimum:
                return "INCONCLUSIVE"
    lead = (primary["groups"]["overlap"]["mean_r"] > 0 and delta > 0
            and sum(m["contrast_r"] > 0 for m in monthly.values()) >= 3
            and all(v > 0 for v in without.values()))
    return "OVERLAP_LEAD_ONLY" if lead else "DO_NOT_ADVANCE"


def report(collector, sides):
    out = dict(schema=1, status="INCONCLUSIVE", observed_development_only=True,
               actual_trades=False, automatic_promotion=False, extra_cost_r=COSTS)
    if sides["status"] == "INCONCLUSIVE":
        return dict(out, reason="side_gate")
    rows = {}
    last = -1
    for month, (count, _) in BASELINE.items():
        rows[month] = []
        for r in collector.studies[month]["families"]["ema"]["retained"]:
            t = r.get("entry_msc")
            if type(t) is not int or t <= last or t >= 4102444800000:
                return dict(out, reason="entry_clock")
            utc = datetime.fromtimestamp(t // 1000, timezone.utc)
            if utc.strftime("%Y-%m") != month:
                return dict(out, reason="wrong_month")
            rows[month].append((bucket(utc), r["barrier_r"]))
            last = t
        if len(rows[month]) != count:
            return dict(out, reason="sample_count")
    flat = [r for series in rows.values() for r in series]
    pooled = {k: partition(flat, c) for k,c in COSTS.items()}
    for key, stats in pooled.items():
        expected = sides["pooled"][key]["combined"]
        if stats["total"] != expected:
            return dict(out, reason="baseline_changed")
    monthly = {m: {key: partition(series, cost) for key, cost in COSTS.items()}
               for m, series in rows.items()}
    for month, series in rows.items():
        monthly[month]["primary"]["contrast_r"] = contrast(series)
    without = {m: contrast([r for k,series in rows.items() if k != m for r in series])
               for m in rows}
    delta = contrast(flat)
    primary = {m: d["primary"] for m, d in monthly.items()}
    status = decision(pooled["primary"], primary, delta, without)
    return dict(out, status=status, reason="sample_floor" if status == "INCONCLUSIVE" else None,
                pooled=pooled, monthly=monthly, contrast_r=delta, omit_month_contrast_r=without)


def lines(out):
    def fmt(x):
        return "n/a" if x is None else f"{x:.5f}"

    result = ["", "### EMA sessions (development quotes only)", out["status"] + " " + (out["reason"] or "")]
    if "pooled" not in out:
        return result
    result += ["Overlap minus rest R: " + fmt(out["contrast_r"]),
               "Monthly contrasts: " + " ".join(m+"="+fmt(d["primary"]["contrast_r"]) for m,d in out["monthly"].items()),
               "Omit month contrasts: " + " ".join(m+"="+fmt(v) for m,v in out["omit_month_contrast_r"].items()),
               "Primary adds .05 R, stress adds .10 R. Monthly omissions use primary costs.",
               "", "|Period|Window|N|Sum R|Mean R|Win %|PF|Loss streak|",
               "|---|---|---:|---:|---:|---:|---:|---:|"]
    monthly = {m+" "+key: group for m, scenarios in out["monthly"].items()
               for key, group in scenarios.items()}
    for period, group in {**monthly, **out["pooled"]}.items():
        stats = {"all": group["total"], **group["groups"]}
        if period in out["pooled"] or period.endswith(" primary"):
            stats.update({"omit " + k: v for k,v in group["omitted"].items()})
        for label, item in stats.items():
            prefix = f"|{period}|{label}|"
            if not item:
                result.append(prefix + "0|—|—|—|—|—|")
                continue
            result.append(prefix + f"{item['n']}|{fmt(item['sum_r'])}|{fmt(item['mean_r'])}|"
                          f"{fmt(100*item['win_rate'])}|{fmt(item['profit_factor'])}|{item['max_consecutive_losses']}|")
    return result
