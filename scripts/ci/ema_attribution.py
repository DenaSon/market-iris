"""Development-only attribution. Never feed realized path features to entry rules."""
from collections import defaultdict
from math import isfinite, fsum
from statistics import fmean

import entry_path as ep
from ema_sides import COSTS, metrics
from market_structure import MONTHS, complete_bars

CUTS = {"fast_slope": 0., "slow_slope": 0., "distance": .5, "efficiency": .30,
        "body": .5, "volatility": 1., "h1": 0.}


def features(history, side):
    """History ends exactly at the last closed signal candle."""
    bars = history[-107:]
    if len(bars) != 107 or bars[-1].t-bars[-24].t != 23*900:
        raise ValueError("Missing signal context")
    closes = [b.close for b in bars]
    fp, fast = ep.ema_pair(closes, 9)
    sp, slow = ep.ema_pair(closes, 21)
    tr = [max(b.high-b.low, abs(b.high-a.close), abs(b.low-a.close))
          for a,b in zip(bars,bars[1:])]
    atr = fmean(tr[-14:])
    prior = fmean(fmean(tr[-14-k:-k]) for k in range(1,51))
    if atr <= 0:
        raise ValueError("Invalid ATR")
    length = fsum(abs(x-y) for x,y in zip(closes[-21:-1],closes[-20:]))
    b = bars[-1]
    end = (b.t+900)//3600*3600
    # Full prior clock hours only. Never use a partial H1 or a later M15 close.
    hours = [c for i,c in enumerate(history) if i>=3 and (c.t+900)%3600==0
             and c.t-history[i-3].t==2700 and c.t+900<=end]
    h1 = None
    if len(hours)>=24 and hours[-1].t+900==end:
        hourly = [h.close for h in hours[-24:]]
        h1 = side*(ep.ema_pair(hourly,9)[1]-ep.ema_pair(hourly,21)[1])
    return dict(fast_slope=side*(fast-fp)/atr, slow_slope=side*(slow-sp)/atr,
                distance=side*(b.close-slow)/atr,
                efficiency=abs(b.close-closes[-21])/length if length else 0.,
                body=side*(b.close-b.open)/(b.high-b.low) if b.high>b.low else 0.,
                volatility=atr/prior if prior else None, h1=h1)


def group(rows, cost):
    if not rows:
        return dict(n=0)
    results = [r["value"]-cost for r in rows]
    return dict(metrics(results), gross_loss_r=-fsum(v for v in results if v<0),
                mean_peak_r=fmean(r["peak"]-cost for r in rows),
                mean_trough_r=fmean(r["trough"]-cost for r in rows))


def losing_paths(rows, cost):
    losses = [r for r in rows if r["value"]<cost]
    base = group(losses,cost)
    buckets = {"never_positive":[r for r in losses if r["peak"]<=cost],
               "reached_half":[r for r in losses if r["peak"]-cost>=.5],
               "reached_one":[r for r in losses if r["peak"]-cost>=1.]}
    result = {"losses":base}
    for name, subset in buckets.items():
        stats = group(subset,cost)
        stats["loss_share"] = stats.get("gross_loss_r",0.)/base["gross_loss_r"] if losses else None
        result[name] = stats
    return result


def compare(rows, key):
    bins = {"high":[], "low":[], "unknown":[]}
    for r in rows:
        value = r["features"][key]
        if value is None:
            bins["unknown"].append(r)
        else:
            high = value>CUTS[key] if CUTS[key]==0 else value>=CUTS[key]
            bins["high" if high else "low"].append(r)
    out = {}
    for name, subset in bins.items():
        out[name] = {label:dict(pooled=group(subset,COSTS[label]),
                                monthly={m:group([r for r in subset if r["month"]==m],COSTS[label])
                                         for m in MONTHS})
                     for label in ("primary","stress")}
    for result, win in (("winners",True),("losers",False)):
        vals = [r["features"][key] for r in rows if r["features"][key] is not None and
                ((r["value"]>COSTS["primary"]) if win else (r["value"]<COSTS["primary"]))]
        out[result] = fmean(vals) if vals else None
    adequate = all(out[b]["primary"]["pooled"]["n"]>=30 and
                   min(v["n"] for v in out[b]["primary"]["monthly"].values())>=5
                   for b in ("high","low"))
    out["follow_up"] = "insufficient" if not adequate else "none"
    if adequate:
        for a,b in (("high","low"),("low","high")):
            def leads(label):
                x,y = out[a][label],out[b][label]
                return (x["pooled"]["mean_r"]>y["pooled"]["mean_r"] and
                        sum(x["monthly"][m]["mean_r"]>y["monthly"][m]["mean_r"] for m in MONTHS)>=3)
            if all(leads(label) for label in ("primary","stress")):
                out["follow_up"] = a
    return out


