# MVP-02E-08A — independent trend-onset entry screen

Base 76c3caf2ba555c9c50afeb3cef7711ca151a3e0c. Protocol frozen before calculating 08A outcomes. Evidence: 06B-02 (PR #26, 16790276031), four development native months, 85 retained trend responses +.26242 ATR proxy, 2/4 positive months, sample gate failed. No trend edge established. Test a new independent entry definition, not an EMA filter. Start with a low-cost event screen before touching the native trading engine. Keep all existing defaults, stops, targets and risk unchanged.

## Fixed hypothesis and data

A fresh onset of directional market efficiency (ER20 crossing from <.45 to >=.45) has positive two-hour directional response after observed spread, better than the existing native EMA9/21 signal comparator. Use exactly the 20 observed generated M15 contexts and source SHA256 manifest in 05B-02, eight 2022–23 and twelve 2024–26, never new holdout. Same native real-requested November diagnostic pair from 06B shown separately. No prospective 07B data, December 2026 or unused reserves. Check hashes, run identity/counts, timestamp order, nonoverlapping primary dates, 05A control/baseline closed-price and signal parity, previous-20 range reconstruction. Generated contexts are only screening evidence, not actual tick history.

## Frozen rule and measurement

Use 22 consecutive complete READY M15 rows ending at t (each bar identity matches timestamp, valid OHLC, exactly 900s between opens). ER20(t)=abs(C[t]-C[t-20])/sum(abs(delta close) over last 20 changes); zero path => ER=0. At t, trigger only if ER20(t-1)<.45 and ER20(t)>=.45; buy if C[t]>C[t-20], sell if less. No repeat entries until next crossing; no direction-change, EMA, breakout, pullback, ADX, volatility or time filter. EMA comparator = existing action BUY/SELL on SAME feature-ready universe. Signal detection does not use future price or quotes. Require valid ATR14 (native signal-context M15 ATR), entry and exit READY bid/ask at exact nominal bar close, positive bid/noncrossed ask, and eight consecutive future M15 timestamps. Primary two-hour quote response, buy=(exit bid-entry ask)/ATR; sell=(entry bid-exit ask)/ATR; raw=side*(exit bid-entry bid)/ATR; stress=2*net-raw. Greedy nonoverlap per strategy/window by entry >= previous end. No reuse of observations across overlapping calendar windows. No horizon/parameter sweep. Report per-window, cohort, pooled counts, mean/median, positive shares, stress and uncertainty. Separate diagnostic same definitions, no pooling.

## Advance gate (development screen only)

Both strategies use same feature readiness. >=95% valid base decision bars per window (excluding first 20 rows; retain denominator explicitly); >=85% detected events eligible per window for candidate, >=200 retained pooled, >=100 per cohort, >=8 per window, baseline nonempty each window. If adequately sampled, candidate must have positive mean and beat EMA in each cohort, doubled-spread positive each cohort, >=6/8 and >=9/12 positive windows. Weekly clustered bootstrap stratified by each window including zero-event weeks from first to last observed bar, 10,000 NumPy default_rng(20261215) resamples, shared resampled weeks for candidate/baseline; require one-sided 5th percentile lower bounds >0 for both candidate mean and candidate-minus-baseline mean, <=5% undefined per statistic. Descriptive 95% intervals. No multiplicity claim, no confirmatory inference on reused development data. Inadequacy => INCONCLUSIVE; adequate but failed => DO_NOT_ADVANCE; all pass => further research only (actual native ticks with a separately frozen protocol and existing risk/exit engine). No candidate implementation before evidence; no optimization, profit-factor, portfolio-return or 02F claims from quote responses. Fees beyond spread, execution, stop/target ordering and sizing excluded. If screen fails, do not move automatically to 08B or 08C or tune .45. Record rejection and reassess with new evidence.

## Results — INCONCLUSIVE, no advancement

Protocol frozen at 27fa82f1a99459f567444acf48859d06b2151af8. All five archive SHA-256 values match 05B-02, all 20 requested primary windows are disjoint, summary and count run IDs and BUY/SELL/NONE counts agree; baseline/control signal, quote and M15 parity checked for twelve windows. Exact Decimal prior-range reconstruction and ER thresholds. 90,873 source rows; 89,452 base-valid rows of 90,473 after the initial 20 rows per window (98.8715%; minimum window 98.7860%). 69,974 bars meet stricter 22-contiguous-READY-bar feature condition. No new native runs, all development data. Bootstrap windows sorted by requested start; Monday–Sunday week indices based on tester server-time epochs, from first through last observed bars; 10,000 shared cluster draws.

| Rule | Detected | Eligible | Retained | Mean ATR | Median ATR | Positive share | Double spread |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Trend onset | 1975 | 1713 | 1303 | .048964 | -.097322 | 47.51% | .027340 |
| EMA | 3090 | 2803 | 2034 | -.102549 | -.138753 | 46.66% | -.126079 |

Mean raw before spread: .070588 vs -.079019. Nonoverlap is per strategy, not independence between strategies.

| Cohort | Trend n / mean / stress | EMA n / mean | Positive trend windows |
| --- | --- | --- | --- |
| 2022–23 | 674 / .100757 / .081159 | 1073 / -.147746 | 4/8 |
| 2024–26 | 629 / -.006535 / -.030330 | 961 / -.052084 | 7/12 |

Pooled improvement +.151513 ATR relative to negative EMA; this is not positive expectancy proof. 95% trend mean interval [-.087923,.182109], one-sided 5th percentile -.066725. Difference 95% interval [-.021695,.324380], one-sided 5th percentile +.003726. All bootstrap replicates defined. As the eligibility gate failed, these are descriptive diagnostics and no formal advance decision is allowed.

| Window | Detected/eligible (availability) | Trend n/mean | EMA n/mean |
| --- | --- | --- | --- |
| pullback-eval-01 | 123/104 (84.6%) | 79/+.33599 | 135/+.10715 |
| pullback-eval-02 | 125/116 (92.8%) | 87/-.07087 | 124/+.08808 |
| pullback-eval-03 | 116/99 (85.3%) | 80/-.15818 | 138/-.23970 |
| pullback-eval-04 | 117/93 (79.5%) | 73/-.01529 | 136/-.44980 |
| pullback-eval-05 | 126/105 (83.3%) | 79/+.48717 | 134/-.11570 |
| pullback-eval-06 | 147/135 (91.8%) | 101/+.03754 | 136/+.07801 |
| pullback-eval-07 | 132/111 (84.1%) | 88/-.06766 | 147/-.41643 |
| pullback-eval-08 | 131/115 (87.8%) | 87/+.28711 | 123/-.19153 |
| breakout-eval-01 | 146/137 (93.8%) | 97/+.08824 | 123/+.18910 |
| breakout-eval-02 | 126/113 (89.7%) | 76/+.10373 | 120/+.18579 |
| breakout-eval-03 | 122/105 (86.1%) | 83/-.44875 | 129/-.35961 |
| wf-forward-01 | 40/35 (87.5%) | 27/-.40238 | 39/-.31390 |
| wf-forward-02 | 42/38 (90.5%) | 28/-.29881 | 42/+.08542 |
| wf-final | 49/46 (93.9%) | 35/+.23099 | 34/-.40861 |
| regime-eval-01 | 69/59 (85.5%) | 45/-.40456 | 76/+.16190 |
| adx-eval-01 | 65/56 (86.2%) | 47/-.36964 | 78/-.05382 |
| regime-eval-02 | 67/54 (80.6%) | 43/+.42818 | 87/-.11698 |
| adx-eval-02 | 66/55 (83.3%) | 41/+.57224 | 78/-.16862 |
| regime-eval-03 | 95/79 (83.2%) | 62/+.23906 | 83/-.08790 |
| adx-eval-03 | 71/58 (81.7%) | 45/+.14939 | 72/-.05766 |

| Frozen screen | Result |
| --- | --- |
| Base decision bars >=95% each | pass |
| Candidate eligible >=85% each | fail (8/20 below cutoff; min 79.49%) |
| Sample sizes, EMA availability, bootstrap defined | pass |
| Positive both cohorts | fail |
| Better than EMA both cohorts | pass |
| Positive doubled-spread both cohorts | fail |
| >=6/8 and >=9/12 positive windows | fail |
| Both one-sided lower bounds positive | fail |

### Prior matched diagnostic, not independent

Artifact 16768413631 previously verified real diagnostic, November 2–28 2026 exclusive. Both models 1,811 bars, 1,391 feature-ready; generated 51 detected, 45 eligible, 37 retained, -.323685 ATR; real 51 detected, 44 eligible, 36 retained, -.327084 ATR. 35 common retained timestamp+side events. EMA 30 retained / +.787081 in each model on this stricter feature universe. The native diagnostic is not full direct native history, and must not be pooled. This also illustrates that the earlier positive conditional response in already-trending bars does not imply a positive fresh-trend-onset entry.

## Decision and reproduction

INCONCLUSIVE because event availability fails. Even descriptively the candidate fails positivity in newer windows, spread stress, consistency and lower-bound checks. Do not implement or tune this rule; do not proceed automatically to breakout/pullback conditioned on it. A better result than an unprofitable comparator is not an edge. No account returns, profit factor, drawdown or final validation claims. Keep 07B collection unchanged and reserve its outcomes. Review other genuinely distinct predeclared trend hypotheses separately only if supported by evidence; no threshold sweep on these data.

Standalone reproducibility script: scripts/research/trend_onset.py (Python 3.12/NumPy, no engine dependencies or broker calls). Download the five exact source artifacts into a local directory with filenames github-actions-artifact-<id>.zip, then run `python scripts/research/trend_onset.py PATH_TO_ARCHIVES --output result.json` without optimization flags. Full per-event JSON stays local. Two local executions (second after CLI parameterization) produced byte-identical result SHA-256 9b0856a9650385dea46af713645210afa3dbb9882e1a378cf67f30b444d829f2. Script SHA-256 971d9f1ddf8bdd6a3bc9190d094f05571102de4d271b8749dbda75e6a89e9fc2. No live trading, production strategy or risk changes.
