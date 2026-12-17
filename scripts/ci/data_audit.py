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

import market_structure as structure
import entry_path as entry_path
import ema_sides
import ema_sessions
import ema_robustness
import ema_replay
import tight_channel as tight_channel
import channel_direction as channel_direction
import trading_range as trading_range
import range_edge as range_edge
import cycle_audit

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
REQUIRED_MAXBARS = 1000000
OHLC_TOLERANCE_POINTS = .5
OHLC_FIELDS = ("open","high","low","close")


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


def clock_metadata(mt5, symbol, now=time.time, pause=time.sleep):
    """Compare advancing symbol metadata to runner UTC, without reading any price fields."""
    offsets = []
    previous = 0
    for attempt in range(13):
        if attempt:
            pause(1)
        before = now()
        info = mt5.symbol_info(symbol)
        after = now()
        stamp = getattr(info, "time", 0) or 0
        if not stamp or stamp == previous or not 0 <= after-before <= 1:
            continue
        if stamp < previous:
            return dict(status="UNVERIFIED", reason="nonmonotone")
        previous = stamp
        delta = stamp - (before+after)/2
        hours = round(delta/3600)
        if hours not in (0,2,3) or abs(delta-hours*3600)>4:
            offsets.clear()
            continue
        offsets.append(hours)
        if len(offsets)>=3 and len(set(offsets[-3:]))==1:
            return dict(status="OBSERVED_ONLY", relative_to_runner_utc_hours=hours,
                        advancing_samples=3, historical_offset_verified=False)
    return dict(status="UNVERIFIED", reason="insufficient_fresh_updates")


def day_bounds(day):
    start=datetime.combine(day,datetime.min.time(),tzinfo=timezone.utc)
    end=start+timedelta(days=1)
    return start,end


def require_maxbars(terminal):
    actual=int(terminal.maxbars)
    if actual<REQUIRED_MAXBARS:
        raise RuntimeError(f"HISTORY_MAXBARS_NOT_APPLIED expected>={REQUIRED_MAXBARS} actual={actual}")
    return actual


