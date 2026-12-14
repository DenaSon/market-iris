import tempfile
import unittest
from decimal import Decimal as D
from pathlib import Path
from datetime import timezone
import pullback_research as p


def candle(t,close,hi,lo,br=0,fresh=0,prior_hi=110,prior_lo=90):
    return dict(t=t,decision=t+900,close=D(close),high=D(hi),low=D(lo),
                prior_high20=D(prior_hi),prior_low20=D(prior_lo),break_=br,**{"break":br},
                fresh=fresh,valid=True,atr14=D(2),bid=D(close),ask=D(close)+D("0.2"))


class PullbackTests(unittest.TestCase):
    def test_frozen_plan(self):
        instrument=dict(symbol="XAUUSD_o",properties=dict(point=.01))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p.prepare(root,instrument,"fixture")
            self.assertEqual(p.load_json(root/"experiment-lock.json"),p.lock_object(instrument,"fixture"))
            plan=p.specs(instrument)
            self.assertEqual(len(plan),10)
            self.assertTrue(all(s["scenarios"]==[p.wf.CONTROL] for s in plan))
            self.assertEqual(plan[-2]["windows"],plan[-1]["windows"])
            self.assertEqual(plan[-1]["tick_model"],"real")
            self.assertTrue(all(p.wf.date(w[2])<=p.wf.date("2024.01.01") for w in p.PRIMARY))
            with self.assertRaises(ValueError):
                p.prepare(root,instrument,"fixture")

    def test_break_edges(self):
        self.assertEqual(p.break_side(D(110),D(110),D(90)),1)
        self.assertEqual(p.break_side(D(90),D(110),D(90)),-1)
        self.assertEqual(p.break_side(D(100),D(100),D(100)),0)

    def test_buy_and_sell(self):
        a,b,c=candle(0,115,116,110,1,1),candle(900,110,113,109),candle(1800,113,114,110)
        self.assertEqual(p.pullback_side([a,b,c],2),1)
        b["close"]=D(109)
        self.assertEqual(p.pullback_side([a,b,c],2),0)
        a,b,c=candle(0,85,90,84,-1,-1),candle(900,90,91,87),candle(1800,87,90,86)
        self.assertEqual(p.pullback_side([a,b,c],2),-1)
        a["fresh"]=0
        self.assertEqual(p.pullback_side([a,b,c],2),0)

    def test_gap_and_unreconstructed(self):
        a,b,c=candle(0,115,116,110,1,1),candle(900,110,113,109),candle(2700,113,114,110)
        self.assertEqual(p.pullback_side([a,b,c],2),0)
        c["t"]=1800
        c["break"]=None
        self.assertEqual(p.pullback_side([a,b,c],2),0)

    def test_quote_response_spread(self):
        a,z=candle(0,100,101,99),candle(900,102,103,101)
        self.assertAlmostEqual(p.response([a,z],0,1,1)["net"],.9)
        self.assertAlmostEqual(p.response([a,z],0,-1,1)["net"],-1.1)
        self.assertAlmostEqual(p.response([a,z],0,1,1)["stress"],.8)
        z["valid"]=False
        self.assertIsNone(p.response([a,z],0,1,1))
        z["valid"]=True
        z["t"]=1800
        self.assertIsNone(p.response([a,z],0,1,1))

    def test_nonoverlap(self):
        rows=[dict(entry=0,end=7200),dict(entry=900,end=8100),dict(entry=7200,end=14400)]
        self.assertEqual(p.nonoverlap(rows),[rows[0],rows[2]])

    def test_reconstruct_previous_twenty(self):
        rows=[]
        for i in range(22):
            row=dict(bar_time=str(900*(i+1)),decision_time=str(900*(i+2)),action="NONE",
                     m15_status="READY",m15_bar=str(900*(i+1)),quote_status="READY",bid="100",ask="100.2")
            row.update({"m15_"+k:v for k,v in dict(open="100",high="101",low="99",close="100",atr14="2",prior_high20="101",prior_low20="99").items()})
            rows.append(row)
        self.assertIsNone(p.parse_bars(rows)[19]["break"])
        self.assertEqual(p.parse_bars(rows)[20]["break"],0)
        rows[20]["m15_prior_high20"]="102"
        with self.assertRaisesRegex(ValueError,"reconstruction"):
            p.parse_bars(rows)

    def test_decision_and_missing_sample(self):
        studies=[]
        for _,start,_ in p.PRIMARY:
            t=int(p.wf.date(start).replace(tzinfo=timezone.utc).timestamp())
            rows=[dict(t=t+i*7200,entry=t+i*7200,end=t+(i+1)*7200,side="buy",
                       net=.5,raw=.6,stress=.4,mfe=1.,mae=.5) for i in range(13)]
            studies.append(dict(primary=rows,all_primary=rows,ema=[{**rows[0],"net":0.0}],bars=1000,
                                eligible_bars=999,pattern_counts=dict(pullback=13)))
        self.assertEqual(p.decision(studies,True)["verdict"],"ADVANCE_TO_NATIVE_CANDIDATE_RESEARCH")
        self.assertEqual(p.decision(studies,False)["verdict"],"INCONCLUSIVE")
        for s in studies:
            for row in s["primary"]:
                row["net"]=-.1
        self.assertEqual(p.decision(studies,True)["verdict"],"REJECT_ADVANCEMENT")
        studies[0]["primary"]=[]
        self.assertEqual(p.decision(studies,True)["verdict"],"INCONCLUSIVE")


if __name__=="__main__":
    unittest.main()
