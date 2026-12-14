# MVP-02A — frozen historical evaluation

## Scope

Build on successful MVP-01D run 17 without changing EA, risk parameters or broker authentication. Use the same EUR/USD instrument resolved from the account, M15, $10,000 independent simulated balances, 1:100 leverage, generated ticks and no execution delay.

| Window | From (inclusive) | To (exclusive) | Role |
| --- | --- | --- | --- |
| development | 2025-01-06 | 2025-02-01 | Previously observed baseline |
| holdout-01 | 2025-02-03 | 2025-03-01 | Predeclared historical holdout |
| holdout-02 | 2025-03-03 | 2025-03-29 | Predeclared historical holdout |

The dates are engineering defaults chosen to extend the previously tested interval. They are non-overlapping and not certified unseen data. Three frozen scenarios per window: signal-only EMA 9/21, execution EMA 9/21, execution EMA 12/26. No optimization, no selection based on holdout, no real money. All scenarios are independent simulations, not a continuous portfolio.

## Acceptance

- 68 existing native assertions, 10 journal tests, 13 symbol resolver tests and 11 evaluation report tests.
- All nine actual native tester runs: fresh CSV and HTML, verified configuration, sufficient tick/date coverage and comparable history within each window; control never trades and execution paths have completed trades.
- Cross-window report records commit, exact parameters, environment, dates, trade counts, returns, profit factors and equity drawdown. CSV, JSON, Markdown and raw artifacts preserved. No automatic strategy promotion or performance threshold.
- Technical pass is not investment readiness. Negative returns remain valid measurements.

## Later increments

MVP-02B: deal-level commission/swap/fee accounting, spread/slippage and real-tick quality audit; provenance and a reproducible snapshot where licensed. MVP-02C: predeclared parameter sensitivity and walk-forward selection using training data only, reserving a new untouched final evaluation interval. MVP-02D: dedicated forward-demo smoke including fills, stops, ledger restart and disconnect. Complete phase 02 only after those acceptance gates. No live trading authorization.
