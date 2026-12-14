"""07A local-only prospective collection. Never submit orders or export to CI."""
import argparse
import hashlib
import json
import math
import os
import subprocess
import tempfile
import time
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import fmean

import data_audit as audit
import market_structure as structure

SERVER=audit.SERVER
SYMBOL="XAUUSD_o"
POLICY=dict(days=56,recovery_days=7,poll_seconds=5,slot_seconds=900,
            live_window_seconds=60,archive_after_hour=4,fast=9,slow=21,
            atr=14,required_bars=107,day_retry_seconds=900,schema=1)
ROOT=Path(__file__).resolve().parents[2]
DEPENDENCIES=("prospective.py","data_audit.py","market_structure.py",
              "requirements-symbol-discovery.txt")


def now():
    return datetime.now(timezone.utc)


def sha(path):
    digest=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            digest.update(chunk)
    return digest.hexdigest()


def source():
    return dict(commit=subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],
                    text=True).strip(),
                files={p:sha(Path(__file__).resolve().parent/p) for p in DEPENDENCIES})


def archive_path(path):
    root=path.resolve()
    # Resolve symlinks/junctions; do not allow any Git checkout or CI environment.
    if os.getenv("CI") or os.getenv("GITHUB_ACTIONS"):
        raise ValueError("LOCAL_COLLECTION_ONLY")
    if root==ROOT or ROOT in root.parents or any((p/".git").exists() for p in (root,*root.parents)):
        raise ValueError("ARCHIVE_MUST_BE_OUTSIDE_REPOSITORY")
    return root


