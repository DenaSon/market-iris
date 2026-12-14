import os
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
            p.exclusive_json(p.snapshot_path(root,slot),dict(slot=slot,source_commit="fixture",
                     captured_utc=self.dt(15,0,0,5).isoformat(),quote_msc=slot*1000))
            report=p.inventory(root,lock,self.dt(15,0,31))
            self.assertEqual(report["elapsed_calendar_slots"],3)
            self.assertEqual(report["snapshots"],1)
            self.assertEqual(report["missing_calendar_slots"],2)
            self.assertEqual(report["integrity_errors"],0)


if __name__=="__main__":
    unittest.main()
