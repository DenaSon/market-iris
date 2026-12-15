import unittest
from price_structure import signals


class SwingTests(unittest.TestCase):
    def setUp(self):
        self.highs = [10,11,14,12,11,10,12,13,16,14,13,12,14,15,18,16,15,14,15,16,17,15,14,12,14,15,16,15]
        self.lows = [8,9,10,9,7,5,8,10,11,10,9,7,10,12,13,12,11,9,11,12,13,11,9,6,9,10,11,10]
        self.ts = [i*900 for i in range(len(self.highs))]
        self.ready = [True]*len(self.ts)

    def evaluate(self):
        return signals(self.ts,self.ready,self.highs,self.lows)

    def test_confirmation_and_prefix_causality(self):
        result = self.evaluate()
        self.assertEqual(result[14],(1,0))  # first availability, not an entry
        self.assertEqual(result[21],(1,0))  # high at 20 not yet confirmed
        self.assertEqual(result[22],(0,0))
        self.assertEqual(result[24],(0,0))  # low at 23 not yet confirmed
        self.assertEqual(result[25],(-1,-1))
        self.assertEqual(result[26],(-1,0))
        for n in range(len(result)+1):
            self.assertEqual(signals(self.ts[:n],self.ready[:n],self.highs[:n],self.lows[:n]),result[:n])

    def test_reset(self):
        self.ready[21] = False
        self.assertEqual(self.evaluate()[21:],[None]*7)
        self.ready[21] = True
        self.ts[21:] = [t+900 for t in self.ts[21:]]
        self.assertEqual(self.evaluate()[21:],[None]*7)

    def test_tied_and_ambiguous_pivot(self):
        self.highs[20] = self.highs[19]
        self.assertEqual(self.evaluate()[22],(1,0))
        self.highs[20] = 17
        self.lows[20] = 8  # strict outside pivot: ignore both
        self.assertEqual(self.evaluate()[22],(1,0))


if __name__ == '__main__':
    unittest.main()
