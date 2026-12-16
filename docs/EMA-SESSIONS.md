# Entry session attribution on gold M15

Frozen before the session split. [Side attribution](EMA-SIDES.md) found positive totals on both sides, but pooled quote PF of 1.16402 after a hypothetical .05 R cost and only 1.02095 after .10 R. Does the London and New York overlap have higher mean R than the remaining entries under the same rules?

## Calendar and comparison

Reuse only the 133 retained XAUUSD_o EMA 9/21 quote paths from August through November 2026 in #44. No training, changes to signals, spread checks, barriers, nonoverlap, two-hour timeout or prospective 09A. Classify by first entry quote timestamp on the MT5 API UTC clock, never by exit or outcome. These are research windows, not exchange opening hours. Use half-open intervals. London and New York each run 08:00 to 17:00 local. London is 07–16 UTC before October 25 and 08–17 after the change. New York is 12–21 UTC before November 1 and 13–22 after the change. The overlap is its own bucket. Assign remaining London and New York entries first, then Tokyo 09–18 local (00–09 UTC), then other hours. Every path counts exactly once. No inference about broker clock alignment beyond the API timestamps.

Primary contrast is overlap mean minus non-overlap mean after spread plus .05 R per observation. Stop as INCONCLUSIVE on #44 gate failure, missing or unordered timestamps, changed sample or a group below 20 paths overall or 3 per month in the two-group contrast. Otherwise label OVERLAP_LEAD_ONLY only if the overlap mean is positive, the contrast is positive pooled and in at least three months, and remains positive omitting any month. Otherwise DO_NOT_ADVANCE. This descriptive rule does not establish significance.

## Diagnostics

Report monthly and pooled counts, sums, means, win rates, PF and loss runs by bucket. Include spread only, .05 and .10 R scenarios. Show pooled results omitting a single bucket at a time under all scenarios and monthly primary totals after omission. Do not combine exclusions, search hourly boundaries, backfill trades, or select a filter. A PF above 1.30 here is exploratory. The same paths are reused and conditioned on future availability. October coverage and November sample limitations remain. No account returns, promotion, raw timestamp exports or trades.
