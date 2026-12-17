"""Fixed development checks for Candidate 01. No parameter selection or orders."""
from collections import defaultdict
from datetime import date, datetime, timezone
from math import fsum

import ema_replay as base
from ema_sides import COSTS

REQUIRED = {
    "delay_1s": dict(delay_ms=1000), "delay_5s": dict(delay_ms=5000),
    "spread_x1.5": {}, "earlier_15m": dict(shift_minutes=-15),
    "later_15m": dict(shift_minutes=15), "ema_8_21": dict(periods=(8,21)),
    "ema_10_21": dict(periods=(10,21)), "ema_9_20": dict(periods=(9,20)),
    "ema_9_22": dict(periods=(9,22)),
}
CLOCK = {f"clock_{n:+d}m": dict(shift_minutes=n) for n in (-60,60,120,180)}


def wider_quotes(arrays, tick):
    import numpy as np
    times, bid, ask = arrays
    # Bid and signal bars stay fixed, including when a widened spread blocks entry.
    adjusted = np.ceil((ask-bid)*(1.5/tick)-1e-8)*tick + bid
    return times, bid, adjusted


def weekly(ledgers):
    """Resample paired calendar blocks, including zero P/L days and partial weeks."""
    import numpy as np
    blocks = defaultdict(lambda: [0., 0.])
    for col, name in enumerate(("overlap", "all_hours")):
        levels = ledgers[name]["scenarios"]["primary"]["daily_equity"]
        previous = base.START
        for day in base.structure.expected_dates():
            key = date.fromisoformat(day).isocalendar()[:2]
            blocks[key][col] += (levels[day]-previous)/base.RISK
            previous = levels[day]
    values = np.array(list(blocks.values()))
    rng = np.random.Generator(np.random.PCG64(4601))
    indices = rng.integers(len(values), size=(10000,len(values)))
    totals = values[indices].sum(axis=1)

    def interval(v):
        lo, hi = np.percentile(v, [2.5, 97.5])
        return dict(low_r=float(lo), high_r=float(hi),
                    nonpositive_fraction=float(np.mean(v <= 0)))

    return dict(weeks=len(values), draws=len(totals), seed=4601,
                overlap=interval(totals[:,0]), difference=interval(totals[:,0]-totals[:,1]))


def concentration(trades):
    cost = COSTS["primary"]
    results = sorted([r-cost for _,r in trades], reverse=True)
    return dict(without_best_r=fsum(results[1:]), without_best_three_r=fsum(results[3:]),
                omit_month_r={m:fsum(r-cost for month,r in trades if month!=m)
                              for m in base.structure.MONTHS})


def summary(book):
    if book["unfinished"]:
        return dict(reason="open_position", counts=book["counts"])
    scenarios = book["scenarios"]
    primary = scenarios["primary"]
    stats = primary["total"]
    if not stats:
        return dict(reason="no_entries", n=0, counts=book["counts"])
    return dict(n=stats["n"], sum_r=stats["sum_r"], mean_r=stats["mean_r"],
                pf=stats["profit_factor"], dd_pct=primary["max_drawdown_pct"],
                positive_months=sum(bool(m) and m["sum_r"]>0 for m in primary["monthly"].values()),
                stress_r=scenarios["stress"]["total"]["sum_r"], counts=book["counts"])


def decide(rows, residual):
    inadequate = [k for k in REQUIRED if rows[k].get("n",0)<30 or rows[k]["pf"] is None]
    if inadequate:
        return dict(status="INCONCLUSIVE", inadequate=inadequate)
    t = rows["delay_1s"]
    checks = dict(pf=t["pf"]>=1.30, months=t["positive_months"]>=3,
                  drawdown=t["dd_pct"]<=5, stress=t["stress_r"]>0)
    fragile = [k for k in REQUIRED if rows[k]["sum_r"]<=0 or rows[k]["dd_pct"]>5]
    if residual["without_best_r"]<=0 or residual["without_best_three_r"]<=0:
        fragile.append("best_trades")
    if min(residual["omit_month_r"].values())<=0:
        fragile.append("month_concentration")
    status = "DO_NOT_ADVANCE" if not all(checks.values()) else (
        "FRAGILE" if fragile else "SHADOW_LEAD_ONLY")
    return dict(status=status, delay_checks=checks, fragile=fragile)


