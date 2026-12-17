# Candidate 01 — robustness and shadow readiness

Protocol fixed before computing alternatives. [Replay](EMA-REPLAY.md) on the already observed August–November 2026 dates retained 40 trades, 7.04009 R, PF 1.42729, drawdown 1.34189% at .05 R beyond spread. Stress PF 1.28840 missed 1.30. All results remain development evidence. No fit, ranking, promotion, order submission, or access to forward study 09A.

## Primary question

Can the frozen overlap rule tolerate one second of entry latency? Keep #46 bars, schedule, first minute expiry, stop and target, two-hour reservation, observed exits and continuous risk accounting. Substitute only the first quote at least 1000 ms after the first eligible-time quote (not before candle close). A late quote is missed. Check spread and stops on the delayed quote. Existing positions continue on every tick. This approximates delayed observation, not broker fill latency.

Require #46 lead and reproduction to five decimals of count, total R, PF and drawdown, valid data, complete positions, defined primary PF and at least 30 trades per required perturbation. Otherwise INCONCLUSIVE. Primary delay screen requires PF >= 1.30, positive sum in at least three months, max DD <= 5% at .05 R, positive sum at .10 R. Failure is DO_NOT_ADVANCE. No thresholds changed after inspection.

## Separate fragility checks

All start from #46, never stack changes. Report N, PF, mean, sum, DD, positive months and stress sum. Also test 5 s delay, 1.5 times bid/ask spread (bid fixed, ask widened throughout, round up to symbol tick), overlap boundaries both shifted by -15 and +15 minutes, and EMA 8/21, 10/21, 9/20, 9/22. Require positive .05 R sum and DD <= 5% for each. Report -60, +60, +120, +180 minute window shifts separately as clock diagnostics only, not alternative windows to select. Use the original UTC date's DST schedule. No broker clock inferred.

At .05 R subtract the best one and best three trades separately without refilling, and omit each entry month separately. Require every residual total positive. If primary passes but a required fragility test fails, flag FRAGILE. Otherwise SHADOW_LEAD_ONLY. No automatic enablement.

Estimate uncertainty from daily marked equity changes grouped by Monday–Sunday UTC calendar week including partial weeks and zeros. Resample paired weekly totals of overlap and all hours together with replacement, 10,000 draws of the original week count, NumPy PCG64 seed 4601. Report 2.5 and 97.5 percentiles and nonpositive share for overlap total and difference in total R. Descriptive only, selection and serial dependence limit interpretation. No inference of future success probability.

## Demo preparation

Start with read-only shadow observation only after reconciling server timestamps with an independent UTC clock, verifying symbol, spread, session boundaries, closed-bar parity, quote delay and sizing. Record every eligible and blocked signal, simulated exits, observed costs and gap diagnostics. Never reuse historical dates as fresh evidence. A separate forward plan must freeze dates, thresholds, logging, stop conditions and demo authorization before any order. Keep the independent Phase 02F gates.