def compare_bid_ohlc(rates,ticks,point):
    """Compare only valid, chronological input arrays from the same API day.
    Use observed bid samples (including unchanged bid on ask-only updates).
    No interpolation, volume inference, exported prices or time shifting.
    """
    import numpy as np
    if not math.isfinite(point) or point<=0:
        raise ValueError("Invalid broker point")
    result=dict(ohlc_compared=0,ohlc_matching=0,ohlc_mismatched=0,
                ohlc_skipped_order=0,ohlc_max_delta_points=None,
                **{f"ohlc_{field}_mismatches":0 for field in OHLC_FIELDS})
    if rates is None or ticks is None or not len(rates) or not len(ticks):
        return result
    rt=rates["time"].astype(np.int64)
    ts=ticks["time_msc"].astype(np.int64)
    if (np.diff(rt)<=0).any() or (np.diff(ts)<0).any():
        result["ohlc_skipped_order"]=1
        return result
    minute=(ts//60000)*60
    starts=np.r_[0,np.flatnonzero(np.diff(minute)!=0)+1]
    ends=np.r_[starts[1:]-1,len(ts)-1]
    bid=ticks["bid"]
    derived=np.column_stack((bid[starts],np.maximum.reduceat(bid,starts),
                             np.minimum.reduceat(bid,starts),bid[ends]))
    _,native_idx,tick_idx=np.intersect1d(rt,minute[starts],assume_unique=True,return_indices=True)
    if not len(native_idx):
        return result
    native=np.column_stack([rates[field][native_idx] for field in OHLC_FIELDS])
    delta=np.abs(native-derived[tick_idx])/point
    bad=delta>OHLC_TOLERANCE_POINTS+1e-8
    mismatch=bad.any(axis=1)
    result.update(ohlc_compared=int(len(native_idx)),ohlc_matching=int((~mismatch).sum()),
                  ohlc_mismatched=int(mismatch.sum()),ohlc_max_delta_points=float(delta.max()))
    result.update({f"ohlc_{field}_mismatches":int(bad[:,i].sum()) for i,field in enumerate(OHLC_FIELDS)})
    return result


def describe_day(day, rates, ticks, tick_error=None, rate_error=None, *, point=None):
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
    valid_rates=valid_ticks=None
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
        valid_rates=rates[valid]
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
        valid_ticks=ticks[valid]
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
    if point is not None:
        result.update(compare_bid_ohlc(valid_rates,valid_ticks,point))
    return result


def summarize(rows):
    if not rows:
        raise ValueError("No requested days")
    fields=("bars","ticks","valid_ticks","covered_minutes","invalid_bars","out_of_range_ticks",
            "out_of_range_bars","unordered_ticks","unordered_bars","duplicate_bar_times","tick_only_minutes","internal_gap_minutes")
    result={k:sum(r[k] for r in rows) for k in fields}
    # The original 06A quality screen is unchanged; OHLC parity is a separate
    # diagnostic, not a way to substitute derived bars for missing native bars.
    if any("ohlc_compared" in r for r in rows):
        if not all("ohlc_compared" in r for r in rows):
            raise ValueError("Incomplete OHLC diagnostics")
        keys=("ohlc_compared","ohlc_matching","ohlc_mismatched","ohlc_skipped_order",
              *[f"ohlc_{field}_mismatches" for field in OHLC_FIELDS])
        result.update({k:sum(r[k] for r in rows) for k in keys})
        deltas=[r["ohlc_max_delta_points"] for r in rows if r["ohlc_max_delta_points"] is not None]
        result["ohlc_max_delta_points"]=max(deltas,default=None)
        result["ohlc_match_fraction"]=(result["ohlc_matching"]/result["ohlc_compared"]
                                       if result["ohlc_compared"] else None)
        result["ohlc_native_comparison_fraction"]=(result["ohlc_compared"]/result["bars"]
                                                  if result["bars"] else None)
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


def warmup_period(mt5,symbol,start,end):
    """Fixed range request triggers native M1 history download before daily reads.
    This is metadata only; an empty or clipped response is not a pass.
    """
    import numpy as np
    left=day_bounds(date.fromisoformat(start))[0]
    right=day_bounds(date.fromisoformat(end))[0]
    rates,error=fetch(mt5,lambda:mt5.copy_rates_range(symbol,mt5.TIMEFRAME_M1,left,right-timedelta(seconds=1)))
    result=dict(start=start,end=end,error=error,returned=0,in_range=0,
                first_epoch=None,last_epoch=None)
    if rates is not None and len(rates):
        rt=rates["time"].astype(np.int64)
        inside=(rt>=int(left.timestamp()))&(rt<int(right.timestamp()))
        result.update(returned=len(rt),in_range=int(inside.sum()),
                      first_epoch=int(rt.min()),last_epoch=int(rt.max()))
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--terminal",required=True,type=Path)
    parser.add_argument("--login",required=True,type=int)
    parser.add_argument("--server",required=True,choices=[SERVER])
    parser.add_argument("--reports",required=True,type=Path)
    parser.add_argument("--commit",required=True)
    parser.add_argument("--review-certificate", type=Path, help="Local opt-in for encrypted 08R-01 human review")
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
        actual_maxbars=require_maxbars(mt5.terminal_info())
        info=mt5.symbol_info(symbol)
        # ENUM_SYMBOL_CHART_MODE: 0 = bid; never compare a Last-based chart to bid.
        if info is None or info.chart_mode!=0 or not math.isfinite(info.point) or info.point<=0:
            raise RuntimeError("HISTORY_AUDIT_BID_CHART_NOT_VERIFIED")
        point=float(info.point)
        clock_check=clock_metadata(mt5,symbol)
        session(mt5,args,identity)
        lock=dict(schema=1,source_commit=args.commit,server=args.server,symbol=symbol,
                  api_version=mt5.__version__,terminal_version=list(mt5.version()),
                  terminal_maxbars=actual_maxbars,requested_maxbars=REQUIRED_MAXBARS,
                  chart_mode="bid",point=point,ohlc_tolerance_points=OHLC_TOLERANCE_POINTS,
                  policy=POLICY,periods=PERIODS,calendar="UTC API epochs, no claim of server-session equivalence",
                  price_series_exported=False)
        write_json(args.reports/"data-audit-lock.json",lock)
        rows=[]
        warmups=[]
        structure_collector=structure.Collector()
        study=ema_robustness.Study()
        path_collector=entry_path.Collector(point,float(info.trade_tick_size),int(info.digits),
                                            int(info.trade_stops_level),on_month=study.month)
        for name,start,end,_ in PERIODS:
            warmup=warmup_period(mt5,symbol,start,end)
            warmup["period"]=name
            warmups.append(warmup)
            write_json(args.reports/"data-audit-warmup.json",warmups)
            print(f"HISTORY WARMUP {name} returned={warmup['returned']} in_range={warmup['in_range']} error={warmup['error']}",flush=True)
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
                row=describe_day(day,rates,ticks,te,re,point=point)
                row["period"]=name
                rows.append(row)
                structure_collector.add_day(day,rates,ticks,row)
                path_collector.add_day(day,ticks,row,structure_collector)
                # Retain partial metadata even on later interruption. Never export raw prices.
                write_json(args.reports/"data-audit-days.json",rows)
                print(f"HISTORY DAY {name} {day.isoformat()} bars={row['bars']} ticks={row['ticks']} covered={row['covered_minutes']}",flush=True)
            session(mt5,args,identity)
            if require_maxbars(mt5.terminal_info())!=actual_maxbars:
                raise RuntimeError("HISTORY_MAXBARS_CHANGED")
        result=final_payload(lock,rows)
        result["history_warmup"]=warmups
        write_json(args.reports/"data-audit.json",result)
        structural=structure_collector.finalize(result["recent_months"])
        structural.update(source_commit=args.commit,server=args.server,symbol=symbol)
        write_json(args.reports/"market-structure.json",structural)
        paths=path_collector.finalize(structure_collector,structural)
        paths.update(source_commit=args.commit,server=args.server,symbol=symbol)
        write_json(args.reports/"entry-path.json",paths)
        candidate=study.reference.report(structural)
        candidate.update(source_commit=args.commit,server=args.server,symbol=symbol,
                         instrument=path_collector.instrument)
        write_json(args.reports/"ema-replay.json",candidate)
        print("\n".join(ema_replay.lines(candidate)),flush=True)
        robustness=study.report(candidate,structural)
        robustness.update(source_commit=args.commit,server=args.server,symbol=symbol,
                          symbol_clock_metadata=clock_check)
        print("SYMBOL CLOCK METADATA",clock_check,flush=True)
        write_json(args.reports/"ema-robustness.json",robustness)
        print("\n".join(ema_robustness.lines(robustness)),flush=True)
        control=entry_path.direction_report(path_collector,paths)
        control.update(source_commit=args.commit,server=args.server,symbol=symbol)
        write_json(args.reports/"ema-direction.json",control)
        print("\n".join(entry_path.direction_lines(control)),flush=True)
        sides=ema_sides.report(path_collector,control)
        sides.update(source_commit=args.commit,server=args.server,symbol=symbol)
        write_json(args.reports/"ema-sides.json",sides)
        print("\n".join(ema_sides.lines(sides)),flush=True)
        sessions=ema_sessions.report(path_collector,sides)
        sessions.update(source_commit=args.commit,server=args.server,symbol=symbol)
        write_json(args.reports/"ema-sessions.json",sessions)
        print("\n".join(ema_sessions.lines(sessions)),flush=True)
        comparison=entry_path.timeframe_comparison(path_collector,structural)
        comparison.update(source_commit=args.commit,server=args.server,symbol=symbol)
        write_json(args.reports/"timeframe-comparison.json",comparison)
        channel=tight_channel.report(structure_collector,structural)
        channel.update(source_commit=args.commit,server=args.server,symbol=symbol)
        write_json(args.reports/"tight-channel.json",channel)
        horizons=tight_channel.horizon_report(structure_collector,structural,channel)
        horizons.update(source_commit=args.commit,server=args.server,symbol=symbol)
        write_json(args.reports/"tight-channel-horizons.json",horizons)
        direction=channel_direction.report(structure_collector,structural,horizons)
        direction.update(source_commit=args.commit,server=args.server,symbol=symbol)
        write_json(args.reports/"tight-channel-direction.json",direction)
        ranges=trading_range.report(structure_collector,structural)
        ranges.update(source_commit=args.commit,server=args.server,symbol=symbol)
        write_json(args.reports/"trading-range.json",ranges)
        edges=range_edge.report(structure_collector,structural,ranges)
        edges.update(source_commit=args.commit,server=args.server,symbol=symbol)
        write_json(args.reports/"trading-range-edge.json",edges)
        lines=["# MVP-02E-06A-02 — historical data audit","","Read-only native history; aggregate research diagnostics only.",
               f"Verified terminal MaxBars: {actual_maxbars}.",
               f"Coverage verdict: **{result['verdict']}**.","",
               "| Period | M1 bars | Native ticks | Covered M1 % | Valid quotes % | Quality screen |",
               "| --- | ---: | ---: | ---: | ---: | --- |"]
        def pct(v):
            return "N/A" if v is None else f"{100*v:.3f}"
        for name,m in [*result["periods"].items(),*result["recent_months"].items()]:
            lines.append(f"| {name} | {m['bars']} | {m['ticks']} | {pct(m['minute_coverage'])} | {pct(m['valid_quote_fraction'])} | {m['quality_screen']} |")
        lines+=["","## Bid tick-derived OHLC diagnostics","",
                 "| Period | Compared native M1 | Matched OHLC | Match % | Native comparison % |",
                 "| --- | ---: | ---: | ---: | ---: |"]
        for name,m in [*result["periods"].items(),*result["recent_months"].items()]:
            lines.append(f"| {name} | {m['ohlc_compared']} | {m['ohlc_matching']} | {pct(m['ohlc_match_fraction'])} | {pct(m['ohlc_native_comparison_fraction'])} |")
        lines+=["","M1-backed coverage is not proof of complete tick history or native tester replay.",
                 "OHLC match is same-feed consistency only. Missing native minutes are not replaced.",
                 "Empty days, holiday/session ambiguity, API failures and independent holdout eligibility require review.",
                 "2021 weeks are samples only. No raw price series, individual strategy signals or event returns were exported."]
        lines+=structure.markdown(structural)
        lines+=entry_path.markdown(paths)
        lines+=entry_path.direction_lines(control)
        lines+=ema_sides.lines(sides)
        lines+=ema_sessions.lines(sessions)
        lines+=ema_replay.lines(candidate)
        lines+=ema_robustness.lines(robustness)
        lines+=entry_path.comparison_markdown(comparison)
        lines+=tight_channel.markdown(channel)
        lines+=tight_channel.horizon_markdown(horizons)
        lines+=channel_direction.markdown(direction)
        lines+=trading_range.markdown(ranges)
        lines+=range_edge.markdown(edges)
        lines+=cycle_audit.write_report(args.reports,args.commit,structure_collector,structural,rows,args.review_certificate)
        (args.reports/"data-audit.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
        print(f"DATA AUDIT COMPLETE: {result['verdict']}",flush=True)
    finally:
        mt5.shutdown()


if __name__=="__main__":
    main()
