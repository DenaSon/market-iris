# Testing and evaluation

## Test layers

- Deterministic unit-style tests for strategy rules, signal identity, parameter validation and risk sizing.
- MetaEditor compilation and Strategy Tester integration tests using controlled settings and recorded data provenance.
- Demo-account smoke tests for broker-specific execution, rejection, disconnect and restart behavior.
- Regression checks for duplicate orders, stale data, invalid parameters, excessive spread, minimum lot and uncertain execution.

## Evaluation protocol

Record code commit, strategy/config version, broker, symbol, timeframe, date range, data quality, spread, commission, swap and slippage assumptions. Use chronological development, validation and untouched out-of-sample windows. Avoid look-ahead bias and repeated tuning on the holdout. Compare variants on equivalent data and costs. Forward-demo results are required in addition to historical tests.

Report net P/L after costs, trade count, win rate, profit factor, expectancy, maximum equity drawdown and, where meaningful, risk-adjusted return. Report sample size and limitations; high win rate alone is not evidence of a good system. Thresholds must be agreed before judging results.

## AI evaluation (future)

Record the exact historical input available at decision time and the structured response, model ID, prompt/config version, latency and cost. MetaTrader WebRequest is not available in Strategy Tester, so use deterministic replay fixtures rather than live API calls during tests. Historical LLM analysis can leak future knowledge even when the prompt contains historical data; use prospective shadow-mode testing to assess actual benefit. Compare the same baseline with and without AI; never treat an uncalibrated AI score as a win probability.

## CI

See [automated verification](CI.md) for the Windows runner/MetaEditor pipeline. Native compilation and assertions have passed in prior phases. See [MVP-01D](MVP-01D.md) for the initial historical integration matrix; each new run must prove its own success. Keep tester logs and reports as artifacts where practical. Do not mark an unexecuted test as passed.
