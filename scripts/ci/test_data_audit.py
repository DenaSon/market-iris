import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from datetime import date
from types import SimpleNamespace
import ema_attribution as attr
import ema_body as body
import data_audit as a
import market_structure as s
import entry_path as ep
import ema_sides
import ema_sessions
import ema_replay as replay
import tight_channel as tc
import channel_direction as cd
import trading_range as tr
import range_edge as re


def row(day,bars=100,ticks=200,covered=100,valid=200,**changes):
    result=dict(day=day,weekday=True,bars=bars,ticks=ticks,covered_minutes=covered,valid_ticks=valid,
                invalid_bars=0,out_of_range_ticks=0,out_of_range_bars=0,unordered_ticks=0,unordered_bars=0,
                duplicate_bar_times=0,tick_only_minutes=0,internal_gap_minutes=bars-covered,
                largest_internal_gap_seconds=(bars-covered)*60,rate_error=None,tick_error=None)
    result.update(changes)
    return result


class BodyAdmissionTests(unittest.TestCase):
    def test_exact_half_opposing_and_zero(self):
        for side in (-1,1):
            aligned = s.Bar(0,100.,100.1,99.9,100.1 if side==1 else 99.9)
            self.assertTrue(body.rejected(aligned,side))
            self.assertFalse(body.rejected(aligned,-side))
        self.assertFalse(body.rejected(s.Bar(0,100.,100.,100.,100.),1))
        self.assertFalse(body.rejected(s.Bar(0,100.,100.11,99.9,100.10),1))

    def test_partition_and_identity(self):
        def row(n):
            return dict(start=n,value=n/10)
        before = [row(i) for i in [1,3,5]]
        after = [row(i) for i in [2,5]]
        groups = body.reconcile(before,after,{1})["primary"]
        self.assertAlmostEqual(groups["new"]["sum_r"],.15)
        self.assertAlmostEqual(groups["displaced"]["sum_r"],.25)
        self.assertAlmostEqual(groups["excluded"]["sum_r"],.05)
        self.assertAlmostEqual(groups["common"]["sum_r"],.45)
        with self.assertRaises(ValueError):
            body.reconcile(before,after,{2})
        with self.assertRaises(ValueError):
            body.reconcile(before,[dict(row(5),value=3.)],set())

    def test_gates(self):
        from copy import deepcopy
        monthly = {m:dict(n=14,sum_r=2.) for m in s.MONTHS}
        a = dict(total=dict(n=56,profit_factor=1.5,sum_r=8.,mean_r=.14),
                 monthly=monthly,max_drawdown_pct=2.,sharpe=1.4)
        alt = dict(primary=a,stress=deepcopy(a))
        ref = deepcopy(alt)
        ref["primary"]["total"].update(sum_r=4.,mean_r=.03)
        self.assertEqual(body.decide(ref,alt,{"x":1.})["status"],"BODY_LEAD_ONLY")
        self.assertEqual(body.decide(ref,alt,{"x":0.})["status"],"DO_NOT_ADVANCE")
        monthly["2026-09"]["n"] = 7
        self.assertEqual(body.decide(ref,alt,{"x":1.})["status"],"INCONCLUSIVE")
        self.assertEqual(body.Study(replay.Replay()).report({},dict(status="INCONCLUSIVE"))["reason"],"reference_gate")


class AttributionTests(unittest.TestCase):
    def test_closed_hour_and_orientation(self):
        bars = [s.Bar(i*900,99.+i,101.+i,99.+i,100.+i) for i in range(108)]
        buy = attr.features(bars[:107],1)
        sell = attr.features(bars[:107],-1)
        for key in ("h1","distance","body","fast_slope","slow_slope"):
            self.assertGreater(buy[key],0)
            self.assertAlmostEqual(buy[key],-sell[key])
        self.assertAlmostEqual(buy["efficiency"],1)
        self.assertAlmostEqual(buy["volatility"],1)
        bars[106] = s.Bar(106*900,10.,11.,9.,10.)
        self.assertEqual(attr.features(bars[:107],1)["h1"],buy["h1"])
        bars[107] = s.Bar(107*900,10.,11.,9.,10.)
        self.assertNotEqual(attr.features(bars,1)["h1"],buy["h1"])

    def test_net_thresholds_and_loss_shares(self):
        rows = [dict(value=x,peak=p,trough=-1.) for x,p in
                [(-1.,.05),(-.5,.55),(-.2,1.05),(.05,.9),(1.,1.)]]
        path = attr.losing_paths(rows,.05)
        self.assertEqual([path[k]["n"] for k in
                         ("losses","never_positive","reached_half","reached_one")],[3,1,2,1])
        self.assertAlmostEqual(path["reached_half"]["loss_share"],.8/1.85)
        self.assertEqual(attr.losing_paths(rows,.1)["losses"]["n"],4)

    def test_monthly_floor_and_unknowns(self):
        rows = [dict(value=v,peak=1.,trough=-1.,features={"h1":v},month=m)
                for m in s.MONTHS for v in (-1,1) for _ in range(8)]
        rows.append(dict(rows[0],features={"h1":None}))
        result = attr.compare(rows,"h1")
        self.assertEqual(result["follow_up"],"high")
        self.assertEqual(result["unknown"]["primary"]["pooled"]["n"],1)
        self.assertEqual(attr.compare(rows[4:],"h1")["follow_up"],"insufficient")
        self.assertEqual(attr.report({},None,{})["status"],"INCONCLUSIVE")

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"requires numpy")
    def test_path_is_capped_and_no_post_exit_lookahead(self):
        import numpy as np
        a = replay.Ledger(False)
        t = 1785758400000
        a.enter(t,t,100.,100.25,1,1.,dict(tick_size=.01,digits=2,min_distance=0.,point=.01))
        b = np.array([100.,101.75,99.,98.,110.])
        quotes = (np.arange(t,t+5), b, b+.25)
        a.advance(quotes,0,2)
        self.assertFalse(a.traces)
        a.advance(quotes,2,5)
        self.assertEqual(len(a.traces),1)
        self.assertEqual(a.traces[0]["exit"],"stop")
        self.assertAlmostEqual(a.traces[0]["peak"],.75)
        self.assertAlmostEqual(a.traces[0]["trough"],-1.125)
        self.assertIsNone(a.trace)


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


