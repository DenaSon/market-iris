# MVP-02C — controlled walk-forward research

## Frozen protocol

The previous January–March 2025 observations and December 2026 coverage diagnostic are excluded from selection. Use EUR/USD M15, generated ticks, no execution delay, independent simulated USD 10,000 deposits and unchanged risk/EA settings.

| Fold | Training (inclusive / exclusive) | Forward evaluation (inclusive / exclusive) |
| --- | --- | --- |
| 01 | 2025-04-07 / 2025-05-31 | 2025-06-02 / 2025-06-28 |
| 02 | 2025-07-07 / 2025-08-30 | 2025-09-01 / 2025-09-27 |
| Final | Both training windows only | 2025-10-06 / 2025-11-01 |

Four fixed EMA pairs: 7/18, 9/21, 12/26, 15/35. Each training interval runs all four plus signal-only control. A candidate qualifies only with at least 20 trades, positive native net P/L, and equity drawdown at most 5% in each applicable training interval. Rank eligible candidates by highest training net P/L, then lower worst drawdown, then smaller fast and slow EMA periods. Final selection uses both training windows only. No qualifying candidate means a locked signal-only selection, not a CI failure. These thresholds are research defaults, not live risk limits or promised returns.

## Evidence and isolation

Run training before forward/final testing. Write immutable-by-protocol selection-lock.json with source commit, plan, training evidence SHA-256 hashes, candidate rankings and exact evaluation specs. No forward outcomes are read by selection. Each forward/final window runs the locked selected configuration, fixed EMA 9/21 baseline and no-trade control. The report recomputes the lock and validates native costs, settings, complete history, unique run IDs and environment. Negative evaluation results remain valid, with no automated promotion. Nineteen native research simulations (10 training, 9 evaluation), in addition to the prior 24-run cost matrix. Seventeen new deterministic tests, 144 total software checks.

## Outputs and limits

Preserve training and evaluation specs, selection lock, native HTML/CSV, deal-cost evidence and walkforward.json/.csv/.md. Compare net P/L, trade count, drawdown and commissions with the fixed baseline. Do not combine independent windows into a continuous equity curve. Dates and eligibility were predeclared for engineering research, not certified untouched data. Generated ticks and no-delay fills limit inference; the older real-tick history gap and licensed snapshot remain unresolved. Do not retune against the reserved final interval; a changed protocol needs new evaluation data.

All jobs, including walkforward, must pass before merge. No real-money release, no change to strategy defaults or risk. MVP-02D still requires dedicated forward-demo smoke for actual fills, protective stops, restart/persistence and disconnect behavior. Future evaluation needs more market regimes and verified real-tick data.
