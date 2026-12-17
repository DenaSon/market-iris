# Candidate 02 demo observation

[Candidate rules](EMA-BODY-FREEZE.md) apply. Install the repository Include/MarketIris tree and compile [MarketIrisBodyShadow.mq5](../mql5/Experts/MarketIrisBodyShadow.mq5). Attach only to XAUUSD_o M15 in a demo terminal with automated trading off. Use a separate chart from any execution EA. No credentials, orders, lot sizing or actual fills are required. The normal EA is unchanged.

Each start creates a separate in-memory segment and skips the initial slot. Preload M1 history for the current server month. The observer uses the first tick it receives each slot and logs BODY02 events in Experts. Warm-up or incomplete bars skip that slot. Compare completed M1 buckets, EMA side, body rejection, quote age, spread, reservation and exits against replay for the same server timestamps. Inspect GAP and INVALID events. The terminal can coalesce ticks. Exclude discontinuous segments, restarts and unresolved positions from comparison and reconcile discrepancies before progressing.

USD results assume a fixed $5 per R and an extra 0.05R cost on top of spread. They are hypothetical. Track weekly signal counts, skipped entries by reason, timing, spreads, closures, net R and data gaps separately. Real slippage requires a later controlled demo fill test.

Native fixtures check the admission boundaries and synthetic signals. Live-feed parity, restart recovery, risk-sized demo orders, protective stops and rejection handling still require 02D validation. Observation does not start the eight-week performance study.
