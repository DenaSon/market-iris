# Trade attribution on Candidate 01 all-hours replay

Freeze before splitting. The #46 all-hours ledger has 151 closes, +4.88326 R and PF 1.09375 at .05 R beyond spread, turning negative at .10 R. The overlap clock is uncertain. Explain this all-hours result using August–November 2026 observed XAUUSD_o quotes, without session labels, strategy modifications, training, new entries or prospective data. R is initial stop risk. No causal claims or automatic promotion.

Primary question: did most net losing trades reach +0.50 R on a tradable exit quote before closing? Count net losses with peak >= .50 R, >= 1 R and never above zero, charging .05 R to every mark. If strictly over half reach .50 R flag an exit-retention question, otherwise flag early adverse movement for research. Report gross loss shares, not recoverable profit. Peak and trough include entry and capped exit and stop at the actual simulated close. Attribute aggregate returns to stop, target and timeout, wins/losses and side. Include .10 R cost sensitivity.

Independently compare these frozen single features as descriptive diagnostics. Use only the last 107 observed closed M15 bars at the crossover with the existing continuity rule. Orient by intended trade sign. Compare each group to its complement, report means for winners and losers, N, total and mean R, win fraction, PF, monthly and stress outcomes. No combinations or threshold optimization.

* Fast and slow EMA one-bar change divided by ATR14, each aligned (>0) versus other.
* Signed close distance from EMA21 in ATR units, >=.5 versus nearer or behind.
* Prior price directionality: absolute close displacement over 20 steps divided by sum of absolute changes, >=.30 versus less (flat is zero). A trend proxy only.
* Signal body: signed close minus open divided by range, >=.50 versus weaker (zero range is zero).
* Relative volatility: ATR14 divided by mean of previous 50 ATR14 readings, >=1 versus lower.
* H1 direction: last 24 observed full clock hours within the month ending no later than signal close, four complete M15 bars per hour. Require latest completed hour present. EMA9 minus EMA21 aligned (>0) versus other. Missing or undefined features form an explicit unknown group.

Flag a contrast for follow-up only when each known group has >=30 overall and >=5 each month, the same group has higher mean in >=3 months and pooled at both costs. These multiple comparisons reuse one sample. Stop as INCONCLUSIVE on failed native audit, missing trace, nonfinite path, missing signal context or drift from #46 counts, total or PF. Report aggregates only, no order calls, raw prices, individual signals or trade exports.
