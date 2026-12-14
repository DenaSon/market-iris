# MVP-02E-05B — preregistered Pullback observation

Date: 2026-12-14. Base: 839ea793cb4f7b16b73eb82996e356ac82141d09. Discovery: PR #19, docs/MVP-02E-05A.md (commit 63537f9be2e3c0d129d516e30c88e55442bad277). No EA, strategy, risk, account, or live/demo changes.

## Rationale and single hypothesis

05A found +0.1952 ATR two-hour spread-adjusted response among 113 eligible pullback events, but the approximate 95% interval [-0.1615,+0.5775] includes zero, 2024 is negative, and the sample is small. This is a new fixed-protocol event replication, not a trading strategy or a portfolio backtest. The hypothesis is that the exact same three-bar pullback produces positive spread-adjusted two-hour directional response on untouched recorded historical periods, better than the EMA comparator, robust to doubled observed spread charge and across windows. No other patterns are candidates in this test.

## Fixed definition

On chronological closed M15 bars use H and L from exactly the preceding 20 observed bars excluding the current bar. Reconstruct the native range, excluding first 20 rows; any mismatch beyond 1e-8 invalidates evidence. B(t)=+1 if close>=H and close>L, -1 if close<=L and close<H, otherwise 0. Fresh breakout B(t) nonzero and differs from B(t-1), both ranges reconstructed, timestamps contiguous (900s).
Pullback at t: fresh breakout at t-2; t-1 and t contiguous; buy if H(t-2)<=close(t-1)<close(t-2) and close(t)>=high(t-1); sell if L(t-2)>=close(t-1)>close(t-2) and close(t)<=low(t-1). No EMA prerequisite, no other conditions, no parameter selection. EMA action is a separate descriptive comparator. Use only a reconstructed event bar with positive M15 ATR14, READY valid bid/ask and decision at nominal close. For h=8 forward bars require every timestamp contiguous and valid ending quote; no gap interpolation. Buy response=(future bid-entry ask)/entry ATR; sell=(entry bid-future ask)/entry ATR. Raw response=side*(future bid-entry bid)/ATR; double-spread stress=raw-2*(raw-response). No commissions, swap, slippage, trade ordering or stop/target modeled. Bid-only MFE/MAE and h=4,16 results descriptive only.

Use nonoverlapping 2h events as primary: per window and family keep first eligible event chronologically then retain next only if entry >= previous retained end. Report all eligible events separately, never combine them as independent observations. This conservative primary aggregation is fixed now, before independent data; 05A used it as sensitivity. Compare EMA similarly; do not infer independence from separate families.

## Frozen data

Based on documented prior evaluation, walk-forward, gold, ADX, H4 and Breakout plans, 2022–2023 windows have not been evaluated by recorded project research; universal unseen status is not claimed. Selected chronologically for duration and separation, not returns. Broker availability is unknown. Use existing native tester with signal-only EMA9/21 telemetry (execution=0, both research filters off, context on), one case per interval, never open orders. Gold quote bounds and same broker/server. Generated primary comparable with 05A; separate previously observed matched real diagnostic verifies replay only, not independent evidence.

| Window | Start inclusive | End exclusive | Model |
| --- | --- | --- | --- |
| pullback-eval-01 | 2022-01-03 | 2022-04-02 | generated |
| pullback-eval-02 | 2022-04-04 | 2022-07-02 | generated |
| pullback-eval-03 | 2022-07-04 | 2022-10-01 | generated |
| pullback-eval-04 | 2022-10-03 | 2022-12-31 | generated |
| pullback-eval-05 | 2023-01-09 | 2023-04-01 | generated |
| pullback-eval-06 | 2023-04-03 | 2023-07-01 | generated |
| pullback-eval-07 | 2023-07-03 | 2023-09-30 | generated |
| pullback-eval-08 | 2023-10-02 | 2023-12-30 | generated |
| pullback-coverage | 2026-11-02 | 2026-11-28 | generated and real requested |

Ten signal-only native runs. Existing strict native history/quote/cost audits, run-ID, signal counts and no-execution checks; exact locked specs and source revision. Missing history or audit failure blocks technical acceptance; preserve raw logs. No replacement dates after observing results, no fallback as real. Reserve unused 2024 Q4 and other unused data for a separately frozen future native candidate, if justified.

## Frozen screening

Adequacy: all eight primary windows technically valid, >=8 nonoverlapping eligible pullbacks each and >=100 total, >=95% eligible decision bars each, >=85% of detected pullback events with eligible 2h response each, nonempty EMA comparator each, verified actual matched real diagnostic, <=5% undefined bootstrap replicates. Insufficient evidence = INCONCLUSIVE. Technical errors block CI, not a favorable or adverse statistical finding.

Performance: pooled nonoverlapping mean >0 and > pooled EMA mean, mean after double observed spread charge >0, positive primary mean in >=6 of 8 windows, lower bound of two-sided 95% percentile bootstrap >0. Use 10,000 resamples with Python random.Random seed 20261214, stratify by frozen window and sample broker-calendar Monday weeks with replacement including zero-event weeks; combine sum/count and interpolate percentile. Approximate serial-dependence control, not exact inference. Report buys/sells and 1h/4h descriptively, no selection. All pass -> ADVANCE_TO_NATIVE_CANDIDATE_RESEARCH only; adequate but performance fails -> REJECT_ADVANCEMENT. No thresholds changed after data. No production authorization. Full 02F criteria remain unchanged.

## Implementation boundary

Reuse existing native read-only signal telemetry, add narrow single-control study mode and offline analysis/tests. Pullback is dependency-routed through Integration; study-only changes run this workflow, shared runner/policy changes require full technical CI on introduction. No MQL5 changes, no order logic. Native evidence pending. PR #19 remains separate documentation review.
