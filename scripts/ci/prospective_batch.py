"""07B: one completed native day on disposable GitHub runner; never a live observation."""
import argparse
import hashlib
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import data_audit as audit
import market_structure as structure

START=date(2026,12,16)
END=START+timedelta(days=56)
SMOKE=date(2026,10,13)
RECOVERY_DAYS=7
ARCHIVE_HOUR=4


def allowed_day(day,clock,smoke=False):
    if clock.tzinfo is None or clock.utcoffset()!=timedelta(0):
        raise ValueError("UTC_CLOCK_REQUIRED")
    if smoke:
        if day!=SMOKE:
            raise ValueError("INVALID_SMOKE_DAY")
        return
    _,close=audit.day_bounds(day)
    if not (START<=day<END and close+timedelta(hours=ARCHIVE_HOUR)<=clock<=close+timedelta(days=RECOVERY_DAYS)):
        raise ValueError("DAY_OUTSIDE_FROZEN_COLLECTION_OR_RECOVERY")


def choose_day(clock,requested=""):
    day=date.fromisoformat(requested) if requested else clock.date()-timedelta(days=1)
    if not requested and not START<=day<END:
        return None
    allowed_day(day,clock)
    return day


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def quality(row):
    if not structure.native_day_ok(row):
        return "QUALITY_INADEQUATE"
    return "NATIVE_PARITY_PASS" if row["bars"] else "EMPTY_UNVERIFIED"


def publish(folder,day,rates,ticks,row,clock,source,point,smoke,run_id,attempt):
    import numpy as np
    folder.mkdir(parents=True,exist_ok=False)
    _,close=audit.day_bounds(day)
    status=quality(row)
    manifest=dict(schema=1,day=day.isoformat(),window_start=START.isoformat(),
                  window_end_exclusive=END.isoformat(),captured_utc=clock.isoformat(),
                  capture_lag_seconds=(clock-close).total_seconds(),
                  source_commit=source,run_id=run_id,run_attempt=attempt,
                  server=audit.SERVER,symbol="XAUUSD_o",chart_mode="bid",point=point,
                  status=status,smoke=smoke,live_observation=False,
                  source_kind="native_history_retrieved_after_close",
                  holdout_approved=False,automatic_promotion=False,audit=row)
    if not smoke:
        raw=folder/"native.npz"
        with raw.open("xb") as f:
            np.savez_compressed(f,rates=rates,ticks=ticks)
        manifest["native_sha256"]=digest(raw)
    audit.write_json(folder/"manifest.json",manifest)
    return status


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",action="store_true")
    parser.add_argument("--day",default="")
    parser.add_argument("--smoke",action="store_true")
    parser.add_argument("--terminal",type=Path)
    parser.add_argument("--login",type=int)
    parser.add_argument("--server",choices=[audit.SERVER])
    parser.add_argument("--reports",type=Path)
    parser.add_argument("--commit")
    args=parser.parse_args()
    clock=datetime.now(timezone.utc)
    if args.plan:
        day=choose_day(clock,args.day)
        print(day.isoformat() if day else "SKIP")
        return
    if not all((args.terminal,args.login,args.server,args.reports,args.commit,args.day)):
        parser.error("Collection identity and day required")
    if not re.fullmatch(r"[0-9a-f]{40}",args.commit):
        raise ValueError("INVALID_SOURCE_COMMIT")
    day=date.fromisoformat(args.day)
    allowed_day(day,clock,args.smoke)
    import MetaTrader5 as mt5
    identity=json.loads((args.reports/"symbol-resolution.json").read_text(encoding="utf-8-sig"))
    if not mt5.initialize(str(args.terminal),portable=True,timeout=30000):
        raise RuntimeError("NATIVE_COLLECTION_INITIALIZE_FAILED")
    try:
        audit.session(mt5,args,identity)
        audit.require_maxbars(mt5.terminal_info())
        symbol=identity["symbol"]
        if not mt5.symbol_select(symbol,True):
            raise RuntimeError("SYMBOL_SELECT_FAILED")
        info=mt5.symbol_info(symbol)
        if info is None or info.chart_mode!=0 or mt5.terminal_info().trade_allowed:
            raise RuntimeError("BID_CHART_OR_DISABLED_TRADING_NOT_VERIFIED")
        point=float(info.point)
        left,right=audit.day_bounds(day)
        audit.warmup_period(mt5,symbol,day.isoformat(),(day+timedelta(days=1)).isoformat())
        rates,rate_error=audit.fetch(mt5,lambda:mt5.copy_rates_range(symbol,mt5.TIMEFRAME_M1,left,right-timedelta(seconds=1)))
        ticks,tick_error=audit.fetch(mt5,lambda:mt5.copy_ticks_range(symbol,left,right,mt5.COPY_TICKS_ALL))
        if rates is None or ticks is None or rate_error is not None or tick_error is not None:
            raise RuntimeError(f"NATIVE_API_FAILURE rates={rate_error} ticks={tick_error}")
        ticks=ticks[ticks["time_msc"]!=int(right.timestamp())*1000]
        row=audit.describe_day(day,rates,ticks,tick_error,rate_error,point=point)
        audit.session(mt5,args,identity)
        audit.require_maxbars(mt5.terminal_info())
        if mt5.terminal_info().trade_allowed:
            raise RuntimeError("TERMINAL_TRADING_ENABLED")
        clock=datetime.now(timezone.utc)
        allowed_day(day,clock,args.smoke)
        status=publish(args.reports/"batch",day,rates,ticks,row,clock,args.commit,point,args.smoke,
                       os.getenv("GITHUB_RUN_ID",""),os.getenv("GITHUB_RUN_ATTEMPT",""))
        print(f"NATIVE DAILY ARCHIVE {day} status={status} bars={row['bars']} ticks={row['ticks']}",flush=True)
        if status=="QUALITY_INADEQUATE" or (args.smoke and status!="NATIVE_PARITY_PASS"):
            raise RuntimeError("NATIVE_DAILY_QUALITY_INADEQUATE")
    finally:
        mt5.shutdown()


if __name__=="__main__":
    main()
