import importlib.util
import tempfile
import unittest
from datetime import datetime, date, timezone
from pathlib import Path
import prospective_batch as b


class BatchTests(unittest.TestCase):
    def dt(self,y,m,d,h=4):
        return datetime(y,m,d,h,tzinfo=timezone.utc)

    def test_fixed_window_and_completed_days(self):
        self.assertEqual((b.END-b.START).days,56)
        self.assertEqual(b.END,date(2027,2,10))
        self.assertIsNone(b.choose_day(self.dt(2026,12,16)))
        self.assertEqual(b.choose_day(self.dt(2026,12,17)),b.START)
        self.assertIsNone(b.choose_day(self.dt(2027,2,11)))
        for day in ("2026-12-15","2026-12-17","2027-02-10"):
            with self.assertRaises(ValueError):
                b.choose_day(self.dt(2026,12,17),day)

    def test_recovery_and_smoke(self):
        self.assertEqual(b.choose_day(self.dt(2026,12,23),"2026-12-16"),b.START)
        with self.assertRaises(ValueError):
            b.choose_day(self.dt(2026,12,24),"2026-12-16")
        with self.assertRaises(ValueError):
            b.choose_day(self.dt(2026,12,17,3))
        b.allowed_day(b.SMOKE,self.dt(2026,12,14),True)
        with self.assertRaises(ValueError):
            b.allowed_day(b.START,self.dt(2026,12,14),True)

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"native adapter dependency")
    def test_archive_has_only_market_arrays_and_manifest(self):
        import json
        import numpy as np
        d=b.START
        t=int(b.audit.day_bounds(d)[0].timestamp())
        rates=np.array([(t,100.,101.,100.,101.)],dtype=[("time","i8"),("open","f8"),("high","f8"),("low","f8"),("close","f8")])
        ticks=np.array([(t*1000,100.,100.2),(t*1000+1000,101.,101.2)],
                       dtype=[("time_msc","i8"),("bid","f8"),("ask","f8")])
        row=b.audit.describe_day(d,rates,ticks,point=.01)
        self.assertEqual(b.quality(row),"NATIVE_PARITY_PASS")
        self.assertEqual(b.quality({**row,"ohlc_matching":0}),"QUALITY_INADEQUATE")
        empty=b.audit.describe_day(d,rates[:0],ticks[:0],point=.01)
        self.assertEqual(b.quality(empty),"EMPTY_UNVERIFIED")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"batch"
            b.publish(path,d,rates,ticks,row,self.dt(2026,12,17),"a"*40,.01,False,"1","1")
            manifest=json.loads((path/"manifest.json").read_text())
            self.assertFalse(manifest["live_observation"])
            self.assertFalse(manifest["holdout_approved"])
            self.assertEqual(manifest["native_sha256"],b.digest(path/"native.npz"))
            with np.load(path/"native.npz",allow_pickle=False) as data:
                self.assertEqual(set(data.files),{"rates","ticks"})
                np.testing.assert_array_equal(data["ticks"],ticks)
            with self.assertRaises(FileExistsError):
                b.publish(path,d,rates,ticks,row,self.dt(2026,12,17),"a"*40,.01,False,"1","1")
            smoke=Path(tmp)/"smoke"
            b.publish(smoke,d,rates,ticks,row,self.dt(2026,12,17),"a"*40,.01,True,"1","1")
            self.assertEqual([x.name for x in smoke.iterdir()],["manifest.json"])


if __name__=="__main__":
    unittest.main()
