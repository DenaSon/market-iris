# Testing and evaluation

## Test layers

- Deterministic unit-style tests for strategy rules, signal identity, parameter validation and risk sizing.
- MetaEditor compilation and Strategy Tester integration tests using controlled settings and recorded data provenance.
- Demo-account smoke tests for broker-specific execution, rejection, disconnect and restart behavior.
- Regression checks for duplicate orders, stale data, invalid parameters, excessive spread, minimum lot and uncertain execution.

## Evaluation protocol

Record code commit, strategy/config version, broker, symbol, timeframe, date range, data quality, spread, commission, swap and slippage assumptions. Use chronological development, validation and untouched out-of-sample windows. Avoid look-ahead bias and repeated tuning on the holdout. Compare variants on equivalent data and costs. Forward-demo results are required in addition to historical tests.

Report net P/L after costs, trade count, win rate, profit factor, expectancy, maximum equity drawdown and, where meaningful, risk-adjusted return. Report sample size and limitations; high win rate alone is not evidence of a good system. Thresholds must be agreed before judging results.

## Phase 02 acceptance and experiment discipline

See [MVP-02](MVP-02.md) for the agreed numerical targets and operational evidence. Freeze hypotheses, candidate sets, chronological partitions, costs and scoring rules before evaluation. Compare each addition to the same baseline on matching history and risk settings; keep improvements only when supported by meaningful independent evidence. Do not optimize the final holdout repeatedly; changed protocols require a fresh final interval.

Technical CI validates evidence, completeness and invariants. A negative return is valid research data, not a technical failure. The separate Phase 02 acceptance decision must verify net profitability, drawdown, risk-adjusted return, sample sufficiency, history quality and forward-demo performance before starting Laravel or later platform phases. Unknown or synthetic fallback ticks must not count as verified real history. No extrapolation from generated-tick tests to live execution.

## AI evaluation (future)

AI evaluation is deferred until the non-AI baseline is validated and Phase 02 accepted. Record the exact historical input available at decision time and the structured response, model ID, prompt/config version, latency and cost. MetaTrader WebRequest is not available in Strategy Tester, so use deterministic replay fixtures rather than live API calls during tests. Historical LLM analysis can leak future knowledge even when the prompt contains historical data; use prospective shadow-mode testing to assess actual benefit. Compare the same baseline with and without AI; never treat an uncalibrated AI score as a win probability.

## CI

See [automated verification](CI.md) for the Windows runner/MetaEditor pipeline. Native compilation and assertions have passed in prior phases. See [MVP-01D](MVP-01D.md) for the initial historical integration matrix; each new run must prove its own success. Keep tester logs and reports as artifacts where practical. Do not mark an unexecuted test as passed.
