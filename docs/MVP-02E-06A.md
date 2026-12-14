# MVP-02E-06A — historical data quality inventory

Date: 2026-12-14. Base: c05b07fe36e249f79297e5e9c105869416c0a1fe. No entry/exit, risk, account, EA, strategy or demo/live changes.

## Problem

The 05A and 05B investigations use generated M15 contexts. Matched real-requested diagnostics in earlier experiments establish only some real replay, not full coverage. Pullback remains INCONCLUSIVE. More parameter tuning on the same observed windows is not justified. Before 06B, inventory actual available history and reserve independent intervals.

## Read-only audit

Reuse the authenticated investor-only LiteFinance-MT5-Demo portable terminal and verified XAUUSD_o resolution. Direct MT5 Python copy_ticks_range(COPY_TICKS_ALL) and copy_rates_range(M1), no Strategy Tester and no order calls. UTC-aware API epoch dates, daily half-open partitions; exclude exact next-day tick boundary from the inclusive query. Record counts, valid positive bid and noncrossed ask, missing M1-backed quote minutes, largest consecutive missing-bar interval, ordering, out-of-range data, duplicate M1 times, same-millisecond ticks (informational), daily spread median/p95, daily array hashes, API errors and empty weekdays. Do not export price series, OHLC, events, or directional returns, so this metadata inventory does not intentionally expose holdout outcomes. Same-millisecond ticks are not necessarily duplicates. Empty weekdays can be holidays; no inferred session coverage. Retain partial metadata and record all requested days. Broker history calls may return no data or partial data; comparison to the broker's own observed M1 bars is necessary but not independent proof of completeness. Native bar/tick timestamp alignment, trading sessions and actual tester replay require separate validation. No synthetic fallback accepted here.

## Fixed windows

| Interval (UTC, end exclusive) | Purpose |
| --- | --- |
| 2026-06-01 to 2026-12-01 | Six full recent calendar months, already substantially observed; quality audit only |
| 2026-12-01 to 2026-12-13 | Recent extension, partly observed |
| 2024-10-01 to 2025-01-01 | Candidate reserve, coverage metadata only |
| 2021-01-11 to 2021-01-18 | Old-history sample only |
| 2021-04-12 to 2021-04-19 | Old-history sample only |
| 2021-07-12 to 2021-07-19 | Old-history sample only |
| 2021-10-11 to 2021-10-18 | Old-history sample only |

Conservative calendar embargo: 2022–2023 (05B), 2024 Jan–Sep (04B), 2025–2026 (comparison, training/evaluation, ADX/H4, coverage and subsequent analysis) are treated as development/observed even where small gaps exist. No date from these groups is automatically an untouched validation interval. 2024 Q4 and 2021 are provisional reserve candidates subject to exact prior-use and availability review; 2021 four sample weeks do not qualify the full year. Leave 2026-12-14 onward prospective and untouched for a future protocol. Do not select dates based on returns, do not mix the same date's two feeds as independent evidence. Metadata-only audit does not approve any holdout.

## Screening and disposition

For each recent full calendar month: >=99% of valid native M1 bars have at least one valid bid/ask tick; >=99.9% returned ticks valid; >=90% weekdays have M1 data; zero API-error days, out-of-range rows, invalid/duplicate bars or unordered timestamps. Report gaps and tick-only minutes. These thresholds are screening conventions fixed before collection, not final proof of history completeness. All six months passing produces COVERAGE_SCREEN_PASSED; otherwise COVERAGE_INCOMPLETE_OR_UNVERIFIED. Technical audit may pass with unavailable history, but evidence is not promoted. Further quality review must reconcile broker session calendar, timestamp alignment, coverage, spread distributions and actual real-mode tester logs. No full-real-history or financial acceptance flag is ever set by this audit.

If broker data insufficient, evaluate independent bid/ask history from Dukascopy (official historical export documentation: https://wiki.dukascopy.com/en/development/data-export/). Verify XAUUSD availability, timestamp precision, trading sessions, units, licensing and spread/contract differences; external data does not replace execution-broker data or prove native execution costs. No external download, paid source or new trading system authorized in this phase.

References: https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py and https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesrange_py.

CI: dedicated data-audit workflow, read-only broker authorization, native history adapter and offline fixtures. No MQL5 changes. Integration remains fail-closed for shared runner/policy changes. Audit outcomes pending actual broker run. 06B remains blocked until review of results and an explicit next research protocol.

## First-run report repair

CI 49327070811 completed all 315 requested day inventories (artifact 16774504757), but final JSON construction failed because both the frozen lock and measured result used the key `periods`. Preserve the lock's planned intervals as `requested_periods` in the final payload, separately from measured `periods`; test JSON round-trip and conflicting keys. Raw evidence in this failed run returned 36,087,830 valid ticks (July 6 through December 11, 2026), 98,991 in-range M1 bars (September 2 through December 11), with 100% quote-minute coverage of those valid bars, and 213 out-of-range bar records on earlier date requests. No ticks returned in June, 2024 Q4 or the four 2021 samples. This is a partial inventory, not evidence that the broker has no older data. Record terminal maxbars and returned M1 time bounds to diagnose possible terminal history limits. No change to requested dates, quality thresholds, access model, or trading logic. Full coverage remains unverified.