def report(candidate, ledger, minutes):
    out = dict(schema=1, status="INCONCLUSIVE", observed_development_only=True,
               automatic_promotion=False, actual_trades=False, thresholds=CUTS)
    if "ledgers" not in candidate or ledger.position or len(ledger.traces)!=151:
        return dict(out, reason="incomplete_replay")
    book = candidate["ledgers"]["all_hours"]
    expected = book["scenarios"]["primary"]["total"]
    if (not expected or expected["n"]!=151 or round(expected["sum_r"],5)!=4.88326
            or expected["profit_factor"] is None or round(expected["profit_factor"],5)!=1.09375):
        return dict(out, reason="baseline_changed")
    histories = {}
    for month in MONTHS:
        bars,_,_ = complete_bars(minutes[month])
        for i,b in enumerate(bars):
            histories[(b.t+900)*1000] = (bars,i)
    rows = []
    for trace in ledger.traces:
        start = trace["start"]
        if start not in histories:
            return dict(out,reason="missing_context")
        bars,i = histories[start]
        signal = ep.signal(bars,i)
        if not signal or signal["ema"]!=trace["side"]:
            return dict(out,reason="signal_mismatch")
        if not all(isfinite(trace[k]) for k in ("peak","trough","value")) or not (
                trace["trough"]<=trace["value"]<=trace["peak"]):
            return dict(out,reason="invalid_path")
        rows.append(dict(trace, features=features(bars[:i+1], trace["side"])))
    if [(r["month"],r["value"]) for r in rows]!=ledger.trades:
        return dict(out,reason="ledger_mismatch")
    if [sum(r["month"]==m for r in rows) for m in MONTHS] != [37,40,43,31]:
        return dict(out,reason="monthly_counts")
    scenarios = {}
    for label in ("primary","stress"):
        cost = COSTS[label]
        partitions = {}
        for field in ("side","exit","month","result"):
            groups = defaultdict(list)
            for r in rows:
                v = r["value"]-cost
                name = ("win" if v>0 else "loss" if v<0 else "flat") if field=="result" else r[field]
                groups[str(name)].append(r)
            partitions[field] = {k:group(sub,cost) for k,sub in groups.items()}
        scenarios[label] = dict(total=group(rows,cost), partitions=partitions,
                                path=losing_paths(rows,cost))
    path = scenarios["primary"]["path"]
    question = "EXIT_RETENTION" if 2*path["reached_half"]["n"]>path["losses"]["n"] else "EARLY_ADVERSITY"
    return dict(out, status="DESCRIPTIVE_ONLY", question=question, scenarios=scenarios,
                contrasts={key:compare(rows,key) for key in CUTS})


def lines(out):
    result = ["", "### EMA trade attribution (observed all hours)", out["status"]]
    if "reason" in out:
        return result+[out["reason"]]
    result += [out["question"], "Primary costs include spread plus .05 R. Stress adds .10 R beyond spread.",
               "", "|Group|N|Sum R|Mean R|PF|Win %|Peak R|Trough R|",
               "|---|---:|---:|---:|---:|---:|---:|---:|"]

    def show(name, s):
        if not s["n"]:
            result.append(f"|{name}|0|-|-|-|-|-|-|")
            return
        pf = "n/a" if s["profit_factor"] is None else f"{s['profit_factor']:.4f}"
        result.append(f"|{name}|{s['n']}|{s['sum_r']:.4f}|{s['mean_r']:.4f}|{pf}|"
                      f"{100*s['win_rate']:.2f}|{s['mean_peak_r']:.4f}|{s['mean_trough_r']:.4f}|")
    for label, sc in out["scenarios"].items():
        show(label,sc["total"])
        for field, parts in sc["partitions"].items():
            for name,stats in parts.items():
                show(f"{label} {field} {name}",stats)
        for name,stats in sc["path"].items():
            show(f"{label} {name}",stats)
    for key, c in out["contrasts"].items():
        for name in ("high","low","unknown"):
            show(f"{key} {name}",c[name]["primary"]["pooled"])
    for key,c in out["contrasts"].items():
        result.append(f"\n{key} follow up {c['follow_up']}, win/loss means {c['winners']} / {c['losers']}")
    return result