class StructureTests(unittest.TestCase):
    def bars(self,closes,start=0):
        return [s.Bar(start+i*900,c,c+.5,c-.5,c) for i,c in enumerate(closes)]

    def test_efficiency_and_frozen_boundaries(self):
        self.assertEqual(s.efficiency([100,101,100,101,100]),0)
        self.assertEqual(s.efficiency([100,101,102]),1)
        self.assertEqual(s.efficiency([100,100]),0)
        self.assertEqual([s.classify(x) for x in (.25,.2501,.4499,.45)],
                         ["range","transition","transition","trend"])
        self.assertEqual([s.volatility(x) for x in (.74,.75,1.25,1.26)],
                         ["contracting","stable","stable","expanding"])

    def test_features_use_only_closed_history_and_reset_gaps(self):
        bars=self.bars([100+i for i in range(50)])
        full=s.features(bars)
        self.assertIsNone(full[19])
        self.assertEqual(full[20]["state"],"trend")
        self.assertEqual(full[20]["direction"],1)
        self.assertIsNone(full[39]["volatility"])
        self.assertEqual(full[40]["volatility"],"stable")
        self.assertEqual(full[:25],s.features(bars[:25]))
        broken=bars[:25]+self.bars([200+i for i in range(25)],start=bars[24].t+1800)
        f=s.features(broken)
        self.assertIsNone(f[44])
        self.assertEqual(f[45]["state"],"trend")
        zigzag=self.bars([100+i%2 for i in range(30)])
        self.assertEqual(s.features(zigzag)[20]["state"],"range")

    def test_complete_minutes_and_actual_quotes(self):
        minutes=[s.Minute(i*60,100.,101.,99.,100.,i*60000+20,100.,100.2) for i in range(45) if i!=17]
        bars,quotes,partial=s.complete_bars(minutes)
        self.assertEqual([b.t for b in bars],[0,1800])
        self.assertEqual(partial,1)
        self.assertNotIn(17*60,quotes)

    def test_response_spreads_and_no_future_gap_or_quote(self):
        bars=self.bars([100+i for i in range(35)])
        f=s.features(bars)[20]
        e=bars[20].t+900
        z=e+7200
        quotes={e:s.Minute(e,120,120,120,120,e*1000+100,120,120.2),
                z:s.Minute(z,128,128,128,128,z*1000+500,128,128.3)}
        out=s.quote_response(bars,quotes,20,f)
        self.assertAlmostEqual(out["raw"],8/f["scale"])
        self.assertAlmostEqual(out["continuation"],7.8/f["scale"])
        self.assertAlmostEqual(out["reversal"],-8.3/f["scale"])
        self.assertAlmostEqual(out["continuation_stress"],7.6/f["scale"])
        self.assertAlmostEqual(out["reversal_stress"],-8.6/f["scale"])
        self.assertEqual(out["entry_delay_ms"],100)
        self.assertEqual(out["exit_delay_ms"],500)
        self.assertIsNone(s.quote_response(bars,{e:quotes[e]},20,f))
        self.assertIsNone(s.quote_response(bars[:24]+bars[25:],quotes,20,f))

    def test_cross_state_nonoverlap_and_month_reset(self):
        data=[dict(entry=0,end=8,state="trend"),dict(entry=4,end=12,state="range"),
              dict(entry=8,end=16,state="transition")]
        self.assertEqual([x["state"] for x in s.nonoverlap(data)],["trend","transition"])
        rows=[dict(month="a",t=0,state="trend",direction=1,efficiency=.8,volatility=None),
              dict(month="a",t=900,state="range",direction=1,efficiency=.1,volatility="stable"),
              dict(month="b",t=1800,state="range",direction=-1,efficiency=.1,volatility="stable")]
        stats=s.state_stats(rows)
        self.assertEqual(stats["states"]["trend"]["transitions"]["range"],1)
        self.assertEqual(stats["states"]["range"]["transitions"]["range"],0)
        self.assertEqual(stats["states"]["range"]["runs"],2)

    def test_strict_gate_and_no_holdout_promotion(self):
        c=s.Collector()
        self.assertEqual(len(list(s.expected_dates())),122)
        c.seen=set(s.expected_dates())
        summary={m:dict(quality_screen=True,bars=0,covered_minutes=0,ohlc_compared=0,ohlc_matching=0,
                        ticks=0,valid_ticks=0,tick_only_minutes=0) for m in s.MONTHS}
        result=c.finalize(summary)
        self.assertEqual(result["status"],"DATA_INADEQUATE")
        self.assertIsNone(result["pooled"])
        self.assertFalse(result["holdout_approved"])
        c.seen.pop()
        with self.assertRaises(ValueError):
            c.finalize(summary)

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"native adapter dependency installed on Windows")
    def test_native_minute_first_quote(self):
        import numpy as np
        d=date(2026,8,3)
        t=int(a.day_bounds(d)[0].timestamp())
        bars=np.array([(t,100.,101.,100.,101.),(t+60,102.,102.,102.,102.)],
                      dtype=[("time","i8"),("open","f8"),("high","f8"),("low","f8"),("close","f8")])
        ticks=np.array([(t*1000+100,100.,100.2),(t*1000+500,101.,101.2),
                        ((t+60)*1000+25,102.,102.2)],
                       dtype=[("time_msc","i8"),("bid","f8"),("ask","f8")])
        row=a.describe_day(d,bars,ticks,point=.01)
        self.assertTrue(s.native_day_ok(row))
        minutes=s.native_minutes(bars,ticks)
        self.assertEqual((minutes[0].bid,minutes[0].close,minutes[1].quote_msc),(100.,101.,(t+60)*1000+25))
        self.assertFalse(s.native_day_ok({**row,"ohlc_matching":1}))


class EntryPathTests(unittest.TestCase):
    def instrument(self):
        return dict(point=.01,tick_size=.01,digits=2,min_distance=0.)

    def test_outward_stop_geometry_and_invalid_spread(self):
        self.assertEqual(ep.stops(1,100.,100.1,1.,self.instrument()),(100.1,98.1,104.1))
        self.assertEqual(ep.stops(-1,100.,100.1,1.,self.instrument()),(100.,102.,96.))
        self.assertIsNone(ep.stops(1,100.,103.,1.,self.instrument()))
        entry,sl,tp=ep.stops(1,100.,100.1,1.003,self.instrument())
        self.assertGreaterEqual(entry-sl,2.006-1e-9)
        self.assertGreaterEqual(tp-entry,2*(entry-sl)-1e-9)

    def test_pullback_signal_and_causal_prefix(self):
        bars=[s.Bar(i*900,100.,101.,99.,100.) for i in range(107)]
        bars[104]=s.Bar(104*900,100.,103.,100.,102.)
        bars[105]=s.Bar(105*900,102.,102.,101.,101.5)
        bars[106]=s.Bar(106*900,101.5,103.,101.,102.)
        f=ep.signal(bars,106)
        self.assertEqual(f["pullback"],1)
        self.assertEqual(f,ep.signal(bars+[s.Bar(107*900,1.,1.,1.,1.)],106))
        self.assertIsNone(ep.signal(bars[:90]+bars[91:],105))

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"native adapter dependency installed on Windows")
    def test_tick_order_long_short_timeout_and_gap(self):
        import numpy as np
        a=ep.path_result(1,100.,98.,104.,np.array([99.9,97.5,104.5,100.]))
        self.assertEqual(a["outcome"],"SL")
        self.assertAlmostEqual(a["barrier_r"],-1.25)
        b=ep.path_result(1,100.,98.,104.,np.array([99.9,104.5,97.5,100.]))
        self.assertEqual(b["outcome"],"TP")
        self.assertAlmostEqual(b["barrier_r"],2.25)
        c=ep.path_result(-1,100.,102.,96.,np.array([100.1,95.5,102.5,100.]))
        self.assertEqual(c["outcome"],"TP")
        self.assertAlmostEqual(c["barrier_r"],2.25)
        d=ep.path_result(-1,100.,102.,96.,np.array([100.1,99.,99.5]))
        self.assertEqual(d["outcome"],"TIMEOUT")
        self.assertEqual(d["barrier_r"],d["horizon_r"])
        self.assertEqual(d["difference_r"],0.)

    def test_gate_suppresses_all_metrics(self):
        c=ep.Collector(.01,.01,2,0)
        result=c.finalize(s.Collector(),{"data_gates":{m:{"pass_gate":False} for m in s.MONTHS}})
        self.assertEqual(result["status"],"DATA_INADEQUATE")
        self.assertIsNone(result["pooled"])
        self.assertFalse(result["actual_trades"])


