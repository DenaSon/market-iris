import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from datetime import date
from types import SimpleNamespace
import data_audit as a


def row(day,bars=100,ticks=200,covered=100,valid=200,**changes):
    result=dict(day=day,weekday=True,bars=bars,ticks=ticks,covered_minutes=covered,valid_ticks=valid,
                invalid_bars=0,out_of_range_ticks=0,out_of_range_bars=0,unordered_ticks=0,unordered_bars=0,
                duplicate_bar_times=0,tick_only_minutes=0,internal_gap_minutes=bars-covered,
                largest_internal_gap_seconds=(bars-covered)*60,rate_error=None,tick_error=None)
    result.update(changes)
    return result


class AuditTests(unittest.TestCase):
    def test_half_open(self):
        self.assertEqual(list(a.days("2024-10-01","2024-10-03")),[date(2024,10,1),date(2024,10,2)])
        x,y=a.day_bounds(date(2024,10,1))
        self.assertEqual((y-x).total_seconds(),86400)
        self.assertEqual(x.utcoffset().total_seconds(),0)

    def test_effective_terminal_limit(self):
        self.assertEqual(a.require_maxbars(SimpleNamespace(maxbars=1000000)),1000000)
        with self.assertRaisesRegex(RuntimeError,"MAXBARS_NOT_APPLIED"):
            a.require_maxbars(SimpleNamespace(maxbars=100000))

    def test_quality_and_missing_ticks(self):
        self.assertTrue(a.summarize([row("2024-10-01")])["quality_screen"])
        self.assertFalse(a.summarize([row("2024-10-01",covered=98)])["quality_screen"])
        self.assertFalse(a.summarize([row("2024-10-01",ticks=0,valid=0,covered=0)])["quality_screen"])
        self.assertFalse(a.summarize([row("2024-10-01",valid=199)])["quality_screen"])

    def test_errors_and_order(self):
        for changed in (dict(tick_error=-1),dict(unordered_ticks=1),dict(duplicate_bar_times=1),dict(out_of_range_ticks=1)):
            self.assertFalse(a.summarize([row("2024-10-01",**changed)])["quality_screen"])

    def test_empty_weekdays_not_assumed_closed(self):
        s=a.summarize([row("2024-10-01"),row("2024-10-02",bars=0,ticks=0,valid=0,covered=0)])
        self.assertFalse(s["quality_screen"])
        self.assertEqual(s["empty_weekdays"],["2024-10-02"])

    def test_all_requested_days_and_no_claim_of_full_history(self):
        rows=[]
        for name,start,end,_ in a.PERIODS:
            for day in a.days(start,end):
                rows.append(row(day.isoformat(),period=name,weekday=day.weekday()<5))
        result=a.report(rows)
        self.assertTrue(result["six_month_screen"])
        self.assertFalse(result["full_real_tick_history_proven"])
        self.assertFalse(result["holdout_approved"])
        with self.assertRaises(ValueError):
            a.report(rows[:-1])
        with self.assertRaises(ValueError):
            a.report(rows+[rows[0]])

    def test_final_report_serialization_preserves_plan_and_results(self):
        rows=[row(day.isoformat(),period=name,weekday=day.weekday()<5)
              for name,start,end,_ in a.PERIODS for day in a.days(start,end)]
        lock=dict(schema=1,source_commit="fixture",periods=a.PERIODS,terminal_maxbars=100000)
        payload=a.final_payload(lock,rows)
        self.assertEqual(payload["requested_periods"],a.PERIODS)
        self.assertEqual(set(payload["periods"]),{p[0] for p in a.PERIODS})
        self.assertEqual(payload["terminal_maxbars"],100000)
        self.assertTrue(payload["six_month_screen"])
        self.assertFalse(payload["full_real_tick_history_proven"])
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"data-audit.json"
            a.write_json(path,payload)
            restored=json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(restored["requested_periods"],[list(p) for p in a.PERIODS])
            self.assertEqual(restored["periods"],payload["periods"])
        with self.assertRaises(ValueError):
            a.final_payload({**lock,"verdict":"unexpected"},rows)

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"native adapter dependency installed on Windows")
    def test_tick_ohlc_reconstruction(self):
        import numpy as np
        d=date(2024,10,1)
        t=int(a.day_bounds(d)[0].timestamp())
        bars=np.array([(t,100.,102.,99.,101.),(t+60,101.,101.,101.,101.),
                       (t+120,102.,104.,102.,103.)],
                      dtype=[("time","i8"),("open","f8"),("high","f8"),("low","f8"),("close","f8")])
        ticks=np.array([(t*1000,100.,100.2),(t*1000,102.,102.2),((t+1)*1000,99.,99.2),
                        ((t+59)*1000,101.,101.2),((t+120)*1000,102.,102.2),
                        ((t+121)*1000,103.,103.2)],
                       dtype=[("time_msc","i8"),("bid","f8"),("ask","f8")])
        r=a.describe_day(d,bars,ticks,point=.01)
        self.assertEqual((r["bars"],r["covered_minutes"],r["ohlc_compared"],r["ohlc_matching"],r["ohlc_mismatched"]),(3,2,2,1,1))
        self.assertEqual(r["ohlc_high_mismatches"],1)
        self.assertAlmostEqual(r["ohlc_max_delta_points"],100)
        summary=a.summarize([r])
        self.assertAlmostEqual(summary["ohlc_match_fraction"],.5)
        self.assertAlmostEqual(summary["ohlc_native_comparison_fraction"],2/3)
        self.assertFalse(summary["quality_screen"])
        self.assertEqual(a.compare_bid_ohlc(bars,ticks[::-1],.01)["ohlc_skipped_order"],1)
        self.assertEqual(a.compare_bid_ohlc(bars,None,.01)["ohlc_compared"],0)
        with self.assertRaises(ValueError):
            a.compare_bid_ohlc(bars,ticks,0)

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"native adapter dependency installed on Windows")
    def test_native_arrays(self):
        import numpy as np
        d=date(2024,10,1)
        t=int(a.day_bounds(d)[0].timestamp())
        bars=np.array([(t,100.,102.,99.,101.),(t+60,101.,103.,100.,102.),(t+120,102.,104.,101.,103.)],
                      dtype=[("time","i8"),("open","f8"),("high","f8"),("low","f8"),("close","f8")])
        ticks=np.array([(t*1000,100.,100.2),(t*1000,100.,100.3),((t+120)*1000,102.,102.2),((t+121)*1000,102.,101.)],
                       dtype=[("time_msc","i8"),("bid","f8"),("ask","f8")])
        result=a.describe_day(d,bars,ticks)
        self.assertEqual((result["bars"],result["ticks"],result["valid_ticks"],result["covered_minutes"]),(3,4,3,2))
        self.assertEqual(result["equal_tick_timestamps"],1)
        self.assertEqual(result["largest_internal_gap_seconds"],60)
        self.assertFalse(a.summarize([result])["quality_screen"])


if __name__=="__main__":
    unittest.main()
