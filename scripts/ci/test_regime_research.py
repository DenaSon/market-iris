import unittest
from unittest.mock import patch
import regime_research as regime


def context(close, atr="10", status="READY"):
    return dict(h4_status=status,h4_close=str(close),h4_ema20="100",h4_atr14=atr)


def windows(middle, outside, n=24):
    result=[]
    for _,start,_ in regime.WINDOWS:
        timestamp=regime.wf.date(start).strftime("%Y-%m-%d %H:%M:%S")
        result.append([dict(group=g,net_usd=net,server_entry=timestamp)
                       for g,net in (("middle",middle),("outside",outside)) for _ in range(n)])
    return result


class RegimeTests(unittest.TestCase):
    def test_exact_band(self):
        for close, expected in [(104.99,"outside"),(105,"middle"),(95,"middle"),
                                (114.99,"middle"),(115,"outside"),(85,"outside")]:
            self.assertEqual(regime.classify(context(close))[0],expected)

    def test_unavailable(self):
        self.assertEqual(regime.classify(context(105,"0")),("unavailable",None))
        self.assertEqual(regime.classify(context("", "", "UNAVAILABLE")),("unavailable",None))

    def test_specs(self):
        instrument=dict(symbol="XAUUSD_o",properties=dict(point=0.01))
        specs=regime.specs(instrument)
        self.assertEqual(len(specs),6)
        for spec in specs:
            self.assertEqual(spec["scenarios"],[regime.wf.CONTROL,regime.wf.BASELINE])

    def test_decisions(self):
        with patch.object(regime,"bootstrap",return_value=dict(lower=1,upper=3,undefined=0,replicates=10000)):
            self.assertEqual(regime.decision(windows(2,-1))["verdict"],"ADVANCE_TO_FURTHER_RESEARCH")
            self.assertEqual(regime.decision(windows(-2,-3))["verdict"],"REJECT_ADVANCEMENT")
            self.assertEqual(regime.decision(windows(2,-1,10))["verdict"],"INCONCLUSIVE")

    def test_missing_data(self):
        data=windows(2,-1)
        data[0].append(dict(group="unavailable",net_usd=100))
        self.assertEqual(regime.decision(data)["verdict"],"INCONCLUSIVE")

    def test_bootstrap(self):
        data=windows(2,-1)
        # All calendar weeks represented to avoid excessive undefined samples.
        for rows,(_,start,_) in zip(data,regime.WINDOWS):
            for i,r in enumerate(rows):
                r["server_entry"]=(regime.wf.date(start)+regime.timedelta(days=(i%8)*7)).strftime("%Y-%m-%d %H:%M:%S")
        result=regime.bootstrap(data)
        self.assertEqual(result["lower"],3)
        self.assertEqual(result["upper"],3)
        self.assertEqual(result["undefined"],0)

    def test_undefined_bootstrap(self):
        with patch.object(regime,"bootstrap",return_value=dict(lower=1,upper=3,undefined=501,replicates=10000)):
            self.assertEqual(regime.decision(windows(2,-1))["verdict"],"INCONCLUSIVE")

    def test_nonpositive_ci(self):
        with patch.object(regime,"bootstrap",return_value=dict(lower=0,upper=3,undefined=0,replicates=10000)):
            self.assertEqual(regime.decision(windows(2,-1))["verdict"],"REJECT_ADVANCEMENT")


if __name__=="__main__":
    unittest.main()
