import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cycle_audit as ca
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
             patch.object(Path,"is_file",return_value=True), tempfile.TemporaryDirectory() as tmp:
            ca.write_report(Path(tmp),"fixture",None,None,None)
            self.assertNotIn("hidden",(Path(tmp)/"cycle-audit.json").read_text())
            self.assertEqual((Path(tmp)/"08r01-review.cms").read_bytes(),b"ciphertext")
