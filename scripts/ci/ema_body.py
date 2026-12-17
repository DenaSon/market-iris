"""Candidate 02 on observed dates. Reject before scheduling, never after filling."""
from decimal import Decimal
from math import fsum, isclose

import ema_replay as base
from ema_sides import COSTS
from market_structure import MONTHS


def rejected(bar, side):
    if bar.high <= bar.low:
        return False
    o,h,l,c = [Decimal(str(v)) for v in (bar.open,bar.high,bar.low,bar.close)]
    return 2*side*(c-o) >= h-l


class BodyReplay(base.Replay):
    def __init__(self):
        super().__init__()
        self.book = base.Ledger(False)
        self.books = {"body":self.book}
        self.blocked = set()
        self.float_differences = set()

    def admit(self, bar, side):
        start = (bar.t+900)*1000
        deny = rejected(bar,side)
        old = bar.high>bar.low and side*(bar.close-bar.open)/(bar.high-bar.low)>=.5
        if old != deny:
            self.float_differences.add(start)
        if deny:
            self.blocked.add(start)
        return not deny


def reconcile(original, filtered, blocked):
    before = {x["start"]:x for x in original}
    after = {x["start"]:x for x in filtered}
    common = before.keys() & after.keys()
    if (len(before)!=len(original) or len(after)!=len(filtered) or blocked & after.keys()
            or any(before[k]!=after[k] for k in common)):
        raise ValueError("Body replay identity mismatch")
    groups = {"common":[x for x in filtered if x["start"] in common],
              "new":[x for x in filtered if x["start"] not in before],
              "excluded":[x for x in original if x["start"] in blocked],
              "displaced":[x for x in original if x["start"] not in blocked|common]}
    result = {}
    for key,cost in COSTS.items():
        stats = {k:dict(n=len(rows),sum_r=fsum(x["value"]-cost for x in rows))
                 for k,rows in groups.items()}
        for ledger, keys in [(original,("common","excluded","displaced")), (filtered,("common","new"))]:
            if (sum(stats[k]["n"] for k in keys)!=len(ledger) or
                    not isclose(fsum(stats[k]["sum_r"] for k in keys),
                                fsum(x["value"]-cost for x in ledger),abs_tol=1e-10)):
                raise ValueError("Body attribution does not balance")
        result[key] = stats
    return result


def decide(control, scenarios, residual):
    primary = scenarios["primary"]
    m = primary["total"]
    months = primary["monthly"].values()
    if (not m or m["n"]<50 or any(not v or v["n"]<8 for v in months)
            or any(not s["total"] or s["total"]["profit_factor"] is None or s["sharpe"] is None
                   for costs in (control,scenarios) for s in (costs["primary"],costs["stress"]))):
        return dict(status="INCONCLUSIVE",reason="sample_or_metric")
    ref = control["primary"]["total"]
    checks = dict(pf=m["profit_factor"]>=1.30, sharpe=primary["sharpe"]>=1,
                  drawdown=primary["max_drawdown_pct"]<=5,
                  months=sum(v["sum_r"]>0 for v in months)>=3,
                  total=m["sum_r"]>ref["sum_r"], mean=m["mean_r"]>ref["mean_r"],
                  stress=scenarios["stress"]["total"]["sum_r"]>0,
                  residual=min(residual.values())>0)
    return dict(status="BODY_LEAD_ONLY" if all(checks.values()) else "DO_NOT_ADVANCE", checks=checks)


class Study:
    def __init__(self, original):
        self.original = original
        self.filtered = BodyReplay()

    def month(self, *args):
        self.original.month(*args)
        self.filtered.month(*args)

    def report(self, reference, attribution):
        out = dict(schema=1, status="INCONCLUSIVE", observed_development_only=True,
                   simulated=True, actual_trades=False, automatic_promotion=False,
                   initial_equity=base.START, fixed_risk=base.RISK, extra_cost_r=COSTS)
        alt = self.filtered
        if (attribution["status"]!="DESCRIPTIVE_ONLY" or tuple(alt.seen)!=MONTHS
                or reference.get("detected")!=alt.detected):
            return dict(out,reason="reference_gate")
        previous = attribution["contrasts"]["body"]["low"]["primary"]["pooled"]
        if previous["n"]!=70 or round(previous["sum_r"],5)!=15.37359:
            return dict(out,reason="partition_changed")
        original = self.original.books["all_hours"]
        if original.position or alt.book.position:
            return dict(out,reason="open_position")
        control = reference["ledgers"]["all_hours"]["scenarios"]
        scenarios = alt.book.summary()["scenarios"]
        partitions = reconcile(original.traces,alt.book.traces,alt.blocked)
        values = [v-COSTS["primary"] for m,v in alt.book.trades]
        residual = {m:fsum(v-COSTS["primary"] for month,v in alt.book.trades if month!=m)
                    for m in MONTHS}
        residual["three_best_removed"] = fsum(sorted(values,reverse=True)[3:])
        out.update(detected=alt.detected, blocked=len(alt.blocked), missing=alt.missing,
                   beyond_sample=len(alt.pending), counts=dict(alt.book.counts),
                   decimal_changes=len(alt.float_differences),
                   decimal_changes_on_reference=len(alt.float_differences & {x["start"] for x in original.traces}),
                   partitions=partitions, residual=residual, scenarios=scenarios, control=control)
        out.update(decide(control,scenarios,residual))
        return out


def lines(out):
    def fmt(x):
        return "n/a" if x is None else f"{x:.5f}"

    result = ["", "### Candidate 02 all-hours body replay (development only)", out["status"]]
    if "scenarios" not in out:
        return result + [out["reason"]]
    result += [str(out.get("checks", out.get("reason"))),
               "Signal inventory " + str({k:out[k] for k in ("detected","blocked","missing","beyond_sample",
                                                          "decimal_changes","decimal_changes_on_reference","counts")}),
               "Primary partitions "+str(out["partitions"]["primary"]),
               "Residual R "+str(out["residual"]),
               "", "|Ledger|Cost|N|Sum R|Mean R|PF|Win %|Loss run|Net %|DD %|Sharpe|",
               "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name in ("control","scenarios"):
        for key,d in out[name].items():
            v=d["total"]
            if v:
                result.append(f"|{name}|{key}|{v['n']}|{fmt(v['sum_r'])}|{fmt(v['mean_r'])}|"
                              f"{fmt(v['profit_factor'])}|{fmt(100*v['win_rate'])}|{v['max_consecutive_losses']}|"
                              f"{fmt(d['return_pct'])}|{fmt(d['max_drawdown_pct'])}|{fmt(d['sharpe'])}|")
    for key,d in out["scenarios"].items():
        result.append("\nBody monthly R "+key+" "+" ".join(
            f"{m}={fmt(v['sum_r'])}({v['n']})" if v else f"{m}=empty" for m,v in d["monthly"].items()))
    return result
