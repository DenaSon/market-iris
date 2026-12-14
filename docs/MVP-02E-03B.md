# MVP-02E-03B — fixed H1 ADX strength hypothesis

## Preregistered protocol (before new native runs)

Source: completed PR #13, gold workflow 49269621197 (run 6), context artifact 16742741396 and reconstructed loss artifact 16742701528. Previous exploratory analysis of 138 baseline evaluation positions: H1 ADX <20: 29 positions, -398.66 USD; 20 to <25: 27, +6.55 USD; >=25: 82, +320.45 USD. Higher ADX also had better average P/L in both previously inspected training windows. These are associations in overlapping research runs, not a counterfactual filtered strategy. H4 direction evidence was less stable. No prior data counts as unseen.

Hypothesis: blocking new EMA 9/21 entry signals when the latest fully closed H1 ADX14 is below 25 or unavailable improves net performance versus the unchanged baseline. Fixed threshold 25, based on the observed exploratory split, no threshold search or sensitivity tuning here. The exact finite 70-bar Wilder feature from 03A is reused, not a different ADX implementation. Strength is direction-agnostic: identical rule for buy and sell. No H4 filter, price action, or stop/target/risk changes. The filter defaults off and may be enabled only with research context in a non-optimization native tester.

## Frozen new intervals

All dates are broker server calendar; end exclusive. Previously observed windows are excluded from the new comparison. New means not previously used in the recorded MarketIris research; not a guarantee of universally unseen market data. Dates are engineering choices, frozen before runs, not selected by performance.

| Window | From | To | Model |
| --- | --- | --- | --- |
| adx-eval-01 | 2026.01.05 | 2026.02.28 | generated |
| adx-eval-02 | 2026.05.04 | 2026.06.27 | generated |
| adx-eval-03 | 2026.09.07 | 2026.10.31 | generated |
| adx-coverage | 2026.11.30 | 2026.12.05 | generated and real requested |

Each of the five matrices has exactly three cases: signal-only control, active unchanged EMA 9/21, active EMA 9/21 with ADX filter. Fifteen native runs. Frozen specs and policy bound to tested source revision and symbol resolution before first execution. No fitting/selection after results; old observations are development evidence. Independent USD 10,000 deposits, M15, 1:100, existing gold spread/deviation guardrails, risk 0.5%, daily gross-loss ceiling 2%, maximum 0.1 lots, ATR14 stop multiplier 2, reward 2, no delay. No real-money trading. All historical P/L is cost-audited.

## Predeclared research decision (screening, not production acceptance)

Candidate may advance to further research only if all three generated evaluation windows have at least 15 filtered completed trades each, at least 60 in total, baseline trades present in each, candidate aggregate net >0 and > baseline aggregate net, aggregate gross-profit/gross-loss ratio >=1.30, candidate net exceeds baseline in at least two of three windows, positive candidate net in at least two windows, maximum equity drawdown in every candidate window <=5%, and worst candidate drawdown <= worst baseline drawdown. Undefined PF does not pass. Pooled independent net and gross P/L are descriptive sums, never a compounded equity curve. The recent paired real-mode diagnostic must have verified actual replay for all cases and both active scenarios must trade; otherwise data evidence is insufficient. Real-mode diagnostic is reported separately, never counted twice or treated as complete real-history coverage. No financial acceptance on this short diagnostic alone. Failed performance conditions reject advancement, but do not invalidate a technically correct experiment. Missing sample/real replay means inconclusive evidence. No automatic promotion.

This is a screening threshold chosen before evaluation, not the final Phase 02F gate: independent >=200 out-of-sample trades, full real-tick history and prospective demo, stress and sensitivity validation remain outstanding. If screening passes, assess stability and predeclare a separate follow-up; if it fails, diagnose and record failure before proposing another hypothesis. Do not tune threshold 25 on these results.

## Evidence integrity

Native report echoes the filter input; no filter may activate outside explicit tester research mode. Use the same closed H1 snapshot at decision time for both filter and telemetry. Blocked entries record ADX_BELOW_THRESHOLD or ADX_DATA_UNAVAILABLE; every other execution rule remains unchanged. Validate every raw signal, exact threshold policy and every actual entry fill; identical unfiltered raw signal streams and H1 features required across matched cases. All existing account, risk, exposure, ledger and protective-order constraints retained.

Technical CI must distinguish evidence correctness from financial outcome. New results must not automatically change default behavior.
