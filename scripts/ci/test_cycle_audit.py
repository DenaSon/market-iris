import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cycle_audit as ca
import cycle_review as review
import market_structure as ms


def bars(n, start=0):
    return [ms.Bar(start+i*300,100+i,101+i,99+i,100+i) for i in range(n)]


class Fixed:
    def integers(self, limit):
        return 0


class AuditTests(unittest.TestCase):
    def test_prefix_and_gap(self):
        data = bars(80)
        counts, grid = ca.frame(data, Fixed())
        self.assertEqual([x[0] for x in grid],[39,79])
        self.assertEqual(grid[:1], ca.frame(data[:40],Fixed())[1])
        self.assertEqual(counts["common"],59)
        self.assertEqual(counts["short_context"],18)
        self.assertEqual(ca.frame(data[:39]+data[41:],Fixed())[1],[])

    def test_double_positive_counted_once(self):
        g = [(0,"TIGHT_UP","RANGE_HIGH"),(1,"OTHER","RANGE_MID")]
        self.assertEqual(list(ca.choose(g,None)),[(*x,1.0) for x in g])
        self.assertEqual(ca.group(*g[0][1:]),"both")

    def test_shape_uses_only_relative_prices(self):
        a,b = ca.normalized(bars(40),"RANGE_MID")
        self.assertEqual(len(a),40)
        self.assertTrue(all(len(row)==4 and min(row)>=0 and max(row)<=100 for row in a))
        self.assertEqual((a,b),ca.normalized(bars(40,9000),"RANGE_MID"))
        self.assertLess(b[1],100)

    def test_suppression_before_sampling(self):
        days = [dict(day=d,bar_sha256="x",tick_sha256="y") for d in ms.expected_dates()]
        gates = {m:dict(pass_gate=True) for m in ms.MONTHS}
        self.assertEqual(ca.prepare(None,dict(data_gates=gates),days)[0]["status"],"SOURCE_MISMATCH")
        gates[ms.MONTHS[0]]["pass_gate"] = False
        with tempfile.TemporaryDirectory() as tmp:
            ca.write_report(Path(tmp),"fixture",None,dict(data_gates=gates),[])
            self.assertEqual(len(list(Path(tmp).iterdir())),1)
            self.assertEqual(json.loads((Path(tmp)/"cycle-audit.json").read_text())["status"],"DATA_INADEQUATE")
        with self.assertRaises(ValueError):
            ca.source_digest(days[:-1])

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"native adapter dependency")
    def test_design_weights_and_replay(self):
        import numpy as np
        grid = [(i,"OTHER","OTHER") for i in range(51)]+[(51,"TIGHT_DOWN","OTHER")]
        keep = list(ca.choose(grid,np.random.default_rng(42)))
        self.assertEqual(len(keep),26)
        self.assertAlmostEqual(sum(r[3] for r in keep),52)
        self.assertEqual(len({r[0] for r in keep}),26)
        months = {m:bars(300) for m in ms.MONTHS}
        self.assertEqual(ca.sample(months),ca.sample(months))

    def test_published_summary_has_no_key(self):
        with patch.object(ca,"prepare",return_value=({"status":"AWAITING_HUMAN_REVIEW"},[{"bars":"hidden"}])), \
             patch.object(ca,"seal",return_value=b"ciphertext"), \
             tempfile.TemporaryDirectory() as tmp:
            ca.write_report(Path(tmp),"fixture",None,None,None)
            ca.seal.assert_not_called()
            ca.write_report(Path(tmp),"fixture",None,None,None,Path("recipient.crt"))
            self.assertNotIn("hidden",(Path(tmp)/"cycle-audit.json").read_text())
            self.assertEqual((Path(tmp)/"08r01-review.cms").read_bytes(),b"ciphertext")




