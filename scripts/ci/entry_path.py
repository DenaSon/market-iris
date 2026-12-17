"""08A-03: paired path diagnosis, not simulated fills or a trading strategy."""
import math
from collections import Counter
from statistics import fmean, median

import market_structure as structure

FAMILIES = ("pullback", "ema")
POLICY = dict(horizon_bars=8, stop_atr=2., reward_ratio=2., max_spread_points=30,
              minimum_retained_month=30, minimum_path_fraction=.85,
              required_bars=107, atr_period=14)


def ema_pair(closes, period):
    value = sum(c/period for c in closes[:period])
    previous = value
    for c in closes[period:]:
        previous = value
        value += 2./(period+1.)*(c-value)
    return previous, value


def breakout(bars, i):
    prior = bars[i-20:i]
    high, low = max(b.high for b in prior), min(b.low for b in prior)
    close = bars[i].close
    side = 1 if close >= high and close > low else -1 if close <= low and close < high else 0
    return side, high, low


def signal(bars, i, seconds=900):
    """Same feature universe for both families; only bars <= i are read."""
    if i < 106 or bars[i].t-bars[i-23].t != 23*seconds:
        return None
    a, b, c = bars[i-2:i+1]
    side, high, low = breakout(bars, i-2)
    prev, _, _ = breakout(bars, i-3)
    pullback = 0
    if side != prev:
        if side == 1 and high <= b.close < a.close and c.close >= b.high:
            pullback = 1
        elif side == -1 and low >= b.close > a.close and c.close <= b.low:
            pullback = -1
    closes = [x.close for x in bars[i-106:i+1]]
    fp, f = ema_pair(closes, 9)
    sp, s = ema_pair(closes, 21)
    ema = 1 if fp <= sp and f > s else -1 if fp >= sp and f < s else 0
    atr = sum(max(bars[k].high-bars[k].low, abs(bars[k].high-bars[k-1].close),
                  abs(bars[k].low-bars[k-1].close))/14 for k in range(i-13,i+1))
    return dict(pullback=pullback, ema=ema, atr=atr)


def stops(side, bid, ask, atr, instrument):
    """Current symbol metadata proxy, outward rounding mirrors MI_BuildStops."""
    tick, digits, minimum = instrument["tick_size"], instrument["digits"], instrument["min_distance"]
    entry = ask if side == 1 else bid
    distance = POLICY["stop_atr"]*atr
    if side == 1:
        sl = round(math.floor((entry-distance)/tick)*tick,digits)
        tp = round(math.ceil((entry+(entry-sl)*POLICY["reward_ratio"])/tick)*tick,digits)
        if not (0 < sl < bid and tp > ask and bid-sl >= minimum and tp-bid >= minimum):
            return None
    else:
        sl = round(math.ceil((entry+distance)/tick)*tick,digits)
        tp = round(math.floor((entry-(sl-entry)*POLICY["reward_ratio"])/tick)*tick,digits)
        if not (0 < tp < bid and sl > ask and sl-ask >= minimum and ask-tp >= minimum):
            return None
    return entry, sl, tp


def path_result(side, entry, sl, tp, exit_quotes):
    """exit_quotes contains entry tick through fixed horizon endpoint, ordered."""
    import numpy as np
    if len(exit_quotes) < 2:
        raise ValueError("Missing complete tick path")
    r = abs(entry-sl)
    pnl = side*(exit_quotes-entry)/r
    after = exit_quotes[1:]
    stop = after <= sl if side == 1 else after >= sl
    target = after >= tp if side == 1 else after <= tp
    hits = np.flatnonzero(stop | target)
    if len(hits):
        k = int(hits[0])
        outcome = "SL" if stop[k] else "TP"
        value = float(pnl[k+1])
    else:
        outcome, value = "TIMEOUT", float(pnl[-1])
    horizon = float(pnl[-1])
    return dict(outcome=outcome, barrier_r=value, horizon_r=horizon, difference_r=value-horizon,
                mfe_r=max(0.,float(pnl.max())), mae_r=max(0.,-float(pnl.min())))


