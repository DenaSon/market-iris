# Candidate 02 — entry latency sensitivity

Precommit before results. The [frozen version](https://github.com/DenaSon/market-iris/blob/ff5f3fb292a66ea7c1d31dce986276651356da28/docs/EMA-BODY-FREEZE.md) had 56 timeouts and ten gaps over 60 seconds during trades. Those gaps do not measure order latency. Does the retrospective advantage survive delayed entry?

Use only the observed August–November 2026 XAUUSD_o quotes. No fitting, independent sample, session change, new cost model, 09A access or orders. Keep every [body replay](EMA-BODY-REPLAY.md) rule. Rebuild reservations separately for each delay. First reproduce #49 at zero delay (76 trades, +12.38123R primary, PF 1.57041, DD 1.28227%, Sharpe 3.03560 and monthly results).

- Start the clock at the first observed quote at or after scheduled close. Use the first tick at or after that quote plus 100, 250, 500, 1000 or 2000 ms. These are hypothetical scenarios. Assess all five together without selecting a winner.
- Keep the original exclusive 60-second cutoff and two-hour deadline from scheduled close. Apply spread and stop checks once at the selected quote. No retries. Keep marking existing positions on every tick.
- Separate initial wait, imposed delay, extra wait for a tick and late exits. Report missed opportunities, reservations, entry turnover, exit mix, spread-only, primary and stress results and monthly splits. Match trades by scheduled start. Keep individual events private.
- INCONCLUSIVE on failed baseline, inconsistent signal inventory, unfinished paths, fewer than 50 trades or eight per month in any arm, undefined primary or stress PF or Sharpe, or incomplete evidence. Stop for accounting mismatches.
- Require every arm to retain positive primary and stress net R, primary PF ≥1.30, Sharpe ≥1, tick drawdown ≤5% and at least three positive primary months. Report DELAY_SCREEN_PASS only if all pass. Otherwise report DELAY_SCREEN_FAIL and review before advancing. Record sensitivity even if all pass.

This is a simulation of waiting for quotes. There are no measured fills, queue times or independent observations across scenarios. Phase 02F remains open.
