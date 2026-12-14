"""Read-only MT5 history quality inventory. No signals, trades, or price-series export."""
import argparse
import hashlib
import json
import math
import os
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# Frozen calendar inventory, no outcome-based date selection. Half-open UTC API dates.
PERIODS = (
    ("recent-six-months", "2026-06-01", "2026-12-01", "observed-calendar"),
    ("recent-extension", "2026-12-01", "2026-12-13", "partly-observed-calendar"),
    ("reserve-2024-q4", "2024-10-01", "2025-01-01", "reserve-candidate"),
    ("probe-2021-q1", "2021-01-11", "2021-01-18", "sample-only"),
    ("probe-2021-q2", "2021-04-12", "2021-04-19", "sample-only"),
    ("probe-2021-q3", "2021-07-12", "2021-07-19", "sample-only"),
    ("probe-2021-q4", "2021-10-11", "2021-10-18", "sample-only"),
)
POLICY = dict(minute_coverage=.99, valid_quote_fraction=.999, min_weekday_activity=.90,
              required_recent_months=6, max_api_attempts=2, gap_warning_seconds=300)
SERVER = "LiteFinance-MT5-Demo"


def write_json(path, data):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    tmp.replace(path)


def days(start,end):
    current=date.fromisoformat(start)
    stop=date.fromisoformat(end)
    while current<stop:
        yield current
        current+=timedelta(days=1)


def day_bounds(day):
    start=datetime.combine(day,datetime.min.time(),tzinfo=timezone.utc)
    end=start+timedelta(days=1)
    return start,end


