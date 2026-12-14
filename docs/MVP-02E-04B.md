# MVP-02E-04A/B — Breakout V1

Date: 2026-12-14. Base: 7e7b568c4954f17e8ba924160a891bec33b519ed. Research only, not financial acceptance.

## Discovery

Reconstructed 535 completed EMA9/21 M15 gold baseline positions from nine non-overlapping generated evaluation windows in prior research (artifacts 16757373093, 16757397845, 16757247967). Total net -675.58 USD; 147 positions with signal candle closing at/through the previous 20-bar high (buy) or low (sell) had net +802.58, after-cost PF about 1.24, mean +5.46. Outside: 388 positions, -1478.16, mean -3.81. Breakout group positive in 7/9 windows; buys 88/+677.07 and sells 59/+125.51. This exploratory comparison is post-hoc, after inspecting multiple entry features. It does not show native candidate profitability: skipping positions can change exposure, risk and subsequent eligibility. Source windows are observed, never use as new holdouts. No independent proof of a Brooks strategy; this is a single explicit price-action rule.

## Frozen hypothesis and implementation

EMA9/21 crossover AND the same closed M15 signal candle close >= highest high of exactly the preceding 20 bars for buy, <= lowest low for sell. Inclusive equality as in discovery; exclude the signal bar and forming bar. Same serialized decision-time M15 context as existing research, fail closed when unavailable. No ADX/H4 filters, no delayed confirmation, no candle body/strength criterion, no optimization. New input defaults off, permitted only in non-optimization tester with valid run ID, active execution and research context; M15 EMA9/21 ATR14, mutually exclusive with ADX. Baseline execution, signal, risk and stop policy unchanged. No demo/live activation.

## Frozen native test

Reserve broker server dates before evaluation. Review of the documented evaluation, walk-forward, gold, ADX and H4 plans shows these 2024 primary intervals have not been used in recorded project research; not a claim of universally unseen data. Dates selected for calendar separation and sample length, not profit. Availability is not yet verified.

| Window | Start inclusive | End exclusive | Model |
| --- | --- | --- | --- |
| breakout-eval-01 | 2024-01-08 | 2024-03-30 | generated |
| breakout-eval-02 | 2024-04-08 | 2024-06-29 | generated |
| breakout-eval-03 | 2024-07-08 | 2024-09-28 | generated |
| breakout-coverage | 2026-11-02 | 2026-11-28 | generated and real requested |

Each matrix: signal-only, baseline, breakout20. 15 native cases; three primary matrices and two matched diagnostic matrices. The recent diagnostic interval was already observed in gold research and is strictly a technical replay, not independent evidence. USD 10k independent deposits, M15, 1:100, risk 0.5%, daily gross loss ceiling 2%, max 0.1 lots, ATR14 stop multiplier 2, reward 2, existing instrument quote/deviation bounds and no delay. Retain all native audits, raw context, filter echo, actual history evidence. Raw signals and M15 features must match; verify gate outcomes and position costs; unresolved order outcomes block technical validation. No fallback is presented as actual real replay. If data unavailable, classify evidence incomplete, do not change dates or optimize against these windows.

## Screening

Adequacy: >=15 candidate positions each window, >=60 pooled, baseline exercised each window; verified matched real replay and both active cases traded in diagnostic. Missing sample or real evidence -> INCONCLUSIVE. Valid primary evidence with positive net and expectancy, improvement versus baseline net, after-cost position PF >=1.30, equity DD <=5% in every window and worst no higher than baseline, and positive/improved net in the same >=2/3 windows -> ADVANCE_TO_FURTHER_RESEARCH. Otherwise REJECT_ADVANCEMENT. Use audited position net for pooled PF and expectancy, independent deposits not compounded; report both directions separately. No automatic promotion. Phase 02F still requires independent OOS trades, real tick history, stress, sensitivity and prospective demo. Retire failed hypothesis without retuning. Native validation and verdict pending.
