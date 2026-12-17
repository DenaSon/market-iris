# Candidate 02 — frozen gold research baseline

On 2026-12-17 we selected this version for validation. Verdict **BODY_LEAD_ONLY**. The eight retrospective checks passed. The 76 simulated trades contribute zero independent trades toward [Phase 02F](MVP-02.md). No orders were sent. Signal-only remains the default.

## Reproduction record

- [PR #49](https://github.com/DenaSon/market-iris/pull/49), head `b1ee07ffa08266c655a3f6ec21a29a86fb54d243`, [original protocol](https://github.com/DenaSon/market-iris/blob/b1ee07ffa08266c655a3f6ec21a29a86fb54d243/docs/EMA-BODY-REPLAY.md), [admission and checks](https://github.com/DenaSon/market-iris/blob/b1ee07ffa08266c655a3f6ec21a29a86fb54d243/scripts/ci/ema_body.py), [signal and stops](https://github.com/DenaSon/market-iris/blob/b1ee07ffa08266c655a3f6ec21a29a86fb54d243/scripts/ci/entry_path.py), [replay](https://github.com/DenaSon/market-iris/blob/b1ee07ffa08266c655a3f6ec21a29a86fb54d243/scripts/ci/ema_replay.py).
- [Native audit](https://github.com/DenaSon/market-iris/actions/runs/50002961692/job/154134014575), [audit artifact](https://github.com/DenaSon/market-iris/actions/runs/50002961692/artifacts/17090964944), recorded CI source `07987930072f4d90d3a0a3bbab5d77063f2f8bf4`. Preserve the figures below when artifacts expire. Broker history and symbol metadata can change.
- August through November 2026 are observed development months used in selection. Replay the all-hours #46 control and Candidate 02 with separate reservations on identical quotes. Record any mismatch before further testing. Keep #47, H1, session filters and 09A separate.

## Fixed rules

1. Use XAUUSD_o, all hours, complete M15 bars. Rebuild signal history monthly, retaining open positions and reservations. Require 107 closes with the last 24 bars consecutive. Buy when EMA9 moves from at or below EMA21 to above it. Sell on the inverse cross.
2. Before reserving a slot, reject a positive-range signal candle if `2 × side × (close − open) ≥ high − low`. Side is +1 for buys and −1 for sells. Compare decimal prices exactly. Equality blocks entry. Opposing bodies and zero ranges pass this check.
3. At bar close take the first quote strictly less than 60 seconds later, including a quote at the close. Skip busy slots, spread above 30 points or invalid levels. Buy at ask, sell at bid. Reserve two hours from scheduled start even after early exit.
4. Stop at twice the arithmetic mean of 14 true ranges. Target twice the rounded stop distance. Round levels outward to tick size. Mark buys at bid and sells at ask. Cap favorable fills at target, retain adverse gaps. Evaluate through the first quote at or after the deadline and close any remaining position there.
5. Start with 100 units. Risk 0.25 units per trade (1R), fixed without compounding. Include quoted spread and deduct 0.05R per trade for the primary scenario. Also report spread alone and 0.10R extra. These are cost assumptions. Measure tick equity drawdown and calendar daily Sharpe annualized by √365.

## Observed results

| Ledger | Extra R | Trades | Net R | Mean R | Profit factor | Win % | Return % | Max DD % | Sharpe |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 0 | 151 | 12.43326 | 0.08234 | 1.25706 | 50.99 | 3.10831 | 1.98601 | 1.91763 |
| Control | 0.05 | 151 | 4.88326 | 0.03234 | 1.09375 | 50.33 | 1.22081 | 2.37906 | 0.77184 |
| Control | 0.10 | 151 | -2.66674 | -0.01766 | 0.95230 | 49.01 | -0.66669 | 3.36897 | -0.38476 |
| Candidate 02 | 0 | 76 | 16.18123 | 0.21291 | 1.80281 | 59.21 | 4.04531 | 1.19463 | 3.89865 |
| Candidate 02 | 0.05 | 76 | 12.38123 | 0.16291 | 1.57041 | 59.21 | 3.09531 | 1.28227 | 3.03560 |
| Candidate 02 | 0.10 | 76 | 8.58123 | 0.11291 | 1.36789 | 56.58 | 2.14531 | 1.44345 | 2.13458 |

| 2026 | Trades | Primary R | Stress R |
| --- | ---: | ---: | ---: |
| August | 14 | 1.10959 | 0.40959 |
| September | 24 | 4.61538 | 3.41538 |
| October | 24 | 0.95150 | -0.24850 |
| November | 14 | 5.70477 | 5.00477 |

Of 187 signals, 102 failed the candle rule and 9 hit reservations. The remaining 36 buys and 40 sells averaged +0.75749R per win and −0.70018R per loss at primary cost. Longest losing streak fell from nine to six. At a hypothetical $5 per R on $2,000, the four-month gain was $61.91. This is a scale illustration only.

The 70 common trades earned 15.37359R. The 81 excluded control trades lost 10.49033R and six new entries lost 2.99236R. No other entries were displaced. Removing the best three leaves +6.52966R. Omitting any one month leaves at least +6.67646R.

## Proposed validation sequence

The audit counted 56 timeouts, 14 stops and six targets. It also recorded 56 exits after deadline and ten quote gaps over 60 seconds. Check gap and deadline behavior first. Late quotes alone cannot establish execution latency.

1. **Entry delay.** On the same development quotes, compare the frozen replay with a preregistered delay to the first eligible quote. Keep the original deadline, entry window and spread rule. Report missed entries, reservation changes, exit mix, net R, profit factor and drawdown.
2. **Spread.** Reset delay to baseline. Widen bid/ask around the same midpoints using a prespecified shock and reapply the cap and exits. Keep signals fixed. The prior flat cost surcharge does not test spread sensitivity. Test commissions and slippage separately.
3. **Independent validation.** Lock unused dates, data provenance, sample size, regime definitions, risk limits and decision rules before reading outcomes. Verify signal and execution parity against the pinned replay. Collect disjoint real ticks prospectively if necessary. Never relabel observed windows or pool overlapping runs.
4. **Forward demo.** Complete 02D execution, protection and restart checks before the performance study. Reconcile signals, fills, costs and rejections over at least eight weeks on demo only. A smoke test contributes no performance evidence.

Before each experiment register its single variable, exact levels, comparison window and pass, fail and stop criteria. Log negative results. Hold on missing evidence or unexplained discrepancies. Any rule change creates a separate candidate with a new evaluation window.

[Phase 02F](MVP-02.md) still requires 6–12 months of verified real ticks, at least 200 completed out-of-sample trades, positive net return, profit factor ≥1.30, Sharpe ≥1, drawdown ≤5% and the full robustness and operational checks. No automatic promotion.
