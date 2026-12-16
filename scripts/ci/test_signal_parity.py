import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import signal_parity as parity


def simulated_output(blocks):
    # Test the comparator only. Actual native evidence comes from the Windows job.
    return [[b, i, t, action, *(values or (0.,)*6)]
            for b, bars in enumerate(blocks) for i,t,action,values in parity.reference(bars,b)]


class SignalParityTests(unittest.TestCase):
    def setUp(self):
        self.blocks = [parity.fixture(0), parity.fixture(1)]
        self.rows = simulated_output(self.blocks)

    def test_comparison_population(self):
        report = parity.compare(self.blocks, self.rows)
        self.assertEqual(report["blocks"], [
            dict(buy=6, sell=5, none=203, excluded_gap=0, native_cross_in_gap=0),
            dict(buy=3, sell=3, none=185, excluded_gap=23, native_cross_in_gap=1)])
        self.assertFalse(report["full_execution_parity_proven"])
        self.assertFalse(report["actual_trades"])

    def test_tampering_and_overlap(self):
        self.blocks[1][10] = self.blocks[1][9]
        with self.assertRaisesRegex(ValueError, "Changed fixture"):
            parity.compare(self.blocks, self.rows)
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            parity.compare(self.blocks[::-1], self.rows)

    def test_wrong_side_indicators_and_stops(self):
        for col in range(10):
            with self.subTest(column=col):
                rows = [r[:] for r in self.rows]
                rows[4][col] += 1
                with self.assertRaises(ValueError):
                    parity.compare(self.blocks, rows)

    def test_order_and_completeness(self):
        for rows in (self.rows[:-1], self.rows+[self.rows[-1]], self.rows[1:], self.rows[::-1]):
            with self.assertRaises(ValueError):
                parity.compare(self.blocks, rows)

    def test_nonfinite_and_gap_cross(self):
        self.rows[0][4] = "NaN"
        with self.assertRaisesRegex(ValueError, "Invalid native metric"):
            parity.compare(self.blocks, self.rows)
        self.rows = simulated_output(self.blocks)
        row = next(r for r in self.rows if r[:2] == [1,185])
        row[3] = 0
        with self.assertRaisesRegex(ValueError, "action mismatch"):
            parity.compare(self.blocks, self.rows)

    def test_fresh_csv_roundtrip_and_stale_output(self):
        with tempfile.TemporaryDirectory() as path:
            folder = Path(path)
            report = folder/"result.json"
            with patch("sys.argv", ["parity","prepare",path]):
                parity.main()
            with (folder/parity.OUTPUT).open("w", newline="", encoding="ascii") as f:
                csv.writer(f).writerows(self.rows)
            with patch("sys.argv", ["parity","check",path,"--report",str(report)]):
                parity.main()
            self.assertEqual(json.loads(report.read_text())["eligibility"], "DIFFERS_ON_GAPS")
            with patch("sys.argv", ["parity","prepare",path]), self.assertRaisesRegex(ValueError, "Stale"):
                parity.main()