def evaluate_month(minutes, arrays, instrument, seconds=900, *, reverse=None):
    import numpy as np
    bars, _, partial = structure.complete_bars(minutes, seconds)
    horizon_bars = 7200//seconds
    times, bids, asks = arrays
    if len(times) != len(bids) or len(times) != len(asks) or np.any(times[1:] < times[:-1]):
        raise ValueError("Unordered or incomplete native tick path")
    studies = {k:dict(detected=0,path_available=0,spread_blocked=0,stops_blocked=0,
                      admissible=0,retained=[]) for k in FAMILIES}
    ends = {k:-1 for k in FAMILIES}
    feature_ready = 0
    for i, b in enumerate(bars):
        f = signal(bars,i,seconds)
        if f is None:
            continue
        feature_ready += 1
        active = [k for k in FAMILIES if f[k]]
        if not active:
            continue
        for k in active:
            studies[k]["detected"] += 1
        j = i+horizon_bars
        if f["atr"] <= 0 or j >= len(bars) or bars[j].t-b.t != 7200:
            continue
        start = (b.t+seconds)*1000
        end = start+7200000
        a, z = (int(np.searchsorted(times,t,side="left")) for t in (start,end))
        if z >= len(times) or a >= z or not (0 <= times[a]-start < 60000 and 0 <= times[z]-end < 60000):
            continue
        bid, ask = float(bids[a]), float(asks[a])
        for k in active:
            s = studies[k]
            s["path_available"] += 1
            if (ask-bid)/instrument["point"] > POLICY["max_spread_points"]+1e-8:
                s["spread_blocked"] += 1
                continue
            levels = stops(f[k],bid,ask,f["atr"],instrument)
            if levels is None:
                s["stops_blocked"] += 1
                continue
            s["admissible"] += 1
            # Fixed horizon prevents overlap regardless of early barrier touch.
            if int(times[a]) < ends[k]:
                continue
            exit_quotes = bids[a:z+1] if f[k] == 1 else asks[a:z+1]
            result = path_result(f[k],*levels,exit_quotes)
            result["spread_r"] = (ask-bid)/abs(levels[0]-levels[1])
            s["retained"].append(result)
            if reverse is not None and k == "ema" and seconds == 900:
                result["ema_side"] = f[k]
                result["entry_msc"] = int(times[a])
                side = -f[k]
                opposite = stops(side, bid, ask, f["atr"], instrument)
                quotes = bids if side == 1 else asks
                reverse.append(None if opposite is None else
                               path_result(side, *opposite, quotes[a:z+1])["barrier_r"])
            ends[k] = int(times[z])
    return dict(complete_bars=len(bars),partial_buckets=partial,feature_ready=feature_ready,families=studies)


def summarize(studies, include_spread=False):
    result = {}
    for family in FAMILIES:
        items = [s["families"][family] for s in studies]
        rows = [r for s in items for r in s["retained"]]
        counts = {k:sum(s[k] for s in items) for k in ("detected","path_available","spread_blocked","stops_blocked","admissible")}
        n = len(rows)
        counts.update(retained=n,path_fraction=counts["path_available"]/counts["detected"] if counts["detected"] else None)
        outcomes = Counter(r["outcome"] for r in rows)
        counts["outcomes"] = {k:outcomes[k] for k in ("SL","TP","TIMEOUT")}
        for k in ("barrier_r","horizon_r","difference_r","mfe_r","mae_r"):
            values = [r[k] for r in rows]
            counts["mean_"+k] = fmean(values) if n else None
            if k in ("barrier_r","horizon_r"):
                counts["median_"+k] = median(values) if n else None
                counts["positive_share_"+k] = sum(v>0 for v in values)/n if n else None
                gain,loss = sum(v for v in values if v>0),-sum(v for v in values if v<0)
                counts["quote_gain_loss_"+k] = gain/loss if loss else None
        if include_spread:
            counts["mean_spread_r"] = fmean(r["spread_r"] for r in rows) if n else None
        result[family] = counts
    return result


