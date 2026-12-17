"""Paired quote-delay sensitivity on Candidate 02 development ticks."""
from math import fsum, isclose
from statistics import fmean

from ema_body import BodyReplay
from ema_sides import COSTS
from market_structure import MONTHS

DELAYS = (100, 250, 500, 1000, 2000)


def timing(values):
    if not values:
        return None
    return dict(n=len(values), mean_ms=fmean(values), max_ms=max(values))


class DelayedReplay(BodyReplay):
    def __init__(self, delay):
        super().__init__()
        self.delay = delay
        self.initial = []
        self.extra = []
        self.expired = 0

    def entry_index(self, times, start):
        import numpy as np
        first = super().entry_index(times, start)
        if first == len(times) or times[first] - start >= 60000:
            return first
        self.initial.append(int(times[first]) - start)
        ready = int(times[first]) + self.delay
        idx = int(np.searchsorted(times, ready))
        if idx == len(times) or times[idx] - start >= 60000:
            self.expired += 1
        else:
            self.extra.append(int(times[idx]) - ready)
        return idx


def baseline_ok(body):
    if body.get("status") != "BODY_LEAD_ONLY":
        return False
    p = body["scenarios"]["primary"]
    t = p["total"]
    monthly = [(p["monthly"][m]["n"], round(p["monthly"][m]["sum_r"], 5)) for m in MONTHS]
    return (t["n"] == 76 and round(t["sum_r"], 5) == 12.38123
            and round(t["profit_factor"], 5) == 1.57041
            and round(p["max_drawdown_pct"], 5) == 1.28227
            and round(p["sharpe"], 5) == 3.03560
            and monthly == [(14, 1.10959), (24, 4.61538), (24, .95150), (14, 5.70477)])


def assess(scenarios):
    p = scenarios["primary"]
    t = p["total"]
    stress = scenarios["stress"]
    if (not t or t["n"] < 50 or any(not v or v["n"] < 8 for v in p["monthly"].values())
            or any(not s["total"] or s["total"]["profit_factor"] is None or s["sharpe"] is None
                   for s in (p, stress))):
        return None
    return dict(net=t["sum_r"] > 0, stress=stress["total"]["sum_r"] > 0,
                pf=t["profit_factor"] >= 1.30, sharpe=p["sharpe"] >= 1,
                drawdown=p["max_drawdown_pct"] <= 5,
                months=sum(v["sum_r"] > 0 for v in p["monthly"].values()) >= 3)


def changes(before, after):
    def ledger(rows):
        values = {r["start"]: r["value"] - COSTS["primary"] for r in rows}
        if len(values) != len(rows):
            raise ValueError("Duplicate scheduled entry")
        return values

    a, b = ledger(before), ledger(after)
    common = a.keys() & b.keys()
    lost = a.keys() - b.keys()
    new = b.keys() - a.keys()
    paired = fsum(b[k] - a[k] for k in common)
    removed = fsum(a[k] for k in lost)
    added = fsum(b[k] for k in new)
    delta = fsum(b.values()) - fsum(a.values())
    if not isclose(delta, paired + added - removed, abs_tol=1e-10):
        raise ValueError("Entry changes do not balance")
    return dict(common=len(common), lost=len(lost), new=len(new), paired_delta_r=paired,
                removed_r=removed, added_r=added, delta_r=delta)


class Study:
    def __init__(self, baseline):
        self.baseline = baseline
        self.arms = [DelayedReplay(ms) for ms in DELAYS]

    def month(self, *args):
        self.baseline.month(*args)
        for arm in self.arms:
            arm.month(*args)

    def report(self, body):
        result = dict(schema=1, status="INCONCLUSIVE", observed_development_only=True,
                      simulated=True, actual_trades=False, automatic_promotion=False,
                      extra_cost_r=COSTS, arms={})
        if not baseline_ok(body):
            return dict(result, reason="reference_changed")
        ref = self.baseline.filtered
        result["baseline"] = dict(counts=body["counts"], scenarios=body["scenarios"])
        verdicts = []
        for arm in self.arms:
            if (arm.seen != ref.seen or arm.detected != ref.detected or arm.blocked != ref.blocked
                    or arm.pending != ref.pending or arm.missing != ref.missing + arm.expired
                    or arm.book.position):
                return dict(result, reason="inventory_or_open_position")
            counts = dict(arm.book.counts)
            scenarios = arm.book.summary()["scenarios"]
            diff = changes(ref.book.traces, arm.book.traces)
            if (len(arm.extra) != counts.get("quoted", 0)
                    or len(arm.initial) + ref.missing + len(ref.pending) + len(ref.blocked) != ref.detected
                    or len(arm.book.trades) != len(arm.book.traces)
                    or not isclose(diff["delta_r"], fsum(v-COSTS["primary"] for _, v in arm.book.trades)
                                   - body["scenarios"]["primary"]["total"]["sum_r"], abs_tol=1e-9)):
                raise ValueError("Unbalanced delay replay")
            checks = assess(scenarios)
            verdicts.append(None if checks is None else all(checks.values()))
            result["arms"][str(arm.delay)] = dict(
                initial_wait=timing(arm.initial), extra_wait=timing(arm.extra),
                expired=arm.expired, missing=arm.missing, counts=counts, changes=diff,
                scenarios=scenarios, checks=checks)
        if None in verdicts or len(verdicts) != len(DELAYS):
            return dict(result, reason="sample_or_metric")
        return dict(result, status="DELAY_SCREEN_PASS" if all(verdicts) else "DELAY_SCREEN_FAIL")


def lines(out):
    rows = ["", "### Candidate 02 entry delay (development only)", out["status"]]
    if "reason" in out:
        rows.append(out["reason"])
    for delay, arm in out["arms"].items():
        summary = {k: v for k, v in arm.items() if k != "scenarios"}
        rows.append(f"Delay {delay} ms {summary}")
        for cost, s in arm["scenarios"].items():
            rows.append(f"{cost} {s['total']} DD {s['max_drawdown_pct']} Sharpe {s['sharpe']}")
    return rows
