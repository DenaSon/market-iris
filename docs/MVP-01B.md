# MVP-01B — closed-bar signal engine

Historical scope at MVP-01B: this phase adds market data, deterministic indicators, an isolated EMA crossover strategy, typed decisions and a bar gate. It is signal-only: no orders, position changes, risk sizing, AI or remote calls.

## Experimental settings

The selected implementation is a test baseline, not a validated or recommended investment strategy. Defaults: fast EMA 9, slow EMA 21, simple ATR 14. All are configurable. Symbol and timeframe follow the chart unless the timeframe input is overridden. No broker or fixed market is required. Periods must satisfy 2 <= fast < slow <= 200 and 2 <= ATR <= 200.

## Decision contract

- Only closed candles (CopyRates shift 1); chronological OHLC data must be complete, synchronized and valid.
- EMA uses a fixed window of max(5 * slow + 2, ATR + 1) bars, seeded by the first period's mean. ATR is a simple average of true range, not Wilder ATR, and is diagnostic only.
- BUY on a fresh bullish crossover; SELL on a fresh bearish crossover; NONE otherwise. No target, stop, lot or order instruction.
- Each BAR_DECISION contains the stable ID, strategy version/parameters (in ID), action, reason, closed bar open time, closing price, EMAs and ATR.
- Startup primes the newest available closed-bar timestamp without replaying it. Only a strictly newer timestamp can be evaluated. Unavailable data is retried on later ticks, without consuming the bar. Reinitialization deliberately skips the latest closed bar again. No historical catch-up, persistent cross-instance delivery ledger, or order deduplication is promised. A disconnected terminal can miss signals; that is preferable to replaying stale ones in this phase.
- The decision is logged for every successfully evaluated bar, including NONE. Same chart/config/bar yields the same ID; duplicate cross-instance delivery is a future integration concern.

## Testing

The existing native script now includes 31 assertions covering configuration, lifecycle, synthetic market fixtures, known EMA/ATR values, both crossover directions, no-action, invalid/insufficient data, deterministic identifiers and duplicate-bar suppression. CI requires the exact fresh summary `SUMMARY total=31 failed=0` and both sources to compile with no warnings.

For an integration smoke test, follow the [installation guide](MVP-01A.md), attach to a demo chart, wait for the next closed bar and inspect the Experts journal. Confirm one BAR_DECISION per observed new closed bar, no replay after reattach and no account changes. A real feed/Strategy Tester integration run and profitability evaluation remain pending.

## Next

[MVP-01C](MVP-01C.md) adds independent risk limits and demo-only execution. Final strategy and actual risk parameters remain subject to review.