def describe_day(day, rates, ticks, tick_error=None, rate_error=None):
    """Arrays are native API rows, not generated tester ticks. Do not retain price values."""
    import numpy as np
    start,end=day_bounds(day)
    lo,hi=int(start.timestamp()),int(end.timestamp())
    result=dict(day=day.isoformat(),weekday=day.weekday()<5,rate_error=rate_error,tick_error=tick_error,
                bars=0,ticks=0,valid_ticks=0,covered_minutes=0,invalid_bars=0,
                out_of_range_ticks=0,out_of_range_bars=0,unordered_ticks=0,unordered_bars=0,
                duplicate_bar_times=0,equal_tick_timestamps=0,tick_only_minutes=0,
                internal_gap_minutes=0,largest_internal_gap_seconds=0,
                first_tick_msc=None,last_tick_msc=None,spread_median=None,spread_p95=None,
                bar_sha256=None,tick_sha256=None,
                returned_bar_min_epoch=None,returned_bar_max_epoch=None)
    bt=np.array([],dtype=np.int64)
    tm=np.array([],dtype=np.int64)
    if rates is not None:
        result["bar_sha256"]=hashlib.sha256(rates.tobytes()).hexdigest()
        rt=rates["time"].astype(np.int64)
        if len(rt):
            result["returned_bar_min_epoch"]=int(rt.min())
            result["returned_bar_max_epoch"]=int(rt.max())
        in_range=(rt>=lo)&(rt<hi)
        result["out_of_range_bars"]=int((~in_range).sum())
        valid=in_range&(rt%60==0)&np.isfinite(rates["open"])&np.isfinite(rates["high"])&np.isfinite(rates["low"])&np.isfinite(rates["close"])
        valid=valid&(rates["low"]>0)&(rates["high"]>=rates["open"])&(rates["high"]>=rates["close"])&(rates["low"]<=rates["open"])&(rates["low"]<=rates["close"])
        result["invalid_bars"]=int((~valid).sum())
        result["unordered_bars"]=int((np.diff(rt)<0).sum())
        result["duplicate_bar_times"]=int(len(rt)-len(np.unique(rt)))
        bt=np.unique(rt[valid])
        result["bars"]=int(len(bt))
    if ticks is not None:
        result["tick_sha256"]=hashlib.sha256(ticks.tobytes()).hexdigest()
        ts=ticks["time_msc"].astype(np.int64)
        in_range=(ts>=lo*1000)&(ts<hi*1000)
        result["out_of_range_ticks"]=int((~in_range).sum())
        valid=in_range&np.isfinite(ticks["bid"])&np.isfinite(ticks["ask"])&(ticks["bid"]>0)&(ticks["ask"]>=ticks["bid"])
        result["ticks"]=int(len(ts))
        result["valid_ticks"]=int(valid.sum())
        result["unordered_ticks"]=int((np.diff(ts)<0).sum())
        # Same millisecond can contain multiple legitimate updates; not an error by itself.
        result["equal_tick_timestamps"]=int((np.diff(ts)==0).sum())
        if valid.any():
            vs=ts[valid]
            tm=np.unique((vs//60000)*60)
            result["first_tick_msc"]=int(vs.min())
            result["last_tick_msc"]=int(vs.max())
            spread=ticks["ask"][valid]-ticks["bid"][valid]
            result["spread_median"]=float(np.median(spread))
            result["spread_p95"]=float(np.percentile(spread,95))
    result["covered_minutes"]=int(len(np.intersect1d(bt,tm)))
    result["tick_only_minutes"]=int(len(np.setdiff1d(tm,bt)))
    # Gaps inside contiguous native M1 sessions: bar-backed missing quote minutes.
    missing=np.setdiff1d(bt,tm)
    result["internal_gap_minutes"]=int(len(missing))
    if len(missing):
        runs=np.split(missing,np.flatnonzero(np.diff(missing)!=60)+1)
        result["largest_internal_gap_seconds"]=int(max(map(len,runs))*60)
    return result


def summarize(rows):
    if not rows:
        raise ValueError("No requested days")
    fields=("bars","ticks","valid_ticks","covered_minutes","invalid_bars","out_of_range_ticks",
            "out_of_range_bars","unordered_ticks","unordered_bars","duplicate_bar_times","tick_only_minutes","internal_gap_minutes")
    result={k:sum(r[k] for r in rows) for k in fields}
    weekdays=[r for r in rows if r["weekday"]]
    result.update(days=len(rows),weekday_days=len(weekdays),weekday_active=sum(r["bars"]>0 for r in weekdays),
                  days_with_ticks=sum(r["valid_ticks"]>0 for r in rows),
                  empty_weekdays=[r["day"] for r in weekdays if not r["bars"] and not r["ticks"]],
                  api_error_days=[r["day"] for r in rows if r["rate_error"] is not None or r["tick_error"] is not None],
                  largest_internal_gap_seconds=max(r["largest_internal_gap_seconds"] for r in rows))
    result["minute_coverage"]=result["covered_minutes"]/result["bars"] if result["bars"] else None
    result["valid_quote_fraction"]=result["valid_ticks"]/result["ticks"] if result["ticks"] else None
    result["weekday_activity"]=result["weekday_active"]/len(weekdays) if weekdays else None
    result["quality_screen"]=bool(result["bars"] and result["ticks"] and not result["api_error_days"] and
        result["minute_coverage"]>=POLICY["minute_coverage"] and result["valid_quote_fraction"]>=POLICY["valid_quote_fraction"] and
        result["weekday_activity"] is not None and result["weekday_activity"]>=POLICY["min_weekday_activity"] and
        not any(result[k] for k in ("invalid_bars","out_of_range_ticks","out_of_range_bars","unordered_ticks","unordered_bars","duplicate_bar_times")))
    return result


def report(rows):
    by_period=defaultdict(list)
    by_month=defaultdict(list)
    for row in rows:
        by_period[row["period"]].append(row)
        if row["period"]=="recent-six-months":
            by_month[row["day"][:7]].append(row)
    expected={(name,d.isoformat()) for name,start,end,_ in PERIODS for d in days(start,end)}
    actual=[(r["period"],r["day"]) for r in rows]
    if len(actual)!=len(set(actual)) or set(actual)!=expected:
        raise ValueError("Incomplete or duplicated frozen day inventory")
    periods={name:dict(role=role,**summarize(by_period[name])) for name,_,_,role in PERIODS}
    months={month:summarize(data) for month,data in sorted(by_month.items())}
    six_month_screen=len(months)==POLICY["required_recent_months"] and all(m["quality_screen"] for m in months.values())
    return dict(periods=periods,recent_months=months,
                verdict="COVERAGE_SCREEN_PASSED" if six_month_screen else "COVERAGE_INCOMPLETE_OR_UNVERIFIED",
                six_month_screen=six_month_screen,
                full_real_tick_history_proven=False,holdout_approved=False,automatic_promotion=False)


def final_payload(lock, rows):
    # The plan and measured period summaries have different schemas.
    # Preserve both explicitly; refuse any unexpected collision.
    result=report(rows)
    if "periods" not in lock or "requested_periods" in lock:
        raise ValueError("Invalid history audit lock")
    metadata={k:v for k,v in lock.items() if k!="periods"}
    metadata["requested_periods"]=lock["periods"]
    if metadata.keys() & result.keys():
        raise ValueError("Conflicting history audit report keys")
    return {**metadata,**result}


def session(mt5,args,identity):
    a,t=mt5.account_info(),mt5.terminal_info()
    if (a is None or t is None or not t.connected or a.login!=args.login or a.server!=args.server
        or a.trade_mode!=0 or a.trade_allowed or Path(t.path).resolve()!=args.terminal.parent.resolve()
        or Path(t.data_path).resolve()!=args.terminal.parent.resolve()):
        raise RuntimeError("HISTORY_AUDIT_SESSION_NOT_VERIFIED")
    if identity["server"]!=args.server or identity["canonical"]!="XAUUSD" or identity["symbol"]!="XAUUSD_o":
        raise RuntimeError("Unexpected gold instrument")
    s=mt5.symbol_info(identity["symbol"])
    if s is None or s.custom or s.trade_contract_size!=identity["properties"]["contract_size"] or s.point!=identity["properties"]["point"]:
        raise RuntimeError("History instrument metadata changed")


def fetch(mt5,call):
    # No retry based on outcomes; only failed API requests. Empty is retained, not filled.
    for attempt in range(POLICY["max_api_attempts"]):
        value=call()
        if value is not None:
            code=int(mt5.last_error()[0])
            return value, None if code==1 else code
        error=int(mt5.last_error()[0])
        if attempt+1<POLICY["max_api_attempts"]:
            time.sleep(1)
    return None,error


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--terminal",required=True,type=Path)
    parser.add_argument("--login",required=True,type=int)
    parser.add_argument("--server",required=True,choices=[SERVER])
    parser.add_argument("--reports",required=True,type=Path)
    parser.add_argument("--commit",required=True)
    args=parser.parse_args()
    import MetaTrader5 as mt5
    identity=json.loads((args.reports/"symbol-resolution.json").read_text(encoding="utf-8-sig"))
    if not mt5.initialize(str(args.terminal),portable=True,timeout=30000):
        raise RuntimeError("HISTORY_AUDIT_IPC_INITIALIZE_FAILED")
    try:
        session(mt5,args,identity)
        symbol=identity["symbol"]
        if not mt5.symbol_select(symbol,True):
            raise RuntimeError("HISTORY_AUDIT_SYMBOL_SELECT_FAILED")
        lock=dict(schema=1,source_commit=args.commit,server=args.server,symbol=symbol,
                  api_version=mt5.__version__,terminal_version=list(mt5.version()),
                  terminal_maxbars=int(mt5.terminal_info().maxbars),
                  policy=POLICY,periods=PERIODS,calendar="UTC API epochs, no claim of server-session equivalence",
                  price_series_exported=False)
        write_json(args.reports/"data-audit-lock.json",lock)
        rows=[]
        for name,start,end,_ in PERIODS:
            for day in days(start,end):
                left,right=day_bounds(day)
                # copy_rates_range includes end bar; request last whole second.
                # Tick API also accepts inclusive seconds. Fetch end second and explicitly
                # filter the exact following boundary; do not silently accept other leakage.
                rates,re=fetch(mt5,lambda:mt5.copy_rates_range(symbol,mt5.TIMEFRAME_M1,left,right-timedelta(seconds=1)))
                ticks,te=fetch(mt5,lambda:mt5.copy_ticks_range(symbol,left,right,mt5.COPY_TICKS_ALL))
                if ticks is not None:
                    boundary=int(right.timestamp())*1000
                    ticks=ticks[ticks["time_msc"]!=boundary]
                row=describe_day(day,rates,ticks,te,re)
                row["period"]=name
                rows.append(row)
                # Retain partial metadata even on later interruption. Never export raw prices.
                write_json(args.reports/"data-audit-days.json",rows)
                print(f"HISTORY DAY {name} {day.isoformat()} bars={row['bars']} ticks={row['ticks']} covered={row['covered_minutes']}",flush=True)
            session(mt5,args,identity)
        result=final_payload(lock,rows)
        write_json(args.reports/"data-audit.json",result)
        lines=["# MVP-02E-06A — historical data audit","","Read-only native history; no strategy or price-return analysis.",
               f"Coverage verdict: **{result['verdict']}**.","",
               "| Period | M1 bars | Native ticks | Covered M1 % | Valid quotes % | Quality screen |",
               "| --- | ---: | ---: | ---: | ---: | --- |"]
        def pct(v):
            return "N/A" if v is None else f"{100*v:.3f}"
        for name,m in [*result["periods"].items(),*result["recent_months"].items()]:
            lines.append(f"| {name} | {m['bars']} | {m['ticks']} | {pct(m['minute_coverage'])} | {pct(m['valid_quote_fraction'])} | {m['quality_screen']} |")
        lines+=["","M1-backed coverage is not proof of complete tick history or native tester replay.",
                 "Empty days, holiday/session ambiguity, API failures and independent holdout eligibility require review.",
                 "2021 weeks are samples only. No raw price series, strategy signals or returns were exported."]
        (args.reports/"data-audit.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
        print(f"DATA AUDIT COMPLETE: {result['verdict']}",flush=True)
    finally:
        mt5.shutdown()


if __name__=="__main__":
    main()