class ServerClockLedger(base.Ledger):
    """Post hoc alternative label interpretation. Does not alter the frozen study."""
    def in_session(self, stamp):
        wall = datetime.fromtimestamp(stamp//1000, timezone.utc)
        # European fallback is outside either eligibility window.
        offset = 180 if wall.date() < date(2026, 10, 25) else 120
        shifted = stamp - offset * 60000
        return (shifted//base.DAY == stamp//base.DAY and
                base.bucket(datetime.fromtimestamp(shifted//1000, timezone.utc)) == "overlap")


class Study:
    def __init__(self):
        self.reference = base.Replay()
        self.clock_check = base.Replay(overlap_only=True)
        self.clock_check.books["overlap"] = ServerClockLedger(True)
        self.variants = {key:base.Replay(overlap_only=True, **options)
                         for key,options in {**REQUIRED, **CLOCK}.items()}

    def month(self, month, minutes, arrays, instrument):
        self.reference.month(month,minutes,arrays,instrument)
        self.clock_check.month(month,minutes,arrays,instrument)
        for key, run in self.variants.items():
            quotes = wider_quotes(arrays,instrument["tick_size"]) if key=="spread_x1.5" else arrays
            run.month(month,minutes,quotes,instrument)

    def report(self, reference, structural):
        out = dict(schema=1, observed_development_only=True, automatic_promotion=False,
                   orders_enabled=False, clock_diagnostics=list(CLOCK), status="INCONCLUSIVE")
        if reference["status"] != "REPLAY_LEAD_ONLY":
            return dict(out, reason="replay_gate")
        ref = summary(reference["ledgers"]["overlap"])
        if (ref["n"]!=40 or round(ref["sum_r"],5)!=7.04009 or round(ref["pf"],5)!=1.42729
                or round(ref["dd_pct"],5)!=1.34189):
            return dict(out, reason="baseline_changed")
        rows = {}
        for key, run in self.variants.items():
            diagnostic = run.report(structural)
            if diagnostic["status"]!="DIAGNOSTIC_ONLY":
                return dict(out, reason="incomplete_calendar")
            rows[key] = summary(diagnostic["ledgers"]["overlap"])
            rows[key]["missing_quote"] = run.missing
        alternate = self.clock_check.report(structural)
        if alternate["status"] == "DIAGNOSTIC_ONLY":
            book = alternate["ledgers"]["overlap"]
            check = summary(book)
            if "reason" not in check:
                check["monthly"] = book["scenarios"]["primary"]["monthly"]
                check["material"] = (check["sum_r"] <= 0 or check["pf"] is None or check["pf"] < 1.30)
            out["post_hoc_server_clock"] = check
        residual = concentration(self.reference.books["overlap"].trades)
        out.update(reference=ref, variants=rows, residual=residual,
                   weekly=weekly(reference["ledgers"]), **decide(rows,residual))
        return out


def lines(out):
    lines = ["", "### Candidate 01 robustness (development only)", out["status"]]
    if "reason" in out:
        return lines+[out["reason"]]
    for key in ("inadequate", "delay_checks", "fragile"):
        if key in out:
            lines.append(key + " " + str(out[key]))
    lines.extend(["Residual R "+str(out["residual"]), "Weekly resampling "+str(out["weekly"]),
                  "Clock rows are diagnostic only. No promotion.", "",
                  "|Variant|N|Sum R|Mean R|PF|DD %|Positive months|Stress R|",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"])
    for k,r in {"reference":out["reference"], **out["variants"]}.items():
        if "reason" in r:
            lines.append(f"|{k}|{r.get('n','n/a')}|n/a|n/a|n/a|n/a|n/a|n/a|")
            continue
        pf = "n/a" if r["pf"] is None else f"{r['pf']:.5f}"
        lines.append(f"|{k}|{r['n']}|{r['sum_r']:.5f}|{r['mean_r']:.5f}|{pf}|"
                     f"{r['dd_pct']:.5f}|{r['positive_months']}|{r['stress_r']:.5f}|")
    alt = out.get("post_hoc_server_clock")
    if alt:
        lines.append("\nPost hoc server clock, not used for selection: " +
                     str({k:v for k,v in alt.items() if k!="monthly"}))
        if "monthly" in alt:
            lines.append("Server clock monthly R: " +
                         str({m: v["sum_r"] if v else None for m,v in alt["monthly"].items()}))
    for k, r in out["variants"].items():
        if "reason" in r:
            lines.append(f"\n{k} {r['reason']}: {r['counts']}, missing_quote={r['missing_quote']}")
    return lines