class Collector:
    """Hold only one month of quote arrays; publish aggregate metrics only."""
    def __init__(self, point, tick_size, digits, stops_level, *, on_month=None):
        self.on_month = on_month
        if (not all(math.isfinite(x) and x>0 for x in (point,tick_size))
                or not 0<=digits<=8 or stops_level<0):
            raise ValueError("Invalid path-study instrument metadata")
        self.instrument = dict(point=point,tick_size=tick_size,digits=digits,
                               min_distance=stops_level*point,metadata_role="current_proxy")
        self.month = None
        self.parts = []
        self.studies = {}
        self.m5_studies = {}
        self.reverse = {}
        self.bad = False

    def _finish(self, source):
        if self.month is None:
            return
        if not self.bad and self.parts:
            import numpy as np
            arrays = tuple(np.concatenate([p[k] for p in self.parts]) for k in range(3))
            if self.on_month is not None:
                self.on_month(self.month, source.minutes[self.month], arrays, self.instrument)
            self.reverse[self.month] = []
            self.studies[self.month] = evaluate_month(
                source.minutes[self.month], arrays, self.instrument, reverse=self.reverse[self.month])
            self.m5_studies[self.month] = evaluate_month(source.minutes[self.month],arrays,self.instrument,300)
        self.parts = []
        self.bad = False
        self.month = None

    def add_day(self, day, ticks, row, source):
        month = day.isoformat()[:7]
        if month != self.month:
            self._finish(source)
        if month not in structure.MONTHS:
            return
        self.month = month
        if not structure.native_day_ok(row):
            self.bad = True
            self.parts = []
        elif not self.bad and row["ticks"]:
            self.parts.append(tuple(ticks[k].copy() for k in ("time_msc","bid","ask")))

    def finalize(self, source, structural):
        self._finish(source)
        meta = dict(schema=1,policy=POLICY,instrument=self.instrument,
                    data_gates=structural["data_gates"],observed_development_only=True,
                    price_series_exported=False,actual_trades=False,automatic_promotion=False)
        if not all(g["pass_gate"] for g in structural["data_gates"].values()):
            return dict(**meta,status="DATA_INADEQUATE",monthly=None,pooled=None)
        if set(self.studies) != set(structure.MONTHS):
            raise ValueError("Incomplete path study on passing native months")
        monthly = {m:dict(complete_bars=s["complete_bars"],partial_buckets=s["partial_buckets"],
                          feature_ready=s["feature_ready"],families=summarize([s]))
                   for m,s in self.studies.items()}
        adequate = all(m["families"]["pullback"]["retained"]>=POLICY["minimum_retained_month"]
                       and (m["families"]["pullback"]["path_fraction"] or 0)>=POLICY["minimum_path_fraction"]
                       and m["families"]["ema"]["retained"]>0 for m in monthly.values())
        return dict(**meta,status="DESCRIPTIVE_COMPLETE",monthly=monthly,
                    pooled=summarize(list(self.studies.values())),descriptive_sample_screen=adequate)


def markdown(result):
    lines=["","## MVP-02E-08A-03 — native tick entry paths","",f"Status: **{result['status']}**.",
           "Indicative quote responses in initial risk units R, not actual fills or account returns."]
    if result["pooled"] is None:
        return lines+["Strict native data gate failed; all metrics suppressed."]
    def fmt(x):
        return "N/A" if x is None else f"{x:.4f}"
    lines+=["","| Month/family | Detected | Path available | Admissible | Retained | SL / TP / timeout | Barrier R | Horizon R |",
            "| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |"]
    for month,families in [*((m,s["families"]) for m,s in result["monthly"].items()),("pooled",result["pooled"])]:
        for family,v in families.items():
            n=v["outcomes"]
            lines.append(f"| {month}/{family} | {v['detected']} | {v['path_available']} | {v['admissible']} | {v['retained']} | {n['SL']} / {n['TP']} / {n['TIMEOUT']} | {fmt(v['mean_barrier_r'])} | {fmt(v['mean_horizon_r'])} |")
    return lines+["",f"Descriptive sample screen: {result['descriptive_sample_screen']}.",
                  "No parameter selection, candidate approval, or prospective data access."]

def comparison_decision(monthly, pooled, family):
    def adequate(chart):
        return all(s["families"][family]["retained"] >= POLICY["minimum_retained_month"]
                   and (s["families"][family]["path_fraction"] or 0.) >= POLICY["minimum_path_fraction"]
                   for s in monthly[chart].values())
    gates = {chart:adequate(chart) for chart in ("M5","M15")}
    if not all(gates.values()):
        return dict(adequacy=gates, checks=None, verdict="INCONCLUSIVE")
    m5, m15 = pooled["M5"][family], pooled["M15"][family]
    checks = dict(positive_each_month=all(s["families"][family]["mean_barrier_r"]>0
                                          for s in monthly["M5"].values()),
                  improves_pooled=m5["mean_barrier_r"]>m15["mean_barrier_r"],
                  improves_three_months=sum(monthly["M5"][m]["families"][family]["mean_barrier_r"] >
                                            monthly["M15"][m]["families"][family]["mean_barrier_r"]
                                            for m in structure.MONTHS)>=3,
                  retains_at_least_as_many=m5["retained"]>=m15["retained"])
    return dict(adequacy=gates,checks=checks,
                verdict="M5_RESEARCH_LEAD_ONLY" if all(checks.values()) else "NO_M5_ADVANCE")


