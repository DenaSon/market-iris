# MVP-02E-09A — prospective paired EMA exit screen

Registered 2026-12-16 on 49030ffb946b62c1d8c4094d2fd6561a5998ecb9 before the first eligible UTC day. Research only. No human labels, cycle detectors, order calls, parameter search or automatic promotion. Issue #38 remains unresolved and separate.

## Rationale and single hypothesis

Development artifact 16881998966, August–November 2026, [08A-03](MVP-02E-08A-03.md) and [08A-04](MVP-02E-08A-04.md): 133 paired EMA M15 quote paths averaged +0.10793 R with barriers versus +0.01821 R at two hours. Barriers performed better in three months. October availability 47/57 and November count 29 failed the prior gates. This is post-selection on reused data. That result stays INCONCLUSIVE. Does the same exit rule improve mean paired R on fresh quotes and retain a positive mean under an additional cost allowance?

## Locked observations

Use [07B](MVP-02E-07B.md) only, API UTC 2026-12-17 through 2027-02-09 inclusive (55 days). Exclude the day of selection. One final analysis from 2027-02-17 01:00 UTC, after the last recovery deadline. No partial outcomes or substitutions. Require one unique successful daily archive per date, matching provenance, valid capture time, SHA-256 and recomputed strict daily audit. Report empty dates as unverified, require at least 90% of weekdays active. Missing, ambiguous or corrupt input blocks scoring. No new broker access, reserve calendar or raw data uploads.

Use the unchanged entry_path.evaluate_month at the base revision. XAUUSD_o, LiteFinance-MT5-Demo, bid M15, complete minutes, reset each calendar month, EMA 9/21 crosses with 107 observed bars and 24 contiguous recent bars, simple ATR14. Fixed 0.01 point and tick, two digits, zero minimum-distance proxy. First entry quote within 60 seconds, spread at most 30 points. Compare SL at 2 ATR and TP at twice rounded initial risk with two-hour timeout against mandatory two-hour exit on identical entries. First touch at observed bid for buys or ask for sells. Keep original endpoint and full future-path requirements and fixed two-hour nonoverlap. Path availability uses future information so this is a paired quote diagnostic, never an executable entry filter.

## Report and decision

Publish monthly and observation-weighted pooled counts, outcomes, means in R, paired difference (barriers minus timed exit), exit quote gain/loss ratios and mean excluding each calendar month. Spread already included. Deduct 0.05 R per complete path from both exits as a primary illustrative cost allowance, 0.10 R as stress. Also report paired advantage if barriers alone cost 0.05 R more. No measured commission, fees, financing, fill slippage, sizing or account drawdown. Never label this as realized net performance.

This shorter, separately specified screen requires 60 retained pairs overall, 30 in the sole complete calendar month (January), at least one pair and >=85% availability in every calendar segment. These rules do not change 08A or 02F. Insufficient coverage or sample means INCONCLUSIVE. Require positive pooled paired difference, positive barrier mean after the 0.05 R allowance and positive paired difference when omitting any one month. Otherwise DO_NOT_ADVANCE. Passing yields RESEARCH_LEAD_ONLY. No date extension, signal changes or retry based on outcomes. No claim of statistical significance or independent executed trades.

Even a lead requires separate [Phase 02](MVP-02.md) execution evidence, actual costs, independent validation, 200 completed out-of-sample trades, 6–12 verified months and at least eight weeks of forward demo. All prior risk, robustness and performance requirements remain. Never enable trading from this report.