def example(i):
    m = ms.MONTHS[i%4]
    week = review.week_index(review.date.fromisoformat(m+"-03"))
    label = ("TIGHT_UP","TIGHT_DOWN","RANGE","BO_DOWN")[i//4%4]
    return dict(month=m,week=week,weight=1 if label!="BO_DOWN" else 3,
                tight=label if label.startswith("TIGHT") else "OTHER",
                range="RANGE_LOW" if label=="RANGE" else "OTHER",bars=[[35,55,5,20]]*40,
                bounds=[10,70] if label=="RANGE" else None,
                pair=[label,label],panel=label,human_bounds=[10,70] if label=="RANGE" else None)


class ReviewTests(unittest.TestCase):
    def test_blind_files_and_lock(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)/"review"
            cases = [example(i) for i in range(16)]
            review.create(dict(protocol="08R-01",source=ca.DIGEST,cases=cases),folder)
            maps = review.read(folder/"private.json")["maps"]
            self.assertFalse(set(maps["A"]) & set(maps["B"]))
            for role in maps:
                page = (folder/f"MarketIris-{role}.html").read_text(encoding="utf-8")
                self.assertNotIn("2026-",page)
                self.assertNotIn('"tight":',page)
                self.assertNotIn('"week":',page)
                self.assertNotIn("__PACK__",page)

            def ballot(role,mapping):
                path = Path(root)/role
                choices = []
                for uid,i in mapping.items():
                    label = cases[i]["panel"]
                    if i==0 and role=="B":
                        label = "BROAD_UP"
                    choices.append(dict(id=uid,label=label,bounds=cases[i]["bounds"],
                                        confidence="high",reason="test"))
                review.save(path,dict(role=role,protocol="08R-01",votes=choices))
                return path

            a,b = (ballot(role,maps[role]) for role in ("A","B"))
            review.lock(folder,a,b)
            third = review.read(folder/"locked.json")["third"]
            self.assertEqual(list(third.values()),[0])
            c = ballot("C",third)
            with self.assertRaises(ValueError):
                review.adjudicate(folder,a,b,None)
            actual = review.adjudicate(folder,a,b,c)
            self.assertEqual(actual[0]["panel"],"TIGHT_UP")
            self.assertEqual(actual[8]["human_bounds"],[10,70])
            a.write_bytes(a.read_bytes()+b" ")
            with self.assertRaises(ValueError):
                review.adjudicate(folder,a,b,c)

    def test_reject_incomplete_duplicate_and_invalid(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/"votes.json"
            v = dict(id="one",label="RANGE",bounds=[5,80],reason="fixture",confidence="low")
            for votes in ([],[v,v],[dict(v,bounds=[60,20])],[dict(v,label="unknown")]):
                path.write_text(json.dumps(dict(role="A",protocol="08R-01",votes=votes)))
                with self.assertRaises(ValueError):
                    review.votes(path,"A",{"one":0})

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"native adapter dependency")
    def test_paired_score_and_wrong_direction(self):
        cases = [example(i) for i in range(160)]
        score = review.score(cases)
        self.assertAlmostEqual(score["kappa"],1)
        self.assertEqual(score["tight"]["decision"],"PLAN_VALIDATION_ONLY")
        self.assertEqual(score["range_geometry"]["mean_iou"],1)
        self.assertEqual(score["range"]["confusion"]["OTHER"]["BO_DOWN"],120)
        cases[0]["tight"]="TIGHT_DOWN"
        cases[1]["panel"]="UNSURE"
        tight = review.score(cases)["tight"]
        self.assertAlmostEqual(tight["precision"]["value"],78/79)
        self.assertAlmostEqual(tight["precision"]["pessimistic"],78/80)
        self.assertAlmostEqual(tight["recall"]["value"],78/79)
        self.assertEqual(review.score(cases[:16])["range"]["decision"],"INCONCLUSIVE")
        for r in cases:
            r["pair"]=["RANGE","BO_UP"]
        self.assertEqual(review.score(cases)["range"]["decision"],"REVIEW_RUBRIC")
