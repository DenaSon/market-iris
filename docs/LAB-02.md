# Lab 02 — compiled M15 decision comparison

This offline check compares the [signal engine](MVP-01B.md) and stop geometry with the [quote-path study](MVP-02E-08A-03.md). It exercises the existing compiled functions in the native test script. No broker connection, quotes from the future collection window, order requests or changes to trading defaults.

## Fixed inputs

Two deterministic synthetic blocks of 320 bars each use separate timestamps, 107-bar windows and no shared warmup. Integer prices are divided by 100. Open equals close. The synthetic quote has bid equal to close and ask 15 points higher. Tick size and point are 0.01, with two digits and zero minimum distance. Fixed defaults are EMA 9/21, simple ATR14, SL at 2 ATR and TP at twice the rounded risk distance.

The script checks SHA-256 for each input block, prepares a fresh CSV and rejects stale output. The independently compiled MQL5 evaluator reads the same oldest-first bars and exports its actual decisions. Python checks the input again and requires exactly 428 ordered decisions with matching block, index, candle time and direction. Frozen crossover indices also catch common drift. No next-bar data enters a decision.

## Coverage and limitations

- 405 shared evaluations check both EMAs, ATR and entry/SL/TP within 1e-8 absolute price units. Inactive decisions must have zero levels.
- The second block omits one 15-minute interval. The reference lab excludes 23 evaluations because it requires the latest 24 bars to be contiguous. The native signal function accepts strictly increasing timestamps. Track those rows separately, including the native-only sell at local index 185. Do not count them as matched indicators or as executed trades. Actual execution has additional freshness and risk controls.
- The explicit eligibility difference remains visible even on technical success. No synthetic evidence counts as held-out returns. A separate market-data and execution validation is still required by [Phase 02](MVP-02.md). No change to 09A or its locked scorer.

## Verification

Run the offline comparator fixtures with Python 3.12:

```sh
python3 -B -m unittest discover -s scripts/ci -p 'test_signal_parity.py' -v
```

The Python fixtures simulate the output format. Only the Windows verification job runs the compiled evaluator. Its mql5-verification artifact contains signal-parity.json after a successful comparison. The original 112 native assertions remain mandatory. Manual tests without the fixture CSV keep the original standalone behavior.
