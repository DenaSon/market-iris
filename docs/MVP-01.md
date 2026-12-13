# MVP-01 — Standalone trading core

## Objective

Build a minimal Expert Advisor that can generate traceable signals and safely exercise the execution pipeline on a demo account. Establish a clean boundary for future strategies and integrations.

## Delivery increments

- [MVP-01A](MVP-01A.md): non-trading foundation.
- [MVP-01B](MVP-01B.md): market data, experimental strategy and signals.
- [MVP-01C](MVP-01C.md): risk and opt-in demo execution.
- [MVP-01D](MVP-01D.md): integration tests and initial backtest.

## In scope

- MQL5 Expert Advisor and modular includes.
- One selected symbol, one timeframe and one deterministic strategy.
- Closed-bar evaluation and duplicate-signal prevention.
- Configurable signal-only and demo execution modes; default to signal-only.
- Parameter validation, fixed or risk-based position sizing as agreed, protective stops, spread checks, exposure and daily loss limits.
- Maximum one EA-owned position per symbol in the initial version.
- Broker return-code handling, uncertain-order reconciliation and restart recovery.
- Structured event logs with timestamp, signal ID, strategy/config version and decision reason.
- MetaEditor compilation, Strategy Tester compatibility and sample presets without secrets.

## Not in scope

Laravel, Telegram, web UI, live OpenAI requests, MCP, machine learning, multi-strategy portfolio logic, real-money execution and automatic strategy optimization.

## Pending decisions

The strategy, symbol, timeframe, broker, account mode, numeric risk settings and evaluation thresholds are not finalized. A simple EMA/ATR trend strategy on EURUSD M15 may be considered as a test fixture, not an approved profitable strategy. No trading logic should be implemented around unapproved assumptions without documenting them.

## Acceptance criteria

1. Source compiles in MetaEditor without errors; warnings are reviewed.
2. Invalid or missing settings prevent new entries. Signal-only mode never submits orders.
3. Demo execution rejects real accounts; tester execution remains available for simulated orders.
4. A repeated event or restart does not create duplicate orders; ambiguous submissions are reconciled before retry.
5. Missing data, stale signals, excessive spread, failed risk checks or unsupported broker settings reject new orders and emit reason codes.
6. Position sizing respects lot step, margin, protective stop and configured risk; if minimum lot exceeds permitted risk, reject rather than increase exposure.
7. Existing EA-owned positions are safely identified; risk limits and broker-side stops are not silently removed on disconnect or restart.
8. Reproducible tester run and a demo smoke test are documented with actual outcomes. No claim of profitability follows from passing functional tests.
