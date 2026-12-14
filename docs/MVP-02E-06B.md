# MVP-02E-06B — reversal-family discovery protocol

Date: 2026-12-14. Base: 3f4a018ebe5e93639afdd620cc027c1aae9ef977. Scope: offline event study only, frozen before computing the new outcomes. Stop external Dukascopy qualification at SOURCE_CANDIDATE_IDENTIFIED (PR #24); use LiteFinance only. Four full months of native quote-minute coverage (August–November 2026) are available, not six. No change to 02F gates; no strategy, execution, risk, account, CI or broker configuration change.

## Evidence and population

Prior trend-continuation and pullback work did not establish a stable edge; 05A failed-breakout mean +0.0467 ATR (overlapping observations) suggests a weak reversal lead, not proof. Use the same 20 previously observed, nonoverlapping generated contexts and archive hashes in docs/MVP-02E-05B-02.md (12 05A windows/8 05B windows); 05A baseline context, paired signal-only used for equality check, 05B signal-only context. Check exact hashes, native run IDs, counts, actions, closed-bar availability, prior-20 high/low reconstruction, timestamp chronology, no calendar overlap. The eight 2022–23 and twelve 2024–26 windows are two descriptive development cohorts, not new independent OOS tests. The already observed matched generated/real 2026-11-02 to 2026-11-28 diagnostic from artifact 16768413631 is reported separately, never pooled, never counted twice. Direct native tick coverage from 06A is quality metadata, not event samples. A positive screen only authorizes another research proposal on the fully covered native tick months, not 06D. No prospective dates or 2024 Q4 reserve exposed.

## Fixed definitions

Use M15 closed bars t, H/L = extrema of preceding 20 observed closed bars (not t), native EMA20 and ATR14, all available as-of t close. Exclude first 20 bars per window and ambiguous both-edge events. Each family is evaluated independently; shared events are not independent samples and no combined filter is studied.

1. Failed breakout: exact 05A definition. B(t)=+1 if close >= H and close > L; -1 if close <= L and close < H; otherwise zero. Fresh break at t-1 if B nonzero, differs from previous B, previous range reconstructed, adjacent time 900s. t adjacent to t-1 and closes strictly inside the ORIGINAL range H/L of t-1; direction opposite the break.
2. Range-edge rejection: prior 20 close efficiency = abs(last-first)/sum(abs(consecutive close differences)), <=0.25 (zero denominator excluded); use only previous closed bars, no optimization. On t, low <= L and high < H and L < close <= midpoint => buy; high >= H and low > L and midpoint <= close < H => sell. No simultaneous edge touch; H>L required. Range is a mechanical proxy, not a full discretionary trading range.
3. Mean reversion: z(t)=(close-EMA20)/ATR14; first threshold crossing z(t)>=2 and z(t-1)<2 => sell; z(t)<=-2 and z(t-1)>-2 => buy. Both ATR positive, t-1 adjacent and prior range reconstructed; no later confirmation or trend filter. No parameter tuning.
4. EMA baseline: native BUY/SELL action on the same eligible bar universe. No selection by direction or calendar.

## Measurement and screen

Use 05B response methodology: entry/exit at nominal M15 close decision with READY positive bid/noncrossed ask and positive ATR, h=8 (2h), all forward timestamps 900s apart; buy=(future bid-entry ask)/entry ATR, sell=(entry bid-future ask)/entry ATR; raw side*(future bid-entry bid)/ATR; doubled-spread=raw-2*(raw-net). 1h/4h only descriptive separate horizons, no exit choice. For every family and window remove overlapping primary outcomes greedily by entry >= previous retained end. Retain all eligible events for availability check. Report counts, mean/median, positive share, bid-only MFE/MAE, both cohort means, per-window means, doubled-spread stress, EMA comparator. No commissions, swap, slippage, stop/target ordering, sizing or portfolio returns. These are responses, not trades.

Screen each family separately: >=200 pooled retained events, >=100 in each cohort, >=8 each window; >=95% valid bars per window and >=85% eligible events per window; EMA nonempty each window. If adequate, require positive mean and better than EMA in EACH cohort, positive double-spread mean in EACH cohort, >=6/8 and >=9/12 positive windows respectively. Require pooled one-sided weekly-cluster bootstrap lower bound at 0.05/3 >0 (Bonferroni across the three family screens, 10,000 resamples, fixed seed 20261214; sample all calendar Monday–Sunday weeks per fixed window with replacement including zero-event weeks, sum counts/responses, <=5% undefined). Report descriptive 95% two-sided interval too; observed-data inference is approximate and does not repair earlier selection. Do not rank/select a family if none passes; inadequate sample is inconclusive, adequate but failed checks = do not advance. Real diagnostic is descriptive only, no promotion. Preserve thresholds regardless of results.

## Status

Protocol frozen at commit fb28b3e658bfea24e96f1c12a08fd2fd25e6e5c8 before computing outcomes. Results below. No new hypothesis is authorized for deployment. If no family passes, report all failed screens and stop rather than optimize these thresholds. Real-tick follow-up requires a separate protocol and a credible lead; independent prospective validation remains reserved.

## Results — exploratory, all three DO_NOT_ADVANCE

Source archives match the exact SHA-256 manifest in 05B-02. 20 unique primary runs, 22 including the diagnostic, nonoverlapping primary dates. 90,873 M15 bars (46,791 older and 44,082 newer), 89,851 eligible decision bars (98.8753%; minimum window 98.7901%), 978 time discontinuities. Native counts/actions/run identity, nominal closed-bar conditions and prior-20 high/low reconstruction verified, with 05A baseline/control M15 and quote parity. No new native runs. Diagnostic report in 16768413631 explicitly confirms verified_real_diagnostic=true. Bootstrap: NumPy default_rng(20261214) reset per family, chronological windows, all intersecting Monday–Sunday weeks, per-window resampling of weeks with replacement, linear percentile quantiles; all 10,000 draws defined. Three-family one-sided lower bound is the 1.6667th percentile. Do not equate this observed-data screen with confirmatory inference.

| Family | Detected | Eligible 2h | Retained | Mean ATR | Median ATR | Positive share | Double spread | Bid MFE | Bid MAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Failed breakout | 2044 | 1933 | 1660 | .056518 | .011534 | 50.12% | .026658 | 1.8272 | 1.7560 |
| Range-edge rejection | 4683 | 4470 | 2731 | -.071416 | -.021408 | 49.25% | -.105847 | 1.8070 | 1.9220 |
| Mean reversion | 4002 | 3727 | 2729 | .023065 | .132100 | 52.55% | -.007357 | 1.9620 | 1.9604 |
| EMA comparator | 4118 | 3830 | 2783 | -.095486 | -.105587 | 47.65% | -.128926 | 1.7788 | 1.8072 |

Counts are family-specific; do not sum them as independent observations. Native signal-context ATR14 normalization; quote-to-quote response only. No account returns.

| Family | 2022–23 n / mean / stress | 2024–26 n / mean / stress | Positive windows older / newer | 95% interval | Adjusted lower |
| --- | --- | --- | --- | --- | ---: |
| Failed breakout | 850 / .095092 / .067649 | 810 / .016040 / -.016359 | 5/8; 6/12 | [-.056503,.166442] | -.064790 |
| Range-edge rejection | 1464 / -.001341 / -.035752 | 1267 / -.152386 / -.186841 | 4/8; 3/12 | [-.160409,.018104] | -.166739 |
| Mean reversion | 1418 / .055353 / .026333 | 1311 / -.011859 / -.043797 | 5/8; 8/12 | [-.068125,.117518] | -.075611 |
| EMA | 1442 / -.153883 / -.185942 | 1341 / -.032690 / -.067614 | 1/8; 6/12 | [-.178793,-.014824] | N/A (baseline) |

Raw pooled mean before spread: failed .086379, range -.036984, mean .053487, EMA -.062046 ATR. Minimum eligible-event fractions 90.91%, 91.16%, 88.89%, respectively; minimum retained window counts 29,48,55. All adequacy checks pass.

| Frozen check | Failed | Range | Mean |
| --- | --- | --- | --- |
| Sample, bars, eligible events, EMA, bootstrap | pass | pass | pass |
| Positive both cohorts | pass | fail | fail |
| Better than EMA both cohorts | pass | fail | pass |
| Positive double spread both cohorts | fail | fail | fail |
| Positive >=6/8 and >=9/12 | fail | fail | fail |
| Adjusted lower >0 | fail | fail | fail |
| Decision | DO_NOT_ADVANCE | DO_NOT_ADVANCE | DO_NOT_ADVANCE |

### Window-level retained n / mean ATR

| Window | Bars | Failed | Range | Mean | EMA |
| --- | ---: | --- | --- | --- | --- |
| pullback-eval-01 | 5959 | 128/.0830 | 185/.0437 | 180/.1077 | 186/-.0313 |
| pullback-eval-02 | 5859 | 116/.0932 | 191/-.2068 | 167/.1067 | 164/.0377 |
| pullback-eval-03 | 5946 | 109/.3891 | 187/.1083 | 188/.1049 | 182/-.1294 |
| pullback-eval-04 | 5860 | 105/-.0489 | 191/-.0536 | 168/.1431 | 179/-.2912 |
| pullback-eval-05 | 5499 | 98/.1341 | 178/.2947 | 177/.1067 | 183/-.1820 |
| pullback-eval-06 | 5859 | 98/.6457 | 168/-.2042 | 191/-.0131 | 189/-.1361 |
| pullback-eval-07 | 5951 | 111/-.1284 | 191/-.0460 | 170/-.0368 | 188/-.3115 |
| pullback-eval-08 | 5858 | 85/-.4711 | 173/.0583 | 177/-.0711 | 171/-.1695 |
| breakout-eval-01 | 5405 | 102/.1850 | 149/-.1356 | 164/.0750 | 174/-.0069 |
| breakout-eval-02 | 5454 | 117/-.1512 | 152/-.4129 | 175/.1072 | 159/-.0998 |
| breakout-eval-03 | 5505 | 103/.1854 | 149/-.1047 | 179/-.1178 | 175/-.3301 |
| wf-forward-01 | 1824 | 29/-.2748 | 56/-.2380 | 57/.0555 | 52/-.0217 |
| wf-forward-02 | 1828 | 29/-.4468 | 57/-.2432 | 55/-.1339 | 56/.0059 |
| wf-final | 1839 | 30/-.4736 | 48/-.3419 | 64/.2053 | 48/-.6157 |
| regime-eval-01 | 3542 | 61/.3447 | 102/-.3052 | 100/.0185 | 108/.2739 |
| adx-eval-01 | 3657 | 54/.1673 | 107/.0429 | 77/.0276 | 108/.1039 |
| regime-eval-02 | 3587 | 66/-.1094 | 113/-.2530 | 96/-.3111 | 119/.0827 |
| adx-eval-02 | 3653 | 75/.1218 | 106/.2577 | 103/.0286 | 107/.0493 |
| regime-eval-03 | 4123 | 67/-.3288 | 111/-.2808 | 129/-.4193 | 121/.0861 |
| adx-eval-03 | 3665 | 77/.2325 | 117/.0691 | 112/.3801 | 114/-.0437 |

### Secondary horizons (all eligible, overlapping; not paired)

| Family | 1h n / mean | 2h n / mean | 4h n / mean |
| --- | --- | --- | --- |
| Failed | 1981/-.006173 | 1933/.076949 | 1838/-.068738 |
| Range | 4577/-.071646 | 4470/-.060847 | 4259/-.079767 |
| Mean | 3886/-.004873 | 3727/.049833 | 3453/.015362 |
| EMA | 3965/-.081178 | 3830/-.085866 | 3563/-.075498 |

Different populations; not independent samples or an exit-timing test. No horizon selected.

### Matched previously observed real-requested diagnostic

November 2–28 2026 (exclusive end), 1811 bars each, 1792 generated / 1773 real valid decision bars. Prior native real diagnostic verified in 05B. Same calendar, not independent samples, not all four months of direct tick coverage, not an OOS confirmation. Retained events and response:

| Family | Generated n / mean | Real n / mean | Common retained timestamp+side |
| --- | --- | --- | ---: |
| Failed | 30/-.105828 | 30/-.213608 | 29 |
| Range | 47/-.837065 | 47/-.837115 | 47 |
| Mean | 66/-.702838 | 66/-.686017 | 64 |
| EMA | 44/.934934 | 43/.892332 | 43 |

The recent observed interval shows reversal responses negative while EMA response positive; historical EMA response negative. This is a descriptive indication of regime dependence, not causal proof or a filter. Do not change 05B verdict or promote reversal rules. No candidate for 06C/06D. Do not tune the rejected thresholds or turn the best mean into a strategy. A possible next research proposal, only with approval: characterize pre-entry market-state distributions and conditional movement on the four fully covered native tick months, without selecting trading rules or examining the prospective reserve. Reassess feasibility after that evidence; if no coherent lead, stop strategy development and collect prospective data. No financial validation or 02F gate relaxation.

## Reproduction

The source archives and hashes above, explicit fixed definitions, response equations, per-window counts and results permit independent reproduction. The offline implementation used Decimal for closed-bar definitions and quote responses (prior range tolerance 1e-8), Python float for aggregated ATR statistics, NumPy for weekly cluster resampling. Exact archive hashes checked before reading; sort studies by requested start; for each family select event direction from the specified rule at t, then record 4/8/16-bar response only when both endpoint quotes and the entire forward timestamp path satisfy the protocol; greedily retain 8-bar events per window. For 05A use baseline and verify control M15, timing, action, signal ID and quote columns exactly; exclude all other candidates. For 05B signal-only verify no execution, trades or deals. Source archives have limited retention; this documentation does not store raw broker data. No code, CI or strategy changes.