@unittest.skipUnless(importlib.util.find_spec("numpy"), "native replay requires numpy")
class ReplayTests(unittest.TestCase):
    def setUp(self):
        from datetime import datetime, timezone
        self.t = int(datetime(2026, 8, 3, 12, tzinfo=timezone.utc).timestamp()*1000)
        self.inst = dict(point=.01, tick_size=.01, digits=2, min_distance=0.)

    def ticks(self, times, bids):
        import numpy as np
        b = np.array(bids, dtype=float)
        return np.array(times,dtype=np.int64), b, b+.25

    def test_delay_clock_and_exclusive_window(self):
        import ema_delay
        arm = ema_delay.DelayedReplay(250)
        t = self.t
        times = self.ticks([t+400,t+649,t+650,t+650], [100.]*4)[0]
        self.assertEqual(arm.entry_index(times,t),2)
        self.assertEqual((arm.initial,arm.extra),([400],[0]))
        times = self.ticks([t+59750,t+60000],[100.]*2)[0]
        self.assertEqual(arm.entry_index(times,t),1)
        self.assertEqual(arm.expired,1)
        arm.entry_index(times[1:],t)
        self.assertEqual(arm.expired,1)

    def test_delay_preserves_deadline_and_skips_expired(self):
        import ema_delay
        from unittest.mock import patch
        t = self.t
        bars = [s.Bar(t//1000-900,100.,101.,99.,100.)]
        arrays = self.ticks([t+50,t+210,t+560,t+7200000,t+7201000],
                            [100.,100.5,101.,101.,103.])
        study = ema_delay.Study(body.Study(replay.Replay()))
        with patch.object(s,"complete_bars",return_value=(bars,{},0)), \
             patch.object(ep,"signal",return_value=dict(ema=1,atr=1.)):
            study.month("2026-08",[],arrays,self.inst)
        a,b,c,d,e = study.arms
        self.assertEqual(a.extra,[60])
        self.assertEqual(b.extra,[260])
        self.assertEqual(c.book.deadline,t+7200000)
        self.assertEqual(c.book.counts["timeout"],1)
        self.assertAlmostEqual(c.book.trades[0][1],-.125)
        self.assertEqual((d.expired,e.missing),(1,1))
        self.assertFalse(e.book.trades)
        self.assertEqual(study.report({"status":"INCONCLUSIVE"})["reason"],"reference_changed")

    def test_delay_never_retries_a_wide_quote(self):
        import ema_delay
        from unittest.mock import patch
        t = self.t
        bars = [s.Bar(t//1000-900,100.,101.,99.,100.)]
        arrays = self.ticks([t,t+250,t+251,t+7200000],[100.]*4)
        arrays[2][1] = 100.4
        arm = ema_delay.DelayedReplay(250)
        with patch.object(s,"complete_bars",return_value=(bars,{},0)), \
             patch.object(ep,"signal",return_value=dict(ema=1,atr=1.)):
            arm.month("2026-08",[],arrays,self.inst)
        self.assertEqual(arm.book.counts["spread_blocked"],1)
        self.assertFalse(arm.book.trades)

    def test_spread_replays_cap_and_exit(self):
        import ema_delay, ema_spread
        import numpy as np
        from unittest.mock import patch
        t = self.t
        bars = [s.Bar(t//1000-900,100.,101.,99.,100.)]
        arrays = self.ticks([t,t+100,t+7200000],[100.,100.,101.])
        arrays[2][0] = 100.24
        _, bid, ask = ema_spread.widen(arrays,25)
        np.testing.assert_allclose(bid+ask,arrays[1]+arrays[2])
        np.testing.assert_allclose(ask-bid,(arrays[2]-arrays[1])*1.25)
        study = ema_spread.Study(ema_delay.Study(body.Study(replay.Replay())))
        with patch.object(s,"complete_bars",return_value=(bars,{},0)), \
             patch.object(ep,"signal",return_value=dict(ema=1,atr=1.)):
            study.month("2026-08",[],arrays,self.inst)
        self.assertEqual(study.arms[50].book.counts["spread_blocked"],1)
        self.assertAlmostEqual(study.arms[25].book.trades[0][1],(101-.25/8-100.27)/2)
        self.assertAlmostEqual(study.delays.baseline.filtered.book.trades[0][1],.38)
        self.assertEqual(study.report({"status":"INCONCLUSIVE"})["reason"],"reference_changed")

    def test_thin_spread_sample_retains_adverse_evidence(self):
        import ema_spread
        small = dict(total=dict(n=4,sum_r=-1.,profit_factor=.5),sharpe=None,
                     max_drawdown_pct=6.,monthly={m:None for m in s.MONTHS})
        scenarios = dict(primary=small,stress=small)
        self.assertIsNone(ema_spread.assess(scenarios))
        self.assertEqual(ema_spread.observed_failures(scenarios),
                         ["net","stress","pf","drawdown","months"])
        small["total"] = None
        self.assertEqual(ema_spread.observed_failures(scenarios),[])

    def test_spread_inactive_is_not_a_pass(self):
        import ema_spread
        arms = {"25":dict(checks=dict(net=True)), "50":dict(checks=None)}
        self.assertEqual(ema_spread.verdict(arms),"INCONCLUSIVE")
        arms["25"]["checks"]["net"] = False
        self.assertEqual(ema_spread.verdict(arms),"SPREAD_SCREEN_FAIL")
        arms["25"]["checks"]["net"] = True
        arms["50"]["checks"] = dict(net=True)
        self.assertEqual(ema_spread.verdict(arms),"SPREAD_SCREEN_PASS")

    def test_delay_turnover(self):
        import ema_delay
        old = [dict(start=1,value=1.),dict(start=2,value=-1.)]
        new = [dict(start=1,value=.5),dict(start=3,value=.25)]
        diff = ema_delay.changes(old,new)
        self.assertEqual((diff["common"],diff["new"],diff["lost"]),(1,1,1))
        self.assertAlmostEqual(diff["delta_r"],.75)
        with self.assertRaises(ValueError):
            ema_delay.changes(old+old,new)

    def test_delay_gates(self):
        import ema_delay
        p = dict(total=dict(n=76,sum_r=1.,profit_factor=1.3),sharpe=1.,
                 monthly={m:dict(n=19,sum_r=.25) for m in s.MONTHS},max_drawdown_pct=5.)
        cases = dict(primary=p,stress=dict(total=dict(sum_r=0.,profit_factor=1.),sharpe=0.))
        self.assertFalse(ema_delay.assess(cases)["stress"])
        cases["stress"]["total"]["sum_r"] = .1
        self.assertTrue(all(ema_delay.assess(cases).values()))
        p["total"]["n"] = 49
        self.assertIsNone(ema_delay.assess(cases))

    def test_body_admission_refills_and_displaces(self):
        from unittest.mock import patch
        t = self.t
        bars = [s.Bar(t//1000+i*900,100.,101.,99.,101. if i==-1 else 100.)
                for i in (-1,0,7)]
        arrays = self.ticks([t,t+900000,t+7200000,t+8100000,t+14400000],[100.]*5)
        study = body.Study(replay.Replay())
        with patch.object(s,"complete_bars",return_value=(bars,{},0)), \
             patch.object(ep,"signal",return_value=dict(ema=1,atr=1.)):
            study.month("2026-08",[],arrays,self.inst)
        before = study.original.books["all_hours"].traces
        after = study.filtered.book.traces
        self.assertEqual([x["start"] for x in before],[t,t+7200000])
        self.assertEqual([x["start"] for x in after],[t+900000])
        self.assertEqual(study.filtered.blocked,{t})
        self.assertEqual(study.filtered.book.counts["reserved"],1)

    def test_long_target_cap_and_intratrade_drawdown(self):
        book = replay.Ledger(True)
        book.enter(self.t,self.t,100.,100.25,1,1.,self.inst)
        arrays = self.ticks([self.t+i for i in range(5)], [100.,102.25,98.5,105.,90.])
        book.advance(arrays,0,5)
        self.assertEqual(book.trades,[("2026-08",2.)])
        main = book.summary()["scenarios"]["primary"]
        self.assertAlmostEqual(main["return_pct"], .4875)
        self.assertAlmostEqual(main["max_drawdown_pct"], 100*.25*1.875/(100+.25*.95))
        self.assertEqual(len(main["daily_equity"]),122)
        self.assertEqual(main["daily_equity"]["2026-08-02"],100.)
        self.assertAlmostEqual(main["daily_equity"]["2026-11-30"],100.4875)
        self.assertEqual(book.counts["target"],1)
        book.enter(self.t+900000,self.t+900000,100.,100.25,-1,1.,self.inst)
        self.assertEqual(book.counts["reserved"],1)

    def test_short_gap_stop_uses_ask_not_stop_price(self):
        book = replay.Ledger(False)
        book.enter(self.t,self.t,100.,100.25,-1,1.,self.inst)
        arrays = self.ticks([self.t,self.t+61000,self.t+61001],[100.,103.,95.])
        book.advance(arrays,0,3)
        self.assertEqual(book.trades,[("2026-08",-1.625)])
        self.assertEqual(book.counts["gaps_over_60s"],1)
        self.assertEqual(book.counts["stop"],1)

    def test_unresolved_and_delayed_timeout_across_months(self):
        from datetime import datetime, timezone
        t = int(datetime(2026,8,31,23,tzinfo=timezone.utc).timestamp()*1000)
        book = replay.Ledger(False)
        book.enter(t,t,100.,100.25,1,1.,self.inst)
        book.advance(self.ticks([t],[100.]),0,1)
        self.assertTrue(book.summary()["unfinished"])
        self.assertEqual(replay.decision({"all_hours":book.summary()})["reason"],"open_position")
        book.advance(self.ticks([t+7200100,t+7200200],[101.25,110.]),0,2)
        self.assertEqual(book.trades,[("2026-08",.5)])
        self.assertEqual(book.counts["timeout"],1)
        self.assertEqual(book.counts["late_exit"],1)
        levels = book.summary()["scenarios"]["primary"]["daily_equity"]
        self.assertAlmostEqual(levels["2026-08-31"],100-.25*.175)
        self.assertAlmostEqual(levels["2026-09-01"],100+.25*.45)

    def test_filter_before_reservation_and_no_future_bar_requirement(self):
        from unittest.mock import patch
        run = replay.Replay()
        t = self.t
        bars = [s.Bar((t-offset)//1000,100.,101.,99.,100.) for offset in (1800000,900000,0)]
        arrays = self.ticks([t-900000,t,t+900000,t+7200000],[100.,100.,99.,101.])
        with patch.object(s,"complete_bars",return_value=(bars,{},0)), \
             patch.object(ep,"signal",return_value=dict(ema=1,atr=1.)):
            run.month("2026-08",[],arrays,self.inst)
        self.assertEqual(run.books["all_hours"].counts["reserved"],2)
        b = run.books["overlap"]
        self.assertEqual(b.counts["reserved"],1)
        self.assertEqual(b.counts["session_blocked"],1)
        self.assertEqual(b.trades,[("2026-08",.375)])
        self.assertEqual(run.report({})["reason"],"data_gate")

    def test_spread_and_quote_deadline(self):
        from unittest.mock import patch
        run = replay.Replay()
        bars = [s.Bar(self.t//1000+i*900,100.,101.,99.,100.) for i in range(2)]
        arrays = self.ticks([self.t+960000,self.t+1800000],[100.,100.])
        arrays[2][1] = 100.31
        with patch.object(s,"complete_bars",return_value=(bars,{},0)), \
             patch.object(ep,"signal",return_value=dict(ema=1,atr=1.)):
            run.month("2026-08",[],arrays,self.inst)
        self.assertEqual(run.missing,1)
        self.assertEqual(run.books["overlap"].counts["spread_blocked"],1)

    def test_decision_is_conjunctive(self):
        from copy import deepcopy
        main = dict(total=dict(n=32,profit_factor=1.31,mean_r=.1,sum_r=3.2),
                    monthly={m:dict(n=8,sum_r=.8) for m in s.MONTHS},sharpe=1.,max_drawdown_pct=2.)
        candidate = dict(unfinished=False,scenarios=dict(primary=main,stress=dict(total=dict(sum_r=1.6))))
        books = dict(overlap=candidate,all_hours=deepcopy(candidate))
        books["all_hours"]["scenarios"]["primary"]["total"]["mean_r"] = .01
        self.assertEqual(replay.decision(books)["status"],"REPLAY_LEAD_ONLY")
        main["total"]["profit_factor"] = 1.29
        self.assertEqual(replay.decision(books)["status"],"DO_NOT_ADVANCE")
        main["monthly"]["2026-08"]["n"] = 4
        self.assertEqual(replay.decision(books)["status"],"INCONCLUSIVE")


class EntrySessionTests(unittest.TestCase):
    def setUp(self):
        from datetime import datetime, timezone, timedelta
        self.c = SimpleNamespace(studies={})
        for month, (count, mean) in ema_sides.BASELINE.items():
            first = datetime.fromisoformat(month+"-01").replace(tzinfo=timezone.utc)
            rows = []
            for i in range(count):
                when = first + timedelta(days=i//2, hours=13 if i%2 else 4)
                rows.append(dict(ema_side=1 if i%2 else -1, entry_msc=int(when.timestamp())*1000,
                                 barrier_r=mean + (.1 if i%2 else -.1 if i<count-1 else 0)))
            self.c.studies[month] = dict(families=dict(ema=dict(retained=rows)))
        self.sides = ema_sides.report(self.c, dict(status="DIRECTION_LEAD_ONLY"))

    def test_calendar_boundaries(self):
        from datetime import datetime, timezone
        for m,d,start,ny,end,close in [(8,3,7,12,16,21),(10,26,8,12,17,21),(11,2,8,13,17,22)]:
            for h,name in [(0,"asia"),(start-1,"asia"),(start,"london"),(ny-1,"london"),
                           (ny,"overlap"),(end-1,"overlap"),(end,"new_york"),(close,"other")]:
                self.assertEqual(ema_sessions.bucket(datetime(2026,m,d,h,0,tzinfo=timezone.utc)), name)
        with self.assertRaises(ValueError):
            ema_sessions.bucket(datetime(2026,12,1,tzinfo=timezone.utc))

    def test_reconciled_without_entry_export(self):
        r = ema_sessions.report(self.c, self.sides)
        self.assertEqual(r["status"], "OVERLAP_LEAD_ONLY")
        self.assertNotIn("entry_msc", json.dumps(r,allow_nan=False))
        self.assertTrue(all(x>0 for x in r["omit_month_contrast_r"].values()))
        for label, p in r["pooled"].items():
            self.assertEqual(p["total"], self.sides["pooled"][label]["combined"])
            self.assertIsNone(p["groups"]["other"])
            self.assertEqual(p["omitted"]["overlap"],p["groups"]["asia"])
        self.assertIn("|primary|overlap|65|", "\n".join(ema_sessions.lines(r)))

    def test_monthly_scenarios_preserve_nonlinear_metrics(self):
        r = ema_sessions.report(self.c, self.sides)
        lines = "\n".join(ema_sessions.lines(r))
        for m, scenarios in r["monthly"].items():
            for key, cost in ema_sides.COSTS.items():
                values = [row["barrier_r"]-cost for row in
                          self.c.studies[m]["families"]["ema"]["retained"][::2]]
                self.assertEqual(scenarios[key]["groups"]["asia"], ema_sides.metrics(values))
                self.assertIn(f"|{m} {key}|asia|", lines)
        sept = r["monthly"]["2026-09"]
        self.assertEqual(sept["spread_only"]["groups"]["asia"]["win_rate"], 1.)
        self.assertEqual(sept["stress"]["groups"]["asia"]["win_rate"], 0.)

    def test_incomplete_or_unordered(self):
        self.assertEqual(ema_sessions.report(None,dict(status="INCONCLUSIVE"))["reason"],"side_gate")
        rows = self.c.studies["2026-08"]["families"]["ema"]["retained"]
        rows[1]["entry_msc"] = rows[0]["entry_msc"]
        self.assertEqual(ema_sessions.report(self.c,self.sides)["reason"],"entry_clock")
        del rows[0]["entry_msc"]
        self.assertEqual(ema_sessions.report(self.c,self.sides)["reason"],"entry_clock")

    def test_small_group_and_negative_contrast(self):
        r = ema_sessions.report(self.c, self.sides)
        primary = {m: d["primary"] for m,d in r["monthly"].items()}
        args = (r["pooled"]["primary"], primary, -0.1, r["omit_month_contrast_r"])
        self.assertEqual(ema_sessions.decision(*args), "DO_NOT_ADVANCE")
        primary["2026-11"]["groups"]["overlap"]["n"] = 2
        self.assertEqual(ema_sessions.decision(*args), "INCONCLUSIVE")

    def test_changed_baseline(self):
        self.sides["pooled"]["stress"]["combined"]["n"] -= 1
        self.assertEqual(ema_sessions.report(self.c,self.sides)["reason"], "baseline_changed")


class SideAttributionTests(unittest.TestCase):
    def setUp(self):
        self.control = dict(status="DIRECTION_LEAD_ONLY")
        self.c = SimpleNamespace(studies={})
        for month, (count, mean) in ema_sides.BASELINE.items():
            rows = [dict(ema_side=1 if i%2 else -1, barrier_r=mean) for i in range(count)]
            self.c.studies[month] = dict(families=dict(ema=dict(retained=rows)))

    def test_metrics_and_flat_resets(self):
        r = ema_sides.metrics([-1., -2., 0., -1., 2., 4.])
        self.assertEqual(r["max_consecutive_losses"], 2)
        self.assertAlmostEqual(r["profit_factor"], 1.5)
        self.assertAlmostEqual(r["win_rate"], 1/3)
        self.assertEqual(r["mean_win_r"], 3)
        self.assertAlmostEqual(r["mean_loss_r"], -4/3)
        self.assertIsNone(ema_sides.metrics([1.])["profit_factor"])
        self.assertIsNone(ema_sides.metrics([-1.])["mean_win_r"])

    def test_sum_and_omissions(self):
        r = ema_sides.report(self.c, self.control)
        self.assertEqual(r["status"], "BOTH_POSITIVE")
        self.assertEqual(r["positive_months"]["buy"], 3)
        self.assertEqual(r["excluding"]["2026-11"]["primary"]["combined"]["n"], 104)
        for label, cost in ema_sides.COSTS.items():
            d = r["pooled"][label]
            self.assertEqual(d["combined"]["n"], 133)
            self.assertAlmostEqual(d["buy"]["sum_r"]+d["sell"]["sum_r"],
                                   sum(n*(v-cost) for n,v in ema_sides.BASELINE.values()))
        self.assertIn("|primary|sell|", "\n".join(ema_sides.lines(r)))
        json.dumps(r, allow_nan=False)

    def test_original_side_and_month_order(self):
        for study in self.c.studies.values():
            rows = study["families"]["ema"]["retained"]
            for i in range(1,len(rows),2):
                rows[i]["barrier_r"] -= .5
                rows[i-1]["barrier_r"] += .5
        r = ema_sides.report(self.c, self.control)
        self.assertEqual(r["status"], "SELL_ONLY_POSITIVE")
        buy = r["pooled"]["primary"]["buy"]
        self.assertEqual(buy["max_consecutive_losses"], buy["n"])

    def test_missing_side_drift_and_gate(self):
        self.assertEqual(ema_sides.report(None, dict(status="INCONCLUSIVE"))["reason"], "direction_gate")
        rows = self.c.studies["2026-08"]["families"]["ema"]["retained"]
        del rows[0]["ema_side"]
        self.assertEqual(ema_sides.report(self.c, self.control)["reason"], "invalid_or_empty_side")
        rows.pop()
        self.assertEqual(ema_sides.report(self.c, self.control)["reason"], "baseline_changed")


class DirectionTests(unittest.TestCase):
    def setUp(self):
        self.paths = dict(status="DESCRIPTIVE_COMPLETE")
        self.c = SimpleNamespace(studies={}, reverse={})
        for month, n in zip(s.MONTHS, (34, 33, 37, 29)):
            rows = [dict(barrier_r=.10793) for _ in range(n)]
            self.c.studies[month] = dict(families=dict(ema=dict(retained=rows)))
            self.c.reverse[month] = [0.] * n

    def test_exact_coin_weighted_by_paths(self):
        self.c.reverse[s.MONTHS[0]] = [.2] * 34
        r = ep.direction_report(self.c, self.paths)
        self.assertEqual(r["status"], "DIRECTION_LEAD_ONLY")
        self.assertEqual(r["positive_months"], 3)
        self.assertAlmostEqual(r["pooled"]["coin"], (.10793 + .2*34/133)/2)
        self.assertAlmostEqual(r["pooled"]["after_010"]["ema"], .00793)
        self.assertIn("|pooled|133|", ep.direction_lines(r)[-1])

    def test_two_positive_months_do_not_advance(self):
        for m in s.MONTHS[:2]:
            self.c.reverse[m] = [.11] * len(self.c.reverse[m])
        r = ep.direction_report(self.c, self.paths)
        self.assertGreater(r["pooled"]["edge"], 0)
        self.assertEqual(r["status"], "DO_NOT_ADVANCE")

    def test_incomplete_or_changed(self):
        self.assertEqual(ep.direction_report(None, dict(status="DATA_INADEQUATE"))["status"], "INCONCLUSIVE")
        self.c.reverse[s.MONTHS[0]][0] = None
        self.assertEqual(ep.direction_report(self.c, self.paths)["reason"], "empty_or_unmatched")
        self.c.reverse[s.MONTHS[0]][0] = 0.
        self.c.studies[s.MONTHS[0]]["families"]["ema"]["retained"][0]["barrier_r"] = 1.
        self.assertEqual(ep.direction_report(self.c, self.paths)["reason"], "baseline_changed")


class TimeframeComparisonTests(unittest.TestCase):
    def test_complete_m5_buckets_and_gap(self):
        minutes=[s.Minute(i*60,100.,101.+i,99.,100.+i,i*60000,100.,100.1)
                 for i in range(20) if i!=7]
        bars,_,partial=s.complete_bars(minutes,300)
        self.assertEqual([b.t for b in bars],[0,600,900])
        self.assertEqual((bars[0].high,bars[0].close,partial),(105.,104.,1))
        with self.assertRaises(ValueError):
            s.complete_bars(minutes,1800)

    def test_m5_signal_uses_only_closed_bars_and_rejects_gap(self):
        bars=[s.Bar(i*300,100.,101.,99.,100.) for i in range(107)]
        bars[104]=s.Bar(104*300,100.,103.,100.,102.)
        bars[105]=s.Bar(105*300,102.,102.,101.,101.5)
        bars[106]=s.Bar(106*300,101.5,103.,101.,102.)
        f=ep.signal(bars,106,300)
        self.assertEqual(f["pullback"],1)
        self.assertEqual(f,ep.signal(bars+[s.Bar(107*300,1.,1.,1.,1.)],106,300))
        self.assertIsNone(ep.signal(bars,106,900))
        broken=bars[:90]+[s.Bar(b.t+300,b.open,b.high,b.low,b.close) for b in bars[90:]]
        self.assertIsNone(ep.signal(broken,106,300))

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"native adapter dependency installed on Windows")
    def test_fixed_clock_horizon_both_intervals(self):
        import numpy as np
        from unittest.mock import patch
        instrument=dict(point=.01,tick_size=.01,digits=2,min_distance=0.)
        for seconds in (300,900):
            entry=107*seconds
            endpoint=entry+7200
            minutes=[s.Minute(t,100.,100.,100.,100.,t*1000,100.,100.1)
                     for t in range(0,endpoint+seconds,60)]
            times=np.array([m.quote_msc for m in minutes],dtype=np.int64)
            bid=np.full(len(times),100.)
            bid[times>=endpoint*1000]=101.
            ask=bid+.1
            def fixture(bars,i,interval):
                self.assertEqual(interval,seconds)
                return dict(pullback=1,ema=1,atr=1.) if i==106 else None
            with patch.object(ep,"signal",side_effect=fixture):
                reverse = []
                out=ep.evaluate_month(minutes,(times,bid,ask),instrument,seconds,reverse=reverse)
                if seconds == 900:
                    self.assertEqual(out["families"]["ema"]["retained"][0]["ema_side"], 1)
                    self.assertEqual(out["families"]["ema"]["retained"][0]["entry_msc"],entry*1000)
                    self.assertAlmostEqual(reverse[0], -.55)
                    self.assertEqual(len(reverse), 1)
                else:
                    self.assertEqual(reverse, [])
            rows=out["families"]["pullback"]["retained"]
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["outcome"],"TIMEOUT")
            self.assertAlmostEqual(rows[0]["horizon_r"],.45)
            self.assertAlmostEqual(rows[0]["spread_r"],.05)
            with patch.object(ep,"signal",side_effect=fixture):
                out=ep.evaluate_month([m for m in minutes if m.t!=entry+60],
                                      (times,bid,ask),instrument,seconds)
            self.assertEqual(out["families"]["pullback"]["path_available"],0)

    def test_comparison_gate(self):
        def row(n,mean,fraction=1.):
            return dict(retained=n,mean_barrier_r=mean,path_fraction=fraction)
        monthly={chart:{m:dict(families={"pullback":row(30,mean)})
                        for m in s.MONTHS} for chart,mean in (("M5",.2),("M15",.1))}
        pooled={chart:{"pullback":row(120,mean)} for chart,mean in (("M5",.2),("M15",.1))}
        self.assertEqual(ep.comparison_decision(monthly,pooled,"pullback")["verdict"],"M5_RESEARCH_LEAD_ONLY")
        monthly["M5"][s.MONTHS[0]]["families"]["pullback"]=row(30,-.01)
        self.assertEqual(ep.comparison_decision(monthly,pooled,"pullback")["verdict"],"NO_M5_ADVANCE")
        monthly["M5"][s.MONTHS[0]]["families"]["pullback"]=row(29,.2)
        self.assertEqual(ep.comparison_decision(monthly,pooled,"pullback")["verdict"],"INCONCLUSIVE")
        result=ep.timeframe_comparison(ep.Collector(.01,.01,2,0),
                                      {"data_gates":{m:{"pass_gate":False} for m in s.MONTHS}})
        self.assertEqual(result["status"],"DATA_INADEQUATE")
        self.assertIsNone(result["pooled"])


class TightChannelTests(unittest.TestCase):
    def bars(self, closes):
        return [s.Bar(i*300,c,c+.1,c-.1,c) for i,c in enumerate(closes)]

    def test_up_down_and_deep_retracement(self):
        up=self.bars([100+i for i in range(12)])
        down=self.bars([120-i for i in range(12)])
        self.assertEqual(tc.classify(up),"TIGHT_UP")
        self.assertEqual(tc.classify(down),"TIGHT_DOWN")
        b=up[-1]
        deep=up[:-1]+[s.Bar(b.t,b.open,b.high,99.,b.close)]
        self.assertEqual(tc.classify(deep),"OTHER")

    def test_nonadvancing_run_and_flat(self):
        self.assertEqual(tc.classify(self.bars([100,101,102,103,103,103,103,104,105,106,107,108])),"OTHER")
        self.assertEqual(tc.classify(self.bars([100,101,102,103,103,103,104,105,106,107,108,109])),"TIGHT_UP")
        self.assertEqual(tc.classify(self.bars([100]*12)),"OTHER")
        self.assertEqual(tc.classify(self.bars([100,101,100,101,100,101,100,101,100,101,100,101])),"OTHER")

    def test_causality_and_gap(self):
        bars=self.bars([100+i for i in range(35)])
        result=tc.labels(bars)
        self.assertEqual(result[:11],[None]*11)
        self.assertEqual(result[11],"TIGHT_UP")
        for n in range(len(bars)+1):
            self.assertEqual(tc.labels(bars[:n]),result[:n])
        broken=bars[:15]+bars[16:]
        labels=tc.labels(broken)
        self.assertEqual(labels[15:26],[None]*11)
        self.assertEqual(labels[26],"TIGHT_UP")
        b=bars[11]
        self.assertIsNone(tc.classify(bars[:11]+[s.Bar(b.t,b.open,b.high,0.,b.close)]))

    def test_sample_inventory_and_nonoverlap(self):
        minutes=[s.Minute(i*60,100.+i//5,100.1+i//5,99.9+i//5,100.+i//5,
                          i*60000,100.+i//5,100.1+i//5) for i in range(300)]
        result=tc.summarize([tc.study(minutes)])
        self.assertEqual(result["classified_bars"],49)
        # The last complete candle closes at 18000, but the fixture ends
        # at minute 17940. A forward candle alone is not an endpoint quote.
        self.assertEqual(result["states"]["TIGHT_UP"]["eligible"],24)
        self.assertEqual(result["narrow_retained"],1)
        # One observed endpoint minute restores the boundary sample, without
        # creating another complete M5 candle or changing state occupancy.
        endpoint=minutes+[s.Minute(18000,160.,160.1,159.9,160.,18000000,160.,160.1)]
        with_endpoint=tc.summarize([tc.study(endpoint)])
        self.assertEqual(with_endpoint["complete_bars"],60)
        self.assertEqual(with_endpoint["partial_buckets"],1)
        self.assertEqual(with_endpoint["classified_bars"],49)
        self.assertEqual(with_endpoint["states"]["TIGHT_UP"]["eligible"],25)
        self.assertEqual(with_endpoint["narrow_retained"],2)
        self.assertEqual(result["states"]["TIGHT_UP"]["median_run_bars"],49)
        self.assertEqual(result["states"]["TIGHT_UP"]["same_state_next_bar"],1.)
        self.assertEqual(result["states"]["OTHER"]["n"],0)
        # Month boundaries do not combine runs.
        double=tc.summarize([tc.study(minutes),tc.study(minutes)])
        self.assertEqual(double["states"]["TIGHT_UP"]["observed_runs"],2)

    def test_gate_suppresses_results(self):
        result=tc.report(s.Collector(),{"data_gates":{m:{"pass_gate":False} for m in s.MONTHS}})
        self.assertEqual(result["status"],"DATA_INADEQUATE")
        self.assertIsNone(result["pooled"])
        self.assertFalse(result["returns_calculated"])
        self.assertFalse(result["automatic_promotion"])


class TightChannelHorizonTests(unittest.TestCase):
    def minutes(self):
        return [s.Minute(i*60,100.+i//5,100.1+i//5,99.9+i//5,100.+i//5,
                         i*60000,100.+i//5,100.1+i//5) for i in range(301)]

    def test_fixed_horizons_and_original_parity(self):
        minutes=self.minutes()
        bars,quotes,partial=s.complete_bars(minutes,300)
        labels=tc.labels(bars)
        counts=[]
        for h,expected,retained in ((3,46,16),(6,43,8),(12,37,4),(24,25,2)):
            out=tc.summarize([tc.inventory(bars,quotes,partial,labels,h)])
            self.assertEqual(out["classified_bars"],49)
            self.assertEqual(out["states"]["TIGHT_UP"]["eligible"],expected)
            self.assertEqual(out["narrow_retained"],retained)
            counts.append(out["narrow_retained"])
        self.assertEqual(tc.inventory(bars,quotes,partial,labels,24),tc.study(minutes))

    def test_survival_censoring_and_interruption(self):
        bars=[s.Bar(i*300,100.,101.,99.,100.) for i in range(7)]
        states=["TIGHT_UP","TIGHT_UP","OTHER","TIGHT_UP","TIGHT_UP","TIGHT_UP","TIGHT_UP"]
        q=tc.survival(bars,states,3)["TIGHT_UP"]
        self.assertEqual(q,dict(started=6,observable=3,survived=1,censored=3))
        gap=bars[:3]+[s.Bar(b.t+300,b.open,b.high,b.low,b.close) for b in bars[3:]]
        q=tc.survival(gap,states,3)["TIGHT_UP"]
        self.assertEqual(q,dict(started=6,observable=1,survived=1,censored=5))

    def test_report_only_primary_gate_and_parity(self):
        source=s.Collector()
        source.minutes={m:self.minutes() for m in s.MONTHS}
        gates={"data_gates":{m:{"pass_gate":True} for m in s.MONTHS}}
        original=tc.report(source,gates)
        report=tc.horizon_report(source,gates,original)
        self.assertTrue(report["original_parity"])
        self.assertEqual(report["status"],"INCONCLUSIVE")
        self.assertEqual(report["policy"]["primary_minutes"],30)
        self.assertFalse(report["primary_checks"]["monthly_retained"])
        self.assertFalse(report["returns_calculated"])
        self.assertEqual(report["horizons"]["120"]["pooled"],original["pooled"])
        gates["data_gates"][s.MONTHS[0]]["pass_gate"]=False
        self.assertIsNone(tc.horizon_report(source,gates,original)["horizons"])


class ChannelDirectionTests(unittest.TestCase):
    def test_quote_side_and_double_spread(self):
        up=[s.Bar(0,100.,101.,99.,100.),s.Bar(300,100.,103.,100.,102.)]
        down=[up[1],up[0]]
        a=SimpleNamespace(bid=100.,ask=100.25)
        z=SimpleNamespace(bid=102.,ask=102.5)
        v=cd.response(up,a,z)
        self.assertAlmostEqual(v["raw"],.5)
        self.assertAlmostEqual(v["continuation"],.4375)
        self.assertAlmostEqual(v["reversal"],-.625)
        self.assertAlmostEqual(v["continuation_stress"],.375)
        self.assertAlmostEqual(v["reversal_stress"],-.75)
        w=cd.response(down,a,z)
        self.assertEqual(w["continuation"],v["reversal"])
        self.assertEqual(w["reversal"],v["continuation"])
        self.assertIsNone(cd.response([up[0]]*12,a,z))

    def test_inventory_parity_and_gap(self):
        minutes=TightChannelHorizonTests().minutes()
        for data in (minutes,[m for m in minutes if m.t!=7200]):
            bars,quotes,partial=s.complete_bars(data,300)
            original=tc.summarize([tc.inventory(bars,quotes,partial,tc.labels(bars),6)])
            rows=cd.study(data,original)
            summary=cd.summarize(rows)
            self.assertEqual(summary["TIGHT"]["retained"],original["narrow_retained"])
            original["states"]["TIGHT_UP"]["retained"]+=1
            with self.assertRaises(ValueError):
                cd.study(data,original)

    def test_flat_reference_consumes_inventory(self):
        minutes=[s.Minute(i*60,100.,101.,99.,100.,i*60000,100.,100.1) for i in range(301)]
        bars,quotes,partial=s.complete_bars(minutes,300)
        original=tc.summarize([tc.inventory(bars,quotes,partial,tc.labels(bars),6)])
        rows=cd.study(minutes,original)
        result=cd.summarize(rows)["OTHER"]
        self.assertGreater(result["retained"],0)
        self.assertEqual(result["unoriented"],result["retained"])
        self.assertIsNone(result["mean_continuation"])

    def test_decision_and_gate(self):
        def row(mean):
            return dict(oriented=40,mean_continuation=mean,mean_reversal=-mean,
                        mean_continuation_stress=mean-.01)
        pooled={k:row(.2 if k!="OTHER" else .1) for k in (*tc.STATES,"TIGHT")}
        monthly={m:{k:dict(v) for k,v in pooled.items()} for m in s.MONTHS}
        boot={k:dict(defined=True,lower=.01) for k in ("mean","difference")}
        self.assertEqual(cd.decision(monthly,pooled,boot,True)["verdict"],"DIRECTIONAL_RESEARCH_LEAD_ONLY")
        boot["mean"]["lower"]=-.01
        self.assertEqual(cd.decision(monthly,pooled,boot,True)["verdict"],"DO_NOT_ADVANCE")
        self.assertEqual(cd.decision(monthly,pooled,boot,False)["verdict"],"INCONCLUSIVE")
        result=cd.report(s.Collector(),{"data_gates":{m:{"pass_gate":False} for m in s.MONTHS}},None)
        self.assertEqual(result["status"],"DATA_INADEQUATE")

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"native adapter dependency installed on Windows")
    def test_bootstrap_shared_clusters_and_reproducibility(self):
        from datetime import date
        studies={}
        for month in s.MONTHS:
            epoch=(date.fromisoformat(month+"-01")-date(1970,1,1)).days*86400
            studies[month]=[dict(state=k,t=epoch+i*86400,value={"continuation":v})
                            for i in range(28) for k,v in (("TIGHT_UP",.25),("OTHER",.125))]
        b=cd.bootstrap(studies)
        self.assertEqual(b,cd.bootstrap(studies))
        self.assertEqual(b["mean"]["undefined"],0)
        self.assertAlmostEqual(b["mean"]["lower"],.25)
        self.assertAlmostEqual(b["difference"]["lower"],.125)


class TradingRangeTests(unittest.TestCase):
    def bars(self,closes):
        return [s.Bar(i*300,c,max(108.,c),min(100.,c),c) for i,c in enumerate(closes)]

    def test_alternation_and_quartiles(self):
        prior=[101.,107.]*10+[101.]
        for c,state in ((100.,"RANGE_LOW"),(102.,"RANGE_LOW"),(104.,"RANGE_MID"),
                        (106.,"RANGE_HIGH"),(108.,"RANGE_HIGH")):
            self.assertEqual(tr.classify(self.bars(prior+[c])),(state,8.))
        self.assertEqual(tr.classify(self.bars(prior+[108.1])),("OTHER",None))
        self.assertEqual(tr.classify(self.bars([104.]*22)),("OTHER",None))
        self.assertEqual(tr.classify(self.bars([100.+i*.25 for i in range(22)])),("OTHER",None))
        self.assertEqual(tr.classify(self.bars([101.,103.,101.,103.]*5+[101.,101.])),("OTHER",None))

    def test_causal_prefix_gap_and_prior_bounds(self):
        bars=self.bars([101.,107.]*16)
        labels=tr.labels(bars)
        self.assertEqual(labels[:21],[None]*21)
        for n in range(len(bars)+1):
            self.assertEqual(tr.labels(bars[:n]),labels[:n])
        self.assertIsNone(tr.classify(bars[:20]+bars[21:23]))
        b=bars[21]
        changed=bars[:21]+[s.Bar(b.t,b.open,150.,90.,b.close)]
        self.assertEqual(tr.classify(changed),("RANGE_HIGH",8.))
        self.assertIsNone(tr.classify(bars[:21]+[s.Bar(b.t,b.open,b.high,0.,b.close)]))

    def test_endpoint_and_global_nonoverlap(self):
        # 34 complete M5 bars, first label i=21, six-bar horizon.
        minutes=[s.Minute(i*60,101.+6*((i//5)%2),108.,100.,101.+6*((i//5)%2),
                         i*60000,101.,101.25) for i in range(170)]
        out=tr.summarize([tr.study(minutes)])
        self.assertEqual(out["classified_bars"],13)
        self.assertEqual(out["range_n"],13)
        self.assertEqual(sum(out["states"][k]["eligible"] for k in tr.EDGES),6)
        self.assertEqual(out["edge_retained"],1)
        self.assertEqual(out["states"]["RANGE_HIGH"]["median_width_spread"],32.)
        extra=minutes+[s.Minute(10200,101.,108.,100.,101.,10200000,101.,101.25)]
        with_endpoint=tr.summarize([tr.study(extra)])
        self.assertEqual(sum(with_endpoint["states"][k]["eligible"] for k in tr.EDGES),7)
        self.assertEqual(with_endpoint["edge_retained"],2)
        self.assertEqual(with_endpoint["classified_bars"],13)
        # A missing future minute invalidates every otherwise eligible path here.
        gap=tr.summarize([tr.study([m for m in minutes if m.t!=8100])])
        self.assertEqual(gap["edge_retained"],0)

    def test_gates(self):
        out=tr.report(s.Collector(),{"data_gates":{m:{"pass_gate":False} for m in s.MONTHS}})
        self.assertEqual(out["status"],"DATA_INADEQUATE")
        self.assertIsNone(out["pooled"])
        self.assertFalse(out["returns_calculated"])
        monthly={m:dict(edge_retained=30,edge_path_fraction=.85) for m in s.MONTHS}
        pooled={"states":{k:{"retained":30} for k in tr.EDGES}}
        self.assertTrue(all(tr.checks(monthly,pooled).values()))
        monthly[s.MONTHS[0]]["edge_retained"]=29
        self.assertFalse(tr.checks(monthly,pooled)["monthly_edges"])


class RangeEdgeTests(unittest.TestCase):
    def test_sides_and_cost(self):
        a=SimpleNamespace(bid=100.,ask=100.25)
        z=SimpleNamespace(bid=102.,ask=102.5)
        v=re.response(1,8.,a,z)
        w=re.response(-1,8.,a,z)
        self.assertAlmostEqual(v["inward"],.21875)
        self.assertAlmostEqual(v["outward"],-.3125)
        self.assertAlmostEqual(v["inward_stress"],.1875)
        self.assertAlmostEqual(v["outward_stress"],-.375)
        self.assertEqual(w["inward"],v["outward"])
        self.assertEqual(w["outward"],v["inward"])
        with self.assertRaises(ValueError):
            re.response(1,0.,a,z)

    def test_reference_geometry(self):
        prior=[s.Bar(i*300,104.,108.,100.,104.) for i in range(21)]
        for close,state in ((102.,"RANGE_LOW"),(106.,"RANGE_HIGH"),(104.,None),(109.,None)):
            window=prior+[s.Bar(6300,close,max(close,108.),100.,close)]
            self.assertEqual(tr.classify(window),("OTHER",None))
            self.assertEqual(re.geometry(window),(state,8.) if state else None)
        flat=[s.Bar(i*300,100.,100.,100.,100.) for i in range(22)]
        self.assertIsNone(re.geometry(flat))

    def test_inventory_and_reference_slot(self):
        minutes=[s.Minute(i*60,101.+6*((i//5)%2),108.,100.,101.+6*((i//5)%2),
                         i*60000,101.,101.25) for i in range(171)]
        for data in (minutes,[m for m in minutes if m.t!=8100]):
            original=tr.summarize([tr.study(data)])
            out=re.summarize([re.study(data,original)])
            self.assertEqual(out["RANGE"]["n"],original["edge_retained"])
            original["states"]["RANGE_HIGH"]["eligible"]+=1
            with self.assertRaises(ValueError):
                re.study(data,original)
        flat=[s.Minute(i*60,101.,108.,100.,101.,i*60000,101.,101.25) for i in range(171)]
        original=tr.summarize([tr.study(flat)])
        out=re.summarize([re.study(flat,original)])
        self.assertEqual(out["OTHER_LOW"]["n"],original["states"]["OTHER"]["retained"])
        self.assertEqual(out["excluded"]["other_not_edge"],0)
        self.assertEqual(out["RANGE"]["n"],0)

    def test_gates(self):
        def row(mean):
            return dict(n=40,mean_inward=mean,mean_outward=-mean,mean_inward_stress=mean-.01)
        pooled={k:row(.2 if k.startswith("RANGE") else .1) for k in (*re.GROUPS,"RANGE","REFERENCE")}
        monthly={m:{k:dict(v) for k,v in pooled.items()} for m in s.MONTHS}
        boot={k:dict(defined=True,lower=.01) for k in ("mean","difference")}
        self.assertEqual(re.decision(monthly,pooled,boot,True)["verdict"],"EDGE_RESEARCH_LEAD_ONLY")
        boot["difference"]["lower"]=-.01
        self.assertEqual(re.decision(monthly,pooled,boot,True)["verdict"],"DO_NOT_ADVANCE")
        self.assertEqual(re.decision(monthly,pooled,boot,False)["verdict"],"INCONCLUSIVE")
        self.assertEqual(re.report(s.Collector(),{"data_gates":{m:{"pass_gate":False} for m in s.MONTHS}},None)["status"],"DATA_INADEQUATE")

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"native adapter dependency installed on Windows")
    def test_bootstrap_adapter(self):
        studies={}
        for month in s.MONTHS:
            epoch=(date.fromisoformat(month+"-01")-date(1970,1,1)).days*86400
            studies[month]=dict(rows=[dict(state=k,t=epoch+i*86400,value={"inward":v})
                    for i in range(28) for k,v in (("RANGE_LOW",.25),("OTHER_HIGH",.125))])
        boot=re.bootstrap(studies)
        self.assertEqual(boot,re.bootstrap(studies))
        self.assertAlmostEqual(boot["mean"]["lower"],.25)
        self.assertAlmostEqual(boot["difference"]["lower"],.125)


if __name__=="__main__":
    unittest.main()