def json_bytes(data):
    return (json.dumps(data,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()


def exclusive_json(path,data):
    """Publish a complete file without replacing an earlier observation."""
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".pending-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(json_bytes(data))
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


@contextmanager
def process_lock(root):
    # Windows byte-range lock is released by OS on crash.
    import msvcrt
    root.mkdir(parents=True,exist_ok=True)
    with (root/".collector.lock").open("a+b") as f:
        if f.tell()==0:
            f.write(b"0")
            f.flush()
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            raise RuntimeError("COLLECTOR_ALREADY_RUNNING") from exc
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)


def window(activated):
    if activated.tzinfo is None or activated.utcoffset()!=timedelta(0):
        raise ValueError("UTC_CLOCK_REQUIRED")
    start=activated.date()+timedelta(days=1)
    return start,start+timedelta(days=POLICY["days"])


def load_lock(root):
    lock=json.loads((root/"activation.json").read_text(encoding="utf-8"))
    start,end=window(datetime.fromisoformat(lock["activated_utc"]))
    if (lock["start"]!=start.isoformat() or lock["end_exclusive"]!=end.isoformat()
        or lock["policy"]!=POLICY or lock["source"]!=source()):
        raise RuntimeError("FROZEN_PROTOCOL_CHANGED")
    return lock


def account_identity(mt5,terminal,login):
    a,t=mt5.account_info(),mt5.terminal_info()
    if (a is None or t is None or not t.connected or a.login!=login or a.server!=SERVER
        or a.trade_mode!=0 or a.trade_allowed or t.trade_allowed
        or Path(t.path).resolve()!=terminal.parent.resolve()
        or Path(t.data_path).resolve()!=terminal.parent.resolve()):
        raise RuntimeError("READ_ONLY_DEMO_SESSION_NOT_VERIFIED")
    audit.require_maxbars(t)
    info=mt5.symbol_info(SYMBOL)
    if (info is None or info.custom or info.chart_mode!=0 or info.trade_contract_size!=100
        or info.trade_calc_mode!=2 or info.currency_profit!="USD"
        or not math.isfinite(info.point) or info.point<=0):
        raise RuntimeError("GOLD_IDENTITY_NOT_VERIFIED")
    return dict(server=SERVER,symbol=SYMBOL,point=float(info.point),
                contract_size=float(info.trade_contract_size),chart_mode="bid",
                terminal_maxbars=int(t.maxbars),terminal_version=list(mt5.version()),
                api_version=mt5.__version__,
                account_fingerprint=hashlib.sha256(f"{SERVER}:{login}".encode()).hexdigest())


def verify_session(mt5,args,lock):
    if account_identity(mt5,args.terminal,args.login)!=lock["identity"]:
        raise RuntimeError("FROZEN_SESSION_CHANGED")


def slot_at(clock,start,end):
    if not start<=clock.date()<end:
        return None
    t=int(clock.timestamp())//900*900
    return t if 0<=clock.timestamp()-t<POLICY["live_window_seconds"] else None


def due_days(clock,start,end):
    # A missing archive may be retried only within the fixed recovery horizon.
    for offset in range((end-start).days):
        day=start+timedelta(days=offset)
        _,close=audit.day_bounds(day)
        if close+timedelta(hours=POLICY["archive_after_hour"])<=clock<=close+timedelta(days=POLICY["recovery_days"]):
            yield day


def ema_pair(closes,period):
    value=sum(c/period for c in closes[:period])
    previous=value
    alpha=2.0/(period+1.0)
    for c in closes[period:]:
        previous=value
        value+=alpha*(c-value)
    return previous,value


def shadow(bars,slot):
    if (len(bars)!=POLICY["required_bars"] or bars[-1].t!=slot-900
        or any(b.t<=0 or b.t%900 or not all(math.isfinite(v) for v in (b.open,b.high,b.low,b.close))
               or not (0<b.low<=b.open<=b.high and b.low<=b.close<=b.high) for b in bars)
        or any(b.t<=a.t for a,b in zip(bars,bars[1:]))):
        raise ValueError("CLOSED_BARS_NOT_READY")
    closes=[b.close for b in bars]
    fp,f=ema_pair(closes,POLICY["fast"])
    sp,s=ema_pair(closes,POLICY["slow"])
    atr=0.
    for i in range(len(bars)-POLICY["atr"],len(bars)):
        b=bars[i]
        p=bars[i-1].close
        atr+=max(b.high-b.low,abs(b.high-p),abs(b.low-p))/POLICY["atr"]
    action="BUY" if fp<=sp and f>s else "SELL" if fp>=sp and f<s else "NONE"
    state=structure.features(bars)[-1]
    return dict(signal=action,signal_model="ema-cross-v1-python-mirror",
                fast_ema=f,slow_ema=s,atr=atr,bar_time=bars[-1].t,state=state)


def snapshot_path(root,slot):
    day=datetime.fromtimestamp(slot,timezone.utc).date().isoformat()
    return root/"snapshots"/day/f"{slot}.json"


def capture_slot(mt5,args,root,lock,slot):
    path=snapshot_path(root,slot)
    if path.exists():
        return
    verify_session(mt5,args,lock)
    # CopyRates shift 1 must exclude forming candle. Reject if bar changed.
    rates=mt5.copy_rates_from_pos(SYMBOL,mt5.TIMEFRAME_M15,1,POLICY["required_bars"])
    if rates is None or len(rates)!=POLICY["required_bars"]:
        return
    bars=[structure.Bar(int(b["time"]),*(float(b[k]) for k in ("open","high","low","close"))) for b in rates]
    try:
        observation=shadow(bars,slot)
    except ValueError:
        return
    tick=mt5.symbol_info_tick(SYMBOL)
    verify_session(mt5,args,lock)
    clock=now()
    start,end=(date.fromisoformat(lock[k]) for k in ("start","end_exclusive"))
    if (slot_at(clock,start,end)!=slot or tick is None
        or not slot*1000<=tick.time_msc<=int(clock.timestamp()*1000)
        or not math.isfinite(tick.bid) or not math.isfinite(tick.ask)
        or not 0<tick.bid<=tick.ask):
        return
    inputs=[asdict(b) for b in bars]
    data=dict(schema=1,slot=slot,captured_utc=clock.isoformat(),
              closed_bar_inputs=inputs,closed_bar_sha256=hashlib.sha256(json_bytes(inputs)).hexdigest(),
              capture_delay_ms=int(clock.timestamp()*1000)-slot*1000,
              quote_msc=int(tick.time_msc),bid=float(tick.bid),ask=float(tick.ask),
              input_sha256=hashlib.sha256(rates.tobytes()).hexdigest(),
              source_commit=lock["source"]["commit"],**observation)
    exclusive_json(path,data)


def day_status(row):
    if not row["bars"] and not row["ticks"]:
        return "EMPTY_UNVERIFIED" if structure.native_day_ok(row) else "QUALITY_INADEQUATE"
    return "NATIVE_PARITY_PASS" if structure.native_day_ok(row) else "QUALITY_INADEQUATE"


def publish_day(root,day,rates,ticks,row,clock,lock):
    import numpy as np
    target=root/"days"/day.isoformat()
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        return
    # Stage in the same parent; atomic rename on Windows, no replacement.
    with tempfile.TemporaryDirectory(prefix=".pending-",dir=target.parent) as tmp:
        stage=Path(tmp)/"archive"
        stage.mkdir()
        raw=stage/"native.npz"
        with raw.open("wb") as f:
            np.savez_compressed(f,rates=rates,ticks=ticks)
            f.flush()
            os.fsync(f.fileno())
        _,close=audit.day_bounds(day)
        data=dict(schema=1,day=day.isoformat(),captured_utc=clock.isoformat(),
                  capture_lag_seconds=(clock-close).total_seconds(),
                  source_commit=lock["source"]["commit"],status=day_status(row),
                  native_sha256=sha(raw),audit=row)
        exclusive_json(stage/"manifest.json",data)
        if target.exists():
            raise FileExistsError("DAY_ALREADY_PUBLISHED")
        stage.rename(target)


def capture_day(mt5,args,root,lock,day):
    if (root/"days"/day.isoformat()).exists():
        return
    verify_session(mt5,args,lock)
    left,right=audit.day_bounds(day)
    rates,re=audit.fetch(mt5,lambda:mt5.copy_rates_range(SYMBOL,mt5.TIMEFRAME_M1,left,right-timedelta(seconds=1)))
    ticks,te=audit.fetch(mt5,lambda:mt5.copy_ticks_range(SYMBOL,left,right,mt5.COPY_TICKS_ALL))
    # Do not publish incomplete API failures; preserve retryability.
    if rates is None or ticks is None or re is not None or te is not None:
        return
    ticks=ticks[ticks["time_msc"]!=int(right.timestamp())*1000]
    row=audit.describe_day(day,rates,ticks,te,re,point=lock["identity"]["point"])
    verify_session(mt5,args,lock)
    clock=now()
    start,end=(date.fromisoformat(lock[k]) for k in ("start","end_exclusive"))
    if day not in due_days(clock,start,end):
        return
    publish_day(root,day,rates,ticks,row,clock,lock)


def inventory(root,lock,clock):
    start,end=(date.fromisoformat(lock[k]) for k in ("start","end_exclusive"))
    result=dict(start=lock["start"],end_exclusive=lock["end_exclusive"],
                days={},snapshots=0,integrity_errors=0,elapsed_calendar_slots=0,
                missing_calendar_slots=0)
    for offset in range((end-start).days):
        day=start+timedelta(days=offset)
        left,right=audit.day_bounds(day)
        if clock<left:
            continue
        key=day.isoformat()
        target=root/"days"/key
        count=0
        elapsed=sum(left.timestamp()+i*900+60<=clock.timestamp() for i in range(96))
        # Count only well-formed snapshot records in their frozen day/slot.
        for path in (root/"snapshots"/key).glob("*.json"):
            try:
                row=json.loads(path.read_text(encoding="utf-8"))
                t=int(path.stem)
                captured=datetime.fromisoformat(row["captured_utc"])
                if (row["slot"]!=t or row["source_commit"]!=lock["source"]["commit"]
                    or slot_at(captured,start,end)!=t or not left.timestamp()<=t<right.timestamp()
                    or t%900 or not t*1000<=row["quote_msc"]<=int(captured.timestamp()*1000)
                    or row["closed_bar_sha256"]!=hashlib.sha256(json_bytes(row["closed_bar_inputs"])).hexdigest()):

                    raise ValueError("snapshot identity")
                observation=shadow([structure.Bar(**b) for b in row["closed_bar_inputs"]],t)
                if any(row[k]!=v for k,v in observation.items()):
                    raise ValueError("snapshot signal reproduction")
                if t+60<=clock.timestamp():
                    count+=1
            except (OSError,ValueError,TypeError,KeyError):
                result["integrity_errors"]+=1
        result["snapshots"]+=count
        result["elapsed_calendar_slots"]+=elapsed
        result["missing_calendar_slots"]+=elapsed-count
        state="PENDING" if clock<right+timedelta(hours=POLICY["archive_after_hour"]) else "MISSING"
        if target.exists():
            try:
                manifest=json.loads((target/"manifest.json").read_text(encoding="utf-8"))
                if (manifest["day"]!=key or manifest["source_commit"]!=lock["source"]["commit"]
                    or manifest["native_sha256"]!=sha(target/"native.npz")
                    or manifest["status"]!=day_status(manifest["audit"])):
                    raise ValueError("archive identity")
                state=manifest["status"]
            except (OSError,ValueError,TypeError,KeyError):
                state="INTEGRITY_ERROR"
                result["integrity_errors"]+=1
        result["days"][key]=dict(archive=state,live_snapshots=count,elapsed_calendar_slots=elapsed)
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=("init","run","once","status"))
    parser.add_argument("--archive",required=True,type=Path)
    parser.add_argument("--terminal",type=Path)
    parser.add_argument("--login",type=int)
    args=parser.parse_args()
    root=archive_path(args.archive)
    if args.command=="status":
        report=inventory(root,load_lock(root),now())
        print(json.dumps(report,indent=2))
        return 1 if report["integrity_errors"] else 0
    if os.name!="nt" or args.terminal is None or args.login is None:
        parser.error("Windows, dedicated portable terminal and demo login are required")
    args.terminal=args.terminal.resolve()
    if not args.terminal.is_file() or args.terminal.name.lower()!="terminal64.exe":
        parser.error("Dedicated terminal executable not found")
    import MetaTrader5 as mt5
    with process_lock(root):
        if not mt5.initialize(str(args.terminal),portable=True,timeout=30000):
            raise RuntimeError("MT5_INITIALIZE_FAILED")
        try:
            identity=account_identity(mt5,args.terminal,args.login)
            if not mt5.symbol_select(SYMBOL,True):
                raise RuntimeError("SYMBOL_SELECT_FAILED")
            if args.command=="init":
                clock=now()
                start,end=window(clock)
                if start<date(2026,12,15):
                    raise RuntimeError("ACTIVATION_CLOCK_BEFORE_PROTOCOL")
                lock=dict(activated_utc=clock.isoformat(),start=start.isoformat(),end_exclusive=end.isoformat(),
                          source=source(),policy=POLICY,identity=identity)
                exclusive_json(root/"activation.json",lock)
                print(f"ACTIVATED start={start} end_exclusive={end}")
                return 0
            lock=load_lock(root)
            if identity!=lock["identity"]:
                raise RuntimeError("FROZEN_SESSION_CHANGED")
            start,end=(date.fromisoformat(lock[k]) for k in ("start","end_exclusive"))
            retry_after={}
            # A separate day worker is unnecessary: reserve the first minute
            # of each slot for live polling; daily reads may still delay a slot.
            while True:
                clock=now()
                if clock>=audit.day_bounds(end)[0]+timedelta(days=POLICY["recovery_days"]):
                    print("COLLECTION_WINDOW_FINISHED")
                    return 0
                slot=slot_at(clock,start,end)
                if slot is not None:
                    capture_slot(mt5,args,root,lock,slot)
                else:
                    # Only begin a daily read with >=5 minutes until next slot.
                    # If the broker read is slow, missing live slots remain missing.
                    if 900-(int(clock.timestamp())%900)>=300:
                        for day in due_days(clock,start,end):
                            if (not (root/"days"/day.isoformat()).exists()
                                and clock.timestamp()>=retry_after.get(day,0)):
                                retry_after[day]=clock.timestamp()+POLICY["day_retry_seconds"]
                                capture_day(mt5,args,root,lock,day)
                                if not (root/"days"/day.isoformat()).exists():
                                    print(f"DAILY_ARCHIVE_RETRY day={day}",flush=True)
                                break
                if args.command=="once":
                    return 0
                time.sleep(POLICY["poll_seconds"])
        finally:
            mt5.shutdown()


if __name__=="__main__":
    raise SystemExit(main())
