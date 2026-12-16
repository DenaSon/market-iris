import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import paired_exits as p


def study(count, barrier=.11, horizon=.02, missing=0):
    row = dict(outcome="TIMEOUT", barrier_r=barrier, horizon_r=horizon,
               difference_r=barrier-horizon, spread_r=.01, mfe_r=1., mae_r=.5)
    def sample(n, gaps):
        return dict(retained=[row]*n, detected=n+gaps, path_available=n, admissible=n,
                    spread_blocked=0, stops_blocked=0)
    return dict(families=dict(ema=sample(count, missing), pullback=sample(0, 0)))


def valid():
    return {"2026-12": study(16), "2027-01": study(31), "2027-02": study(13)}


class PairedTests(unittest.TestCase):
    def test_calendar_and_no_early_reads(self):
        self.assertEqual(len(p.DAYS), 55)
        self.assertEqual(p.DAYS[0], p.batch.START+timedelta(days=1))
        self.assertEqual(p.DAYS[-1], p.batch.END-timedelta(days=1))
        with patch.object(p, "datetime") as clock, patch.object(p, "api") as api:
            clock.now.return_value = p.UNSEAL-timedelta(seconds=1)
            with self.assertRaisesRegex(ValueError, "sealed"):
                p.run()
            api.assert_not_called()

    def test_duplicate_and_wrong_workflow(self):
        with patch.object(p, "api", return_value={"total_count": 2}):
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                p.locate(p.DAYS[0])
        with patch.object(p, "api", return_value=dict(path="other")):
            with self.assertRaisesRegex(ValueError, "collection run"):
                p.producing_attempt(p.DAYS[0], {"run_id":"1"}, "1")

    def test_original_attempt_survives_skipped_rerun(self):
        day = p.DAYS[0]
        run = dict(path=".github/workflows/prospective-daily.yml", id=5, head_sha="a"*40,
                   head_branch="master", event="schedule", conclusion="success",
                   repository=dict(full_name=p.REPO), run_attempt=1)
        item = dict(id=12, expired=False, name=f"marketiris-native-{day}",
                    workflow_run=dict(run, run_attempt=2))
        with patch.object(p, "api", side_effect=[dict(total_count=1, artifacts=[item]), run]) as api:
            source = p.locate(day)
            self.assertEqual(p.producing_attempt(day, source, "1"), "1")
            api.assert_called_with("runs/5/attempts/1")
        for changed in (dict(conclusion="failure"), dict(run_attempt=2), dict(head_sha="b"*40)):
            with patch.object(p, "api", return_value=dict(run, **changed)), self.assertRaises(ValueError):
                p.producing_attempt(day, source, "1")

    def test_allowance_weighting_and_nonpromotion(self):
        studies = valid()
        studies["2027-02"] = study(13, .21)
        report = p.compare(studies, [])
        self.assertEqual(report["status"], "RESEARCH_LEAD_ONLY")
        self.assertFalse(report["actual_trades"] or report["automatic_promotion"])
        pooled = report["pooled"]
        expected = .11 + .1*13/60
        self.assertAlmostEqual(pooled["mean_barrier_r"], expected)
        self.assertAlmostEqual(pooled["allowance_scenarios"][0]["barrier_r"], expected-.05)
        self.assertAlmostEqual(pooled["allowance_scenarios"][1]["horizon_r"], -.08)
        self.assertAlmostEqual(pooled["delta_if_only_barriers_cost_extra_005r"], expected-.07)
        self.assertAlmostEqual(report["excluding_month"]["2027-02"]["mean_difference_r"], .09)
        json.dumps(report, allow_nan=False)

    def test_reject_concentration_and_allowance_failure(self):
        for studies in ({"2026-12": study(16, 1.), "2027-01": study(31, .01),
                         "2027-02": study(13, .01)}, {k: study(30, .05) for k in valid()}):
            self.assertEqual(p.compare(studies, [])["status"], "DO_NOT_ADVANCE")

    def test_inadequate_evidence(self):
        for jan, empty in ((study(0), []), (study(30), []), (study(31, missing=6), []),
                           (study(31), list(p.DAYS[:12]))):
            studies = valid()
            studies["2027-01"] = jan
            report = p.compare(studies, empty)
            self.assertEqual(report["status"], "INCONCLUSIVE")
            self.assertIsNone(report["checks"])

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "native arrays")
    def test_real_archive_format_and_tamper(self):
        import numpy as np
        day = p.DAYS[0]
        start, close = p.audit.day_bounds(day)
        t = int(start.timestamp())
        rates = np.array([(t, 100., 100., 100., 100.)],
                         dtype=[("time","i8"),("open","f8"),("high","f8"),("low","f8"),("close","f8")])
        ticks = np.array([(t*1000, 100., 100.1)],
                         dtype=[("time_msc","i8"),("bid","f8"),("ask","f8")])
        row = p.audit.describe_day(day, rates, ticks, point=.01)
        source = dict(artifact=12, run_id="5", run_attempt="1", source_commit="a"*40)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"batch"
            p.batch.publish(root, day, rates, ticks, row, close+timedelta(hours=5),
                            "a"*40, .01, False, "5", "1")
            def pack():
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w") as archive:
                    for f in root.iterdir():
                        archive.write(f, f.name)
                return buf.getvalue()
            attempt = patch.object(p, "producing_attempt", return_value="1")
            attempt.start()
            self.addCleanup(attempt.stop)
            with patch.object(p, "api", return_value=pack()):
                self.assertEqual(len(p.load_day(day, source)[0]), 1)
                with self.assertRaisesRegex(ValueError, "manifest"):
                    p.load_day(day, dict(source, run_id="4"))
            row["bars"] = 2
            path = root/"manifest.json"
            original = path.read_text()
            path.write_text(json.dumps(dict(json.loads(original), audit=row)))
            with patch.object(p, "api", return_value=pack()), self.assertRaisesRegex(ValueError, "re-audit"):
                p.load_day(day, source)
            path.write_text(original)
            (root/"native.npz").write_bytes(b"bad")
            with patch.object(p, "api", return_value=pack()), self.assertRaisesRegex(ValueError, "digest"):
                p.load_day(day, source)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "native arrays")
    def test_final_empty_calendar_never_passes(self):
        import numpy as np
        arrays = (np.array([], dtype="i8"), np.array([]), np.array([]))
        with patch.object(p, "datetime") as clock, patch.object(p, "locate",
                side_effect=lambda d: dict(artifact=d.toordinal())), patch.object(
                    p, "load_day", return_value=([], arrays, "mock")):
            clock.now.return_value = p.UNSEAL
            result = p.run()
            self.assertEqual(result["status"], "INCONCLUSIVE")
            self.assertEqual(len(result["empty_unverified"]), 55)
            self.assertEqual(len(result["inventory"]), 55)
            json.dumps(result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
