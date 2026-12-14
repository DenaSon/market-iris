import tempfile
import unittest
from pathlib import Path

import adx_research as adx
import signal_context as ctx
from test_signal_context import fixture


def evidence(net=100, trades=25, drawdown=2, gross_profit=300, gross_loss=-200):
    return dict(net_profit=net, trades=trades, max_equity_drawdown_pct=drawdown,
                gross_profit=gross_profit, gross_loss=gross_loss)


def passing():
    return [(evidence(net=-50, drawdown=3), evidence()) for _ in range(3)]


class AdxResearchTests(unittest.TestCase):
    def test_locked_dates_and_cases(self):
        instrument = dict(symbol="XAUUSD_o", properties=dict(point=0.01))
        specs = adx.specs(instrument)
        self.assertEqual(len(specs),5)
        self.assertEqual(len({adx.filename(s) for s in specs}),5)
        self.assertTrue(all(s["scenarios"] == adx.CASES for s in specs))
        self.assertEqual(specs[-1]["tick_model"],"real")
        previous = adx.wf.date("2025.11.01")
        for spec in specs[:4]:
            w = spec["windows"][0]
            start,end = adx.wf.date(w["from"]),adx.wf.date(w["to"])
            self.assertGreaterEqual(start,previous)
            self.assertEqual(start.weekday(),0)
            self.assertEqual(end.weekday(),5)
            previous=end
        self.assertEqual(specs[-2]["windows"],specs[-1]["windows"])

    def test_prepare_lock_fresh(self):
        instrument = dict(symbol="XAUUSD_o", properties=dict(point=0.01))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            adx.prepare(root,instrument,"test-commit")
            self.assertEqual(adx.load_json(root/"experiment-lock.json"),adx.lock_object(instrument,"test-commit"))
            self.assertEqual(len(list((root/"specs").glob("*.json"))),5)
            with self.assertRaisesRegex(ValueError,"fresh"):
                adx.prepare(root,instrument,"test-commit")

    def test_threshold_inclusive(self):
        _,rows,_,_=fixture()
        rows[0]["h1_adx14"]="25"
        blocks,_=adx.validate_filter(rows,True)
        self.assertEqual(blocks,{})

    def test_weak_signal_requires_native_block(self):
        _,rows,_,_=fixture()
        rows[0]["h1_adx14"]="24.99"
        with self.assertRaisesRegex(ValueError,"did not block"):
            adx.validate_filter(rows,True)
        rows[0].update(outcome="BLOCKED",outcome_reason="ADX_BELOW_THRESHOLD",deal="0")
        blocks,_=adx.validate_filter(rows,True)
        self.assertEqual(blocks,{"ADX_BELOW_THRESHOLD":1})

    def test_unavailable_signal_requires_block(self):
        _,rows,_,_=fixture()
        rows[0]["h1_status"]="UNAVAILABLE"
        for k in ctx.FEATURES:
            rows[0]["h1_"+k]=""
        rows[0].update(outcome="BLOCKED",outcome_reason="ADX_DATA_UNAVAILABLE",deal="0")
        blocks,_=adx.validate_filter(rows,True)
        self.assertEqual(blocks,{"ADX_DATA_UNAVAILABLE":1})

    def test_wrong_rejection_or_disabled_filter(self):
        _,rows,_,_=fixture()
        rows[0].update(outcome="BLOCKED",outcome_reason="ADX_BELOW_THRESHOLD",deal="0")
        for enabled in (False,True):
            with self.assertRaisesRegex(ValueError,"Unexpected ADX"):
                adx.validate_filter(rows,enabled)

    def test_sell_same_rule_and_no_signal(self):
        _,rows,_,_=fixture()
        rows[0].update(action="SELL",h1_adx14="24",outcome="BLOCKED",
                       outcome_reason="ADX_BELOW_THRESHOLD",deal="0")
        self.assertEqual(adx.validate_filter(rows,True)[0],{"ADX_BELOW_THRESHOLD":1})
        rows[0].update(action="NONE",outcome="NO_SIGNAL",outcome_reason="")
        self.assertEqual(adx.validate_filter(rows,True)[0],{})

    def test_screening_advance_is_not_promotion(self):
        d=adx.decision(passing(),True,True)
        self.assertEqual(d["verdict"],"ADVANCE_TO_FURTHER_RESEARCH")
        self.assertFalse(d["production_accepted"])
        self.assertFalse(d["automatic_promotion"])
        self.assertTrue(all(d["checks"].values()))

    def test_insufficient_real_or_samples(self):
        self.assertEqual(adx.decision(passing(),False,True)["verdict"],"INCONCLUSIVE")
        self.assertEqual(adx.decision(passing(),True,False)["verdict"],"INCONCLUSIVE")
        p=passing()
        p[0][1]["trades"]=14
        self.assertEqual(adx.decision(p,True,True)["verdict"],"INCONCLUSIVE")
        p=passing()
        for _,c in p:
            c["trades"]=19
        self.assertEqual(adx.decision(p,True,True)["verdict"],"INCONCLUSIVE")

    def test_reject_weak_returns_or_drawdown(self):
        for changes in (dict(net_profit=-100),dict(max_equity_drawdown_pct=6),
                        dict(max_equity_drawdown_pct=4),dict(gross_profit=100)):
            p=passing()
            for _,c in p:
                c.update(changes)
            self.assertEqual(adx.decision(p,True,True)["verdict"],"REJECT_ADVANCEMENT")

    def test_undefined_pf_not_accepted(self):
        p=passing()
        for _,c in p:
            c["gross_loss"]=0
        self.assertIsNone(adx.decision(p,True,True)["candidate_gross_profit_factor"])
        self.assertEqual(adx.decision(p,True,True)["verdict"],"REJECT_ADVANCEMENT")


if __name__=="__main__":
    unittest.main()
