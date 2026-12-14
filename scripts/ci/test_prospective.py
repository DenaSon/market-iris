import os
import hashlib
import importlib.util
from dataclasses import asdict
from types import SimpleNamespace
import tempfile
import unittest
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch

import prospective as p
import market_structure as s


class ProspectiveTests(unittest.TestCase):
    def dt(self,day,hour=0,minute=0,second=0):
        return datetime(2026,12,day,hour,minute,second,tzinfo=timezone.utc)

    def test_fixed_window_and_no_activation_day(self):
        start,end=p.window(self.dt(14,23,59))
        self.assertEqual(start,date(2026,12,15))
        self.assertEqual((end-start).days,56)
        self.assertIsNone(p.slot_at(self.dt(14,23,59),start,end))
        self.assertEqual(p.slot_at(self.dt(15,0,0,59),start,end),int(self.dt(15).timestamp()))
        self.assertIsNone(p.slot_at(self.dt(15,0,1),start,end))
        self.assertIsNone(p.slot_at(datetime.combine(end,datetime.min.time(),timezone.utc),start,end))

    def test_daily_boundaries_and_recovery(self):
        start,end=p.window(self.dt(14))
        self.assertEqual(list(p.due_days(self.dt(16,3,59),start,end)),[])
        self.assertEqual(list(p.due_days(self.dt(16,4),start,end)),[start])
        self.assertNotIn(start,list(p.due_days(self.dt(23,0,0,1),start,end)))

    def test_shadow_only_closed_bars(self):
        slot=int(self.dt(15).timestamp())
        bars=[s.Bar(slot-(107-i)*900,100+i,101+i,99+i,100+i) for i in range(107)]
        out=p.shadow(bars,slot)
        self.assertEqual(out["signal"],"NONE")
        self.assertEqual(out["state"]["state"],"trend")
        self.assertAlmostEqual(out["atr"],2.)
        with self.assertRaises(ValueError):
            p.shadow(bars[:-1],slot)
        with self.assertRaises(ValueError):
            p.shadow(bars,slot+900)
        self.assertEqual(p.ema_pair([1.,2.,3.,4.],2),(2.5,3.5))

    def test_immutable_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"file.json"
            p.exclusive_json(path,{"v":1})
            with self.assertRaises(FileExistsError):
                p.exclusive_json(path,{"v":2})
            self.assertEqual(path.read_bytes(),p.json_bytes({"v":1}))

    def test_repo_and_ci_rejected(self):
        with patch.dict(os.environ,{"CI":"" ,"GITHUB_ACTIONS":""}):
            with self.assertRaises(ValueError):
                p.archive_path(p.ROOT/"local-data"/"07A")
        with patch.dict(os.environ,{"CI":"true"}):
            with self.assertRaises(ValueError):
                p.archive_path(Path(tempfile.gettempdir())/"07A")

    def test_status_counts_missing_not_filled(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            lock=dict(start="2026-12-15",end_exclusive="2027-02-09",source={"commit":"fixture"})
            slot=int(self.dt(15).timestamp())
            bars=[s.Bar(slot-(107-i)*900,100+i,101+i,99+i,100+i) for i in range(107)]
            inputs=[asdict(b) for b in bars]
            p.exclusive_json(p.snapshot_path(root,slot),dict(slot=slot,source_commit="fixture",
                     captured_utc=self.dt(15,0,0,5).isoformat(),quote_msc=slot*1000,
                     closed_bar_inputs=inputs,closed_bar_sha256=hashlib.sha256(p.json_bytes(inputs)).hexdigest(),
                     **p.shadow(bars,slot)))
            report=p.inventory(root,lock,self.dt(15,0,31))
            self.assertEqual(report["elapsed_calendar_slots"],3)
            self.assertEqual(report["snapshots"],1)
            self.assertEqual(report["missing_calendar_slots"],2)
            self.assertEqual(report["integrity_errors"],0)


    def test_investor_session_and_exact_terminal_path(self):
        terminal=Path(tempfile.gettempdir())/"private-terminal"/"terminal64.exe"
        login=123
        account=SimpleNamespace(login=login,server=p.SERVER,trade_mode=0,trade_allowed=False)
        info=SimpleNamespace(connected=True,trade_allowed=False,path=str(terminal.parent),
                             data_path=str(terminal.parent),maxbars=1000000)
        symbol=SimpleNamespace(custom=False,chart_mode=0,trade_contract_size=100,
                               trade_calc_mode=2,currency_profit="USD",point=.01)
        mt5=SimpleNamespace(account_info=lambda:account,terminal_info=lambda:info,
                            symbol_info=lambda _:symbol,version=lambda:(500,1,"fixture"),
                            __version__="fixture")
        self.assertEqual(p.account_identity(mt5,terminal,login)["symbol"],p.SYMBOL)
        account.trade_allowed=True
        with self.assertRaises(RuntimeError):
            p.account_identity(mt5,terminal,login)
        account.trade_allowed=False
        info.trade_allowed=True
        with self.assertRaises(RuntimeError):
            p.account_identity(mt5,terminal,login)
        info.trade_allowed=False
        with self.assertRaises(RuntimeError):
            p.account_identity(mt5,terminal,login+1)

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"native adapter dependency")
    def test_native_archive_integrity_and_no_overwrite(self):
        import numpy as np
        day=date(2026,12,15)
        stamp=int(self.dt(15).timestamp())
        bars=np.array([(stamp,100.,101.,100.,101.)],
                      dtype=[("time","i8"),("open","f8"),("high","f8"),("low","f8"),("close","f8")])
        ticks=np.array([(stamp*1000,100.,100.2),(stamp*1000+1000,101.,101.2)],
                       dtype=[("time_msc","i8"),("bid","f8"),("ask","f8")])
        row=p.audit.describe_day(day,bars,ticks,point=.01)
        self.assertEqual(p.day_status(row),"NATIVE_PARITY_PASS")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            lock=dict(start="2026-12-15",end_exclusive="2027-02-09",source={"commit":"fixture"})
            p.publish_day(root,day,bars,ticks,row,self.dt(16,4),lock)
            raw=root/"days"/day.isoformat()/"native.npz"
            original=p.sha(raw)
            p.publish_day(root,day,bars,ticks[:1],row,self.dt(16,5),lock)
            self.assertEqual(original,p.sha(raw))
            with np.load(raw,allow_pickle=False) as data:
                np.testing.assert_array_equal(data["ticks"],ticks)
            report=p.inventory(root,lock,self.dt(16,5))
            self.assertEqual(report["days"][day.isoformat()]["archive"],"NATIVE_PARITY_PASS")
            raw.write_bytes(b"corruption")
            self.assertEqual(p.inventory(root,lock,self.dt(16,5))["integrity_errors"],1)


if __name__=="__main__":
    unittest.main()
