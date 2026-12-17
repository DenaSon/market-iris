"""Independent execution spread shocks on fixed observed signals."""
from math import isclose

from ema_body import BodyReplay
from ema_delay import assess, baseline_ok, changes
from ema_sides import COSTS

SHOCKS = (25, 50)


def widen(arrays, pct):
    times, bids, asks = arrays
    pad = (asks - bids) * (pct / 200.)
    return times, bids - pad, asks + pad


def observed_failures(scenarios):
    """Preserve adverse observations even when the sample cannot support a verdict."""
    p = scenarios["primary"]
    t = p["total"]
    if not t:
        return []
    stress = scenarios["stress"]["total"]
    failures = {
        "net": t["sum_r"] <= 0,
        "stress": bool(stress and stress["sum_r"] <= 0),
        "pf": t["profit_factor"] is not None and t["profit_factor"] < 1.30,
        "sharpe": p["sharpe"] is not None and p["sharpe"] < 1,
        "drawdown": p["max_drawdown_pct"] > 5,
        "months": sum(bool(v and v["sum_r"] > 0) for v in p["monthly"].values()) < 3,
    }
    return [key for key, failed in failures.items() if failed]


def verdict(arms):
    if any(a["checks"] is not None and not all(a["checks"].values()) for a in arms.values()):
        return "SPREAD_SCREEN_FAIL"
    if set(arms) != set(map(str, SHOCKS)) or any(a["checks"] is None for a in arms.values()):
        return "INCONCLUSIVE"
    return "SPREAD_SCREEN_PASS"


class Study:
    def __init__(self, delays):
        self.delays = delays
        self.arms = {pct: BodyReplay() for pct in SHOCKS}

    def month(self, month, minutes, arrays, instrument):
        self.delays.month(month, minutes, arrays, instrument)
        for pct, arm in self.arms.items():
            arm.month(month, minutes, widen(arrays, pct), instrument)

    def report(self, body):
        out = dict(schema=1, status="INCONCLUSIVE", observed_development_only=True,
                   simulated=True, actual_trades=False, automatic_promotion=False,
                   extra_cost_r=COSTS, arms={})
        if not baseline_ok(body):
            return dict(out, reason="reference_changed")
        ref = self.delays.baseline.filtered
        out["baseline"] = dict(counts=body["counts"], scenarios=body["scenarios"])
        for pct, arm in self.arms.items():
            if (arm.seen != ref.seen or arm.detected != ref.detected or arm.blocked != ref.blocked
                    or arm.pending != ref.pending or arm.missing != ref.missing
                    or arm.book.counts["quoted"] != ref.book.counts["quoted"] or arm.book.position):
                out["arms"][str(pct)] = dict(checks=None, reason="inventory_or_open_position")
                continue
            counts = arm.book.counts
            scenarios = arm.book.summary()["scenarios"]
            diff = changes(ref.book.traces, arm.book.traces)
            primary = scenarios["primary"]["total"]
            net = primary["sum_r"] if primary else 0.
            if (counts["quoted"] != sum(counts[k] for k in
                    ("buy", "sell", "reserved", "spread_blocked", "invalid_stops"))
                    or counts["buy"] + counts["sell"] != len(arm.book.trades)
                    or len(arm.book.traces) != len(arm.book.trades)
                    or not isclose(net - body["scenarios"]["primary"]["total"]["sum_r"],
                                   diff["delta_r"], abs_tol=1e-9)):
                raise ValueError("Spread replay does not reconcile")
            checks = assess(scenarios)
            sufficient = bool(primary and primary["n"] >= 50 and all(
                v and v["n"] >= 8 for v in scenarios["primary"]["monthly"].values()))
            out["arms"][str(pct)] = dict(counts=dict(counts), changes=diff, scenarios=scenarios,
                                         sample_sufficient=sufficient,
                                         observed_failures=observed_failures(scenarios),
                                         checks=checks, reason="sample_or_metric" if checks is None else None)
        out["status"] = verdict(out["arms"])
        return out


def lines(out):
    rows = ["", "### Candidate 02 spread shocks (development only)", out["status"]]
    if "reason" in out:
        rows.append(out["reason"])
    for pct, arm in out["arms"].items():
        summary = {k: v for k, v in arm.items() if k != "scenarios"}
        rows.append(f"Spread +{pct}% {summary}")
        for cost, s in arm.get("scenarios", {}).items():
            rows.append(f"{cost} {s['total']} DD {s['max_drawdown_pct']} Sharpe {s['sharpe']}")
    return rows