def timeframe_comparison(collector, structural):
    meta = dict(schema=1, months_requested=list(structure.MONTHS), data_gates=structural["data_gates"],
                instrument=collector.instrument, policy=dict(seconds={"M5":300,"M15":900},
                    horizon_seconds=7200, horizon_bars={"M5":24,"M15":8},
                    bar_based_lookbacks=True, **{k:v for k,v in POLICY.items() if k!="horizon_bars"}),
                observed_development_only=True,actual_trades=False,price_series_exported=False,
                automatic_promotion=False,primary_family="pullback")
    if not all(g["pass_gate"] for g in structural["data_gates"].values()):
        return dict(**meta,status="DATA_INADEQUATE",monthly=None,pooled=None,decisions=None)
    studies = {"M5":collector.m5_studies,"M15":collector.studies}
    if any(set(v)!=set(structure.MONTHS) for v in studies.values()):
        raise ValueError("Incomplete timeframe comparison")
    monthly = {chart:{m:dict(complete_bars=s["complete_bars"],partial_buckets=s["partial_buckets"],
                            feature_ready=s["feature_ready"],families=summarize([s],include_spread=True))
                      for m,s in v.items()} for chart,v in studies.items()}
    pooled = {chart:summarize(list(v.values()),include_spread=True) for chart,v in studies.items()}
    return dict(**meta,status="DESCRIPTIVE_COMPLETE",monthly=monthly,pooled=pooled,
                decisions={k:comparison_decision(monthly,pooled,k) for k in FAMILIES})


def comparison_markdown(result):
    lines=["","## MVP-02E-08A-04 — M5 versus M15","",f"Status: **{result['status']}**.",
           "Same native development months, same bar-based rules, fixed two-hour clock horizon."]
    if result["pooled"] is None:
        return lines+["All metrics suppressed because strict native gate failed."]
    def fmt(x):
        return "N/A" if x is None else f"{x:.4f}"
    lines+=["","| Chart/family | Detected | Admissible | Retained | Barrier R | Horizon R | Spread / R | Decision |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for chart,v in result["pooled"].items():
        for k,r in v.items():
            lines.append(f"| {chart}/{k} | {r['detected']} | {r['admissible']} | {r['retained']} | {fmt(r['mean_barrier_r'])} | {fmt(r['mean_horizon_r'])} | {fmt(r['mean_spread_r'])} | {result['decisions'][k]['verdict']} |")
    return lines+["","No actual fills, independent OOS or strategy approval; full monthly aggregate results in timeframe-comparison.json."]


def direction_report(collector, paths):
    """Observed M15 only. One paired contrast per retained crossover."""
    report = dict(schema=1, observed_development_only=True, actual_trades=False,
                  automatic_promotion=False, status="INCONCLUSIVE", reason="data_gate")
    if paths["status"] != "DESCRIPTIVE_COMPLETE":
        return report
    monthly = {}
    all_pairs = []
    for month in structure.MONTHS:
        rows = collector.studies[month]["families"]["ema"]["retained"]
        reverse = collector.reverse[month]
        if not rows or len(rows) != len(reverse) or any(v is None for v in reverse):
            return dict(report, reason="empty_or_unmatched", month=month)
        pairs = [(r["barrier_r"], v) for r, v in zip(rows, reverse)]
        if not all(math.isfinite(x) for pair in pairs for x in pair):
            return dict(report, reason="nonfinite", month=month)
        monthly[month] = direction_stats(pairs)
        all_pairs.extend(pairs)
    pooled = direction_stats(all_pairs)
    report.update(monthly=monthly, pooled=pooled)
    if pooled["n"] != 133 or round(pooled["ema"], 5) != .10793:
        return dict(report, reason="baseline_changed")
    positives = sum(m["edge"] > 0 for m in monthly.values())
    lead = pooled["edge"] > 0 and positives >= 3 and pooled["after_005"]["ema"] > 0
    return dict(report, status="DIRECTION_LEAD_ONLY" if lead else "DO_NOT_ADVANCE",
                positive_months=positives, reason=None)


def direction_stats(pairs):
    ema = fmean(a for a, b in pairs)
    reverse = fmean(b for a, b in pairs)
    means = dict(ema=ema, reverse=reverse, coin=(ema + reverse) / 2)
    return dict(**means, n=len(pairs), edge=(ema - reverse) / 2,
                after_005={k:v-.05 for k,v in means.items()},
                after_010={k:v-.10 for k,v in means.items()})


def direction_lines(report):
    lines = ["", "### EMA direction vs fair coin (observed M15, quote R only)",
             "Same timestamps, spread included. Extra cost scenarios are illustrative.",
             report["status"] + " " + (report["reason"] or "")]
    if "monthly" in report:
        lines += ["", "|Month|N|EMA|Reverse|Fair coin|Edge|EMA less .05|EMA less .10|",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for m, r in dict(report["monthly"], pooled=report["pooled"]).items():
            lines.append(f"|{m}|{r['n']}|{r['ema']:.5f}|{r['reverse']:.5f}|{r['coin']:.5f}|"
                         f"{r['edge']:.5f}|{r['after_005']['ema']:.5f}|{r['after_010']['ema']:.5f}|")
    return lines
