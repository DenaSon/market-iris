# MVP-02E-03C — H4 market-regime diagnosis and observational protocol

Date: 2026-12-14. Base: 5a4aff188668ae1e8ea34cc412abb98eeb66bf0a (PR #14 merged). This is a research-only increment. No changes to the EMA 9/21 M15 strategy, execution or risk settings. ADX25 stays off. No filter, regime selector, or live/demo authorization.

## Evidence and reconstruction

Sources: gold research run [49269621197](https://github.com/DenaSon/market-iris/actions/runs/49269621197), artifact 16742741396, loss reconstruction 16742701528; ADX research run [49275520078](https://github.com/DenaSon/market-iris/actions/runs/49275520078), artifact 16745815175. The latter reports REJECT_ADVANCEMENT (sample and real diagnostic pass; positive net, improved aggregate net, PF, positive windows and drawdown ceiling fail).

Reconstructed the unchanged baseline only. For each accepted run directory under runs/XAUUSD/{model}/{window}/baseline (and ema-9-21 in the two training windows), parse semicolon-separated audit-deals.csv and signal-context.csv. Exclude balance rows (position=0); verify one entry and one exit per position, identical entry/exit position sets, and a one-to-one mapping between entry ticket and CONFIRMED context deal. Verify action matches entry type. Sum profit+commission+swap+fee across each position, without subtracting spread/slippage twice. Verify the H4 snapshot is READY and h4_bar+14400 <= decision_time. All 553 reconstructed positions passed these linkage and H4 timing checks; this is not a new independent full native audit. Exclude retry directories, selected candidates and ADX25 cases. No context or financial results from future bars used for feature construction.

| Cohort | Trades | Net USD |
| --- | ---: | ---: |
| 03A training (two windows) | 162 | 842.96 |
| 03A generated evaluation (three windows) | 104 | -284.98 |
| 03B generated evaluation (three windows) | 199 | -538.14 |
| 03A generated diagnostic | 34 | 221.37 |
| 03A real diagnostic | 34 | 213.32 |
| 03B generated diagnostic | 10 | -63.85 |
| 03B real diagnostic | 10 | -64.94 |

Primary exploratory cohort: 303 generated evaluation positions across six nonoverlapping calendar windows; all already observed, not independent validation of a new hypothesis. Training and matched real/generated diagnostics are reported separately. Independent accounts are not a compounded equity curve; trades within windows may be dependent.

## H4 direction and strength

Direction = sign of closed H4 close relative to finite-window EMA20 with matching EMA slope; neutral if inconsistent or equal; unavailable if missing. All 303 evaluation positions had a directional classification, none neutral or missing. Aligned means entry side equals direction.

| Group | Trades | Wins | Net USD | Mean USD | PF |
| --- | ---: | ---: | ---: | ---: | ---: |
| Aligned | 93 | 30 | -216.70 | -2.33 | 0.908 |
| Counter | 210 | 68 | -606.42 | -2.89 | 0.886 |

| Window | Aligned n | Aligned mean | Counter n | Counter mean |
| --- | ---: | ---: | ---: | ---: |
| wf-forward-01 | 13 | -5.95 | 30 | -5.10 |
| wf-forward-02 | 6 | 58.71 | 20 | -25.57 |
| wf-final | 13 | 16.40 | 22 | -4.95 |
| adx-eval-01 | 21 | 4.59 | 33 | 6.13 |
| adx-eval-02 | 21 | -20.31 | 54 | -4.97 |
| adx-eval-03 | 19 | -19.72 | 51 | 4.56 |

Aligned mean outperformed in only 2/6 windows. Within H4 ADX >=25, aligned mean reversed from +23.91 (19 trades, 03A) to -20.05 (33, 03B). DI-based alignment also reversed across cohorts. In both historical training windows, aligned underperformed counter. Do not advance H4 direction or combined H4 direction/strength as a filter.

## Exploratory price-location evidence

Inspect normalized distance D = abs(h4_close - h4_ema20) / h4_atr14, using the existing closed snapshot and existing simple ATR14 (not a different indicator). Fixed exploratory descriptive bands <0.5, [0.5,1.5), >=1.5. This is post-hoc exploration, not a threshold search or independent evidence. Also inspected H4 ADX buckets, relative H4 ATR and H1/H4 agreement; no other confirmatory hypothesis is selected. Proximity to the average may represent noise or consolidation; very extended price may represent late entry. These interpretations are unproven.

| Distance | Trades | Wins | Net USD | Mean USD | PF |
| --- | ---: | ---: | ---: | ---: | ---: |
| Near | 89 | 23 | -912.18 | -10.25 | 0.641 |
| Middle | 117 | 44 | 261.03 | 2.23 | 1.096 |
| Far | 97 | 31 | -171.97 | -1.77 | 0.929 |

Outside middle: 186 trades, -1084.15 USD, mean -5.83. Middle beats outside in 5/6 windows and has positive net in 4/6.

| Window | Middle n | Middle net USD | Middle mean minus outside mean USD |
| --- | ---: | ---: | ---: |
| wf-forward-01 | 17 | -164.70 | -7.17 |
| wf-forward-02 | 5 | 99.09 | 32.11 |
| wf-final | 9 | 193.45 | 24.92 |
| adx-eval-01 | 24 | 153.89 | 1.58 |
| adx-eval-02 | 28 | -119.86 | 7.95 |
| adx-eval-03 | 34 | 99.16 | 9.62 |

Middle net: 03A +127.84 (31), 03B +133.19 (86); buy +102.69 (68), sell +158.34 (49). Historical training is contrary evidence: near +120.22 (36), middle +18.31 (72), far +704.43 (54). Real diagnostics: middle +81.75 (10) in 03A, -10.65 (6) in 03B. These diagnostics are short and model pairs are not independent. Middle PF 1.096 is below 1.30 and is not evidence that a filtered strategy would be profitable. Other positions might become executable after filtering.

## Proposed frozen follow-up: observational validation only

Primary hypothesis: the unchanged baseline's completed positions with 0.5 <= D < 1.5 have positive after-cost expectancy and greater expectancy than positions outside the band in new chronological windows. No H4 direction/ADX condition, no threshold optimization, no changes to signal acceptance. Treat missing/invalid snapshot or nonpositive ATR as unavailable, never as outside. A failed hypothesis is recorded and retired without retuning on the same data.

Reserve these broker-server intervals (inclusive start/exclusive end) before any new runs, subject to owner acceptance. They avoid the documented evaluation, walk-forward, instrument-comparison, gold and ADX date intervals. They are unused by recorded MarketIris research, not guaranteed universally unseen; source revision and specs must be locked before first run.

| Window | From | To | Primary model |
| --- | --- | --- | --- |
| regime-eval-01 | 2025-11-03 | 2025-12-27 | generated |
| regime-eval-02 | 2026-03-02 | 2026-04-25 | generated |
| regime-eval-03 | 2026-06-29 | 2026-08-29 | generated |

Use one signal-only and one active unchanged EMA 9/21 case per window with context enabled and ADX filter disabled. USD 10,000 independent deposits, M15, 1:100, risk ceiling 0.5%, daily gross loss ceiling 2%, max 0.1 lots, ATR14 stop multiplier 2, reward 2, existing gold quote/deviation bounds and no delay. Retain all raw signals, terminal outcomes, cost audit, native history, and context linkage; validate raw signal parity across matched cases. Attempt matched actual real-tick replay when supported; report verified replay separately, never count fallback as real or pool model pairs as independent. Generated data cannot satisfy final real-tick acceptance.

Prespecified screening proposal:
- Adequate data: all three primary matrices technically valid; at least 15 positions in each of middle and outside per window and at least 60 in each pooled; H4 feature availability >=99% of confirmed entries per window. Otherwise INCONCLUSIVE. Report missing values and reasons.
- Middle pooled expectancy strictly positive; pooled middle-minus-outside expectancy difference strictly positive; lower bound of a two-sided 95% within-window calendar-week cluster bootstrap interval for that difference >0 (10,000 replicates, fixed seed 20261214, resample weeks with replacement separately within each window, combine positions; report undefined replicates and classify >5% undefined as INCONCLUSIVE). Weeks grouped by broker-server entry timestamp; uncertainty remains approximate given serial dependence and few windows.
- Middle positive and better than outside in at least 2/3 windows (both conditions in the same windows). Report buy/sell separately and by window, PF, counts, costs, and net. No subgroup-based rule changes. No equity drawdown calculation from retrospectively retained trades.
- If adequate and every performance criterion passes, ADVANCE_TO_FURTHER_RESEARCH only: preregister a separately matched native single-filter experiment on different reserved dates. Otherwise REJECT_ADVANCEMENT; do not optimize band endpoints. Any later candidate still faces the separate 03B-style screening and all MVP-02F requirements, including PF >=1.30, maximum equity drawdown <=5%, independent real ticks and prospective demo.

## Decision and scope

H4 direction/strength filter is not justified. Normalized price location is the one proposed observation for fresh testing, not approved for implementation as a trading rule. This document records post-hoc evidence and a proposed preregistration only. The new windows have not been run, uncertainty on independent evidence has not been measured, and no new strategy has been validated. No EA, risk, execution, or CI runner changes in this increment.

## Implementation follow-up

Owner approved the observational follow-up. The fixed primary six generated runs are evaluated and reported before the six matched real-requested diagnostic runs. Both retain native evidence; failure of a real-history attempt does not erase the primary report and is a technical blocker, not evidence of actual replay. The runner enables context only for the existing tester, never the ADX filter. The Python report locks the three dates and policy, validates matched signal/H4 parity and native costs, and groups completed baseline positions. Calendar weeks with zero entries are included in the cluster bootstrap. Real results are diagnostic, never part of the primary decision. No EA or risk changes; native validation and research verdict remain pending CI.

## Technical incident and fixed-protocol replay

The first primary generated run set (workflow 49282380841, artifact 16748737915) was invalid: in regime-eval-02 the native order returned market-closed 10018 and the unresolved-intent safety ledger blocked 139 subsequent signals. Do not treat the incomplete run as a trading verdict. The independently validated and merged execution fix (PR #16, master merge 40e6de4177045fdb12606b1bf1fe9d02afb7ac3a) resolves only definitive no-execution market-closed responses while consuming the signal bar; uncertain responses still lock execution. CI-03 (PR #17, master merge 55399509334865edc6c75d5486204ae973158edf) is incorporated. Replay the exact original fixed windows, model cases, parameters, hypothesis, bootstrap seed and acceptance checks on the corrected source. The interrupted run has already exposed these intervals to the project; describe them as preregistered replay, not newly unseen data or independent extra samples. No tuning or rule promotion. H4 is now a dependency-routed reusable workflow required by Integration when selected. The shared runner and routing changes require comprehensive technical validation for this PR. No changes to the report's rejection of unresolved orders. Actual results remain pending.
