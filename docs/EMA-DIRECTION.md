# EMA direction control on gold M15

Development only. Lab 01 found +0.10793 R across 133 retained EMA observations. October availability and November count failed earlier gates. This diagnostic cannot reverse that result. No training, parameter search, unseen evaluation, orders or access to prospective 09A.

Does the sign of the EMA 9/21 crossover add return conditional on its time? Use only the existing 08A-04 XAUUSD_o native August through November 2026 M15 retained EMA paths, including original spread cap, monthly reset, complete two-hour horizon and nonoverlap. Future availability conditions this retrospective sample. Reproduce the pooled count and mean to five decimals. Recompute the opposite direction with the same quote timestamps, side-correct bid/ask, same outward rounding, 2 ATR stop, 2R target and two-hour timeout. Never replace or silently omit unmatched paths.

Primary contrast is mean EMA R minus exact expected R of independent fair direction choices at those same times. Average both potential returns per path, then weight paths equally. No simulation or duplicate sample count. Report reverse, EMA and coin means monthly and pooled, including flat illustrative extra costs 0.05 and 0.10 R beyond spread. These are quote diagnostics, not fills. No attribution to timing or exits and no statistical significance claim.

If data gates fail, a month is empty, the baseline drifts or any opposite cannot be priced, stop as INCONCLUSIVE. Otherwise tag DIRECTION_LEAD_ONLY if pooled contrast is positive, at least three monthly contrasts are positive and pooled EMA after 0.05 R is positive. Else DO_NOT_ADVANCE. Stress is descriptive. No tuning or automatic promotion. Prior evidence gates remain binding. Preserve all outcomes in the data audit artifact.
