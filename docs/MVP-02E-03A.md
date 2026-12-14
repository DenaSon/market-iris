# MVP-02E-03A — observational signal context

## Goal

Capture the market context and final execution outcome for every successfully evaluated closed M15 bar in the existing gold research protocol, including bars without entry signals. Replace truncated journal-tail inference with structured, run-scoped native evidence. This increment introduces no trading filter or different strategy, no higher-timeframe entry requirement, no risk change, and no new service. Existing EUR/USD regression and instrument comparison remain unchanged.

## Native data

The EA has an opt-in ResearchContext input, default false. It is active only in non-optimization native tester runs with a valid run identifier; the existing gold research runner enables it for its 25 cases. No context writes or additional market reads occur in live/demo operation or ordinary regression runs. The same signal and execution path remains authoritative.

For each committed M15 decision, export the following to signal-context.csv:

- Run ID, stable signal ID, signal-bar opening timestamp, decision timestamp, action and existing signal reason, configured fast/slow EMA values and signal ATR.
- Last known bid/ask before the original execution path, with explicit availability. This is the decision quote; the existing audited order fill retains its separate execution quote.
- Exactly one terminal outcome: NO_SIGNAL, SIGNAL_ONLY, BLOCKED, CONFIRMED or UNRESOLVED; native rejection/unresolved reason and any audited entry deal ticket. The two pre-send rejection reasons, when present, are retained together. Confirmed means the existing protected-position and intent-ledger checks succeeded; unresolved is never treated as confirmed.
- The latest fully closed M15, H1 and H4 bar snapshots, their OHLC, EMA20 (current and previous), simple ATR14, Wilder-smoothed ADX14 and directional indicators, and high/low of the preceding 20 bars excluding the snapshot candle.

Features use the last 70 validated chronological closed bars. EMA20 uses the existing finite-window arithmetic seed; ATR14 is the existing simple average, not Wilder ATR. ADX14 is calculated from initial 14-bar TR/DM sums, then Wilder smoothing, with initial average of 14 DX observations and recursive Wilder ADX; zero range/directional movement yields zero. This finite initialization is an engineering choice, not a claim of exact built-in indicator parity or an approved threshold.

In 03A, higher-timeframe snapshots were acquired after the existing execution path on the same simulated tick. From 03B the H1 snapshot is captured before execution so the exact same value is used by the experimental filter and telemetry; H4 remains observational. Shift 1 and timestamp guards reject forming or future candles; even the nominal bar end must not exceed the captured decision timestamp. Insufficient/unsynchronized data or a shortened session bar that cannot meet that conservative rule is marked UNAVAILABLE with blank values, never zeros or invented prices. M15 context must be available. The file is observation-only and never read by entry rules.

The native signal-context-counts.csv records total evaluated rows, BUY/SELL/NONE counts and the existing deduplicated pending-warning event count. This last number is not a count of all missing market candles: startup priming, no-tick periods and retryable data failures are not successfully evaluated bars. Pending-warning details remain in existing terminal logs. All actual emitted signals, including rejected and disabled executions, have a structured record.

## Verification

The runner requires both native files per gold scenario, using the existing unique run ID, cleanup and bounded retry isolation. The separate Python validator reloads the locked gold plan, native cost/history audit and all 25 run matrices, validates exact CSV schemas, run IDs, increasing decision-bar identities, timestamps inside the native tick interval, nonfuture closed features, finite/bounded values, native counts, final outcome/reason compatibility and one-to-one linkage with every audited entry fill. A run with no usable H1 or H4 snapshot is a technical failure; availability counts are reported, not silently imputed. Identical EMA configurations on matched history (signal-only versus active) must yield identical evaluated-bar signal signatures. Missing or malformed evidence fails CI; no financial acceptance is implied.

The workflow uploads the native context CSVs together with the existing gold artifacts and a separate signal-context-summary JSON/Markdown report. No new dependencies are required. Eight additional native assertions check feature math, range boundaries, invalid history, closed-bar timing and disabled non-tester operation. Thirteen Python fixtures check schema, counts, timestamp and fill linkage, missing features and outcomes. Native compilation and actual execution are pending the first CI run.

## Next steps

The completed 03A evidence changes the proposed sequence: [02E-03B](MVP-02E-03B.md) first tests the fixed H1 ADX strength hypothesis. H4 direction is a subsequent candidate, not an approved filter. Further experiments depend on observed results. Subsequent price-action experiments may use candle context. Keep the EMA 9/21 comparator and independent risk engine. The prior 2025 and November 2026 intervals are already observed; reserve new chronological evaluation intervals before tuning. No optimization on the old final results and no real-money authorization.
