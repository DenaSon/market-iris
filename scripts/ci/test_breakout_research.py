import tempfile
import unittest
from pathlib import Path
import breakout_research as b
from test_signal_context import fixture


def trade(net):
    return dict(net_usd=net,commission_usd=0,swap_usd=0,fee_usd=0,price_profit_usd=net)


def passing():
    return [[dict(positions=[trade(10)]*10+[trade(-12)]*15,drawdown=3),
             dict(positions=[trade(20)]*15+[trade(-10)]*10,drawdown=2)] for _ in range(3)]


class BreakoutTests(unittest.TestCase):
    def test_frozen_plan(self):
        instrument=dict(symbol="XAUUSD_o",properties=dict(point=0.01))
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            b.prepare(root,instrument,"test")
            self.assertEqual(b.load_json(root/"experiment-lock.json"),b.lock_object(instrument,"test"))
            self.assertEqual(len(list((root/"specs").glob("*.json"))),5)
            self.assertEqual([s["tick_model"] for s in b.specs(instrument)],["generated"]*4+["real"])
            self.assertEqual(b.specs(instrument)[-2]["windows"],b.specs(instrument)[-1]["windows"])
            self.assertTrue(all(s["scenarios"]==b.CASES for s in b.specs(instrument)))
            with self.assertRaises(ValueError):
                b.prepare(root,instrument,"test")

    def test_buy_inclusive_and_above(self):
        _,rows,_,_=fixture()
        for close in ("3310","3311"):
            rows[0]["m15_close"]=close
            self.assertEqual(b.validate_filter(rows,True)[0],{})

    def test_sell_inclusive_and_below(self):
        _,rows,_,_=fixture()
        rows[0]["action"]="SELL"
        for close in ("3280","3279"):
            rows[0]["m15_close"]=close
            self.assertEqual(b.validate_filter(rows,True)[0],{})

    def test_inside_rejected_and_disabled_unchanged(self):
        _,rows,_,_=fixture()
        self.assertEqual(b.validate_filter(rows,False)[0],{})
        with self.assertRaisesRegex(ValueError,"did not block"):
            b.validate_filter(rows,True)
        rows[0].update(outcome="BLOCKED",outcome_reason="BREAKOUT_NOT_CONFIRMED",deal="0")
        self.assertEqual(b.validate_filter(rows,True)[0],{"BREAKOUT_NOT_CONFIRMED":1})
        with self.assertRaisesRegex(ValueError,"Unexpected breakout"):
            b.validate_filter(rows,False)

    def test_missing_and_no_signal(self):
        _,rows,_,_=fixture()
        rows[0].update(m15_status="UNAVAILABLE",outcome="BLOCKED",outcome_reason="BREAKOUT_DATA_UNAVAILABLE",deal="0")
        self.assertEqual(b.validate_filter(rows,True)[0],{"BREAKOUT_DATA_UNAVAILABLE":1})
        rows[0].update(action="NONE",outcome="NO_SIGNAL",outcome_reason="")
        self.assertEqual(b.validate_filter(rows,True)[0],{})

    def test_no_adx_combination(self):
        _,rows,_,_=fixture()
        rows[0].update(m15_close="3310",outcome="BLOCKED",outcome_reason="ADX_BELOW_THRESHOLD",deal="0")
        with self.assertRaisesRegex(ValueError,"ADX"):
            b.validate_filter(rows,True)

    def test_screening_not_promotion(self):
        d=b.decision(passing(),True,True)
        self.assertEqual(d["verdict"],"ADVANCE_TO_FURTHER_RESEARCH")
        self.assertFalse(d["production_accepted"])
        self.assertTrue(all(d["checks"].values()))

    def test_missing_real_or_sample(self):
        self.assertEqual(b.decision(passing(),False,True)["verdict"],"INCONCLUSIVE")
        p=passing()
        p[0][1]["positions"]=p[0][1]["positions"][:14]
        self.assertEqual(b.decision(p,True,True)["verdict"],"INCONCLUSIVE")

    def test_reject_drawdown(self):
        p=passing()
        p[0][1]["drawdown"]=6
        self.assertEqual(b.decision(p,True,True)["verdict"],"REJECT_ADVANCEMENT")

    def test_reject_after_cost_pf(self):
        p=passing()
        for pair in p:
            pair[1]["positions"]=[trade(11)]*15+[trade(-15)]*10
        self.assertEqual(b.decision(p,True,True)["verdict"],"REJECT_ADVANCEMENT")


if __name__=="__main__":
    unittest.main()
