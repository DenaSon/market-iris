# Automated verification

- `verify`: signed generic MetaQuotes installer, PowerShell syntax checks, 10 deterministic journal parser cases, clean native compilation and all 68 native assertions. No account credentials.
- `broker`: signed LiteFinance installer; verifies fresh native Network journal records for the exact configured login and demo server, account synchronization, and investor-only access. No MQL5 script or historical download in this job. Clears preexisting journal files in the disposable installation, requires three consecutive successful polls, and fails on timeout or premature terminal exit.
- `backtest`: starts only when verify and broker succeed. A fresh hosted runner repeats authorization, compiles the EA, and runs all three local Strategy Tester scenarios. Actual historical coverage, native CSV, HTML and execution outcomes are mandatory. The shared FILE_COMMON path follows the documented Windows location, not the broker probe script.
- `integration`: requires actual success of all three jobs. A skipped job is not success.

Use the existing MT5_PASSWORD secret (investor password only). Jobs upload separate redacted reports; never upload the terminal account cache or configuration containing the password. Fork PRs do not get secrets. Require verify and integration in branch protection before relying on auto-merge; this change does not modify repository settings.

## Diagnostic history

Runs 14 and 15 confirmed authorization, account synchronization and investor mode, but the broker probe script did not complete. Run 15 logged script initialization failure before its first checkpoint. The intermediary script is removed. Native journal evidence establishes connectivity only; historical access is established exclusively by actual Strategy Tester output. No change to strategy, risk checks or historical acceptance criteria. Run 17 passed the full initial historical matrix.

References: [platform startup](https://www.metatrader5.com/en/terminal/help/start_advanced/start), [shared terminal data path](https://www.mql5.com/en/docs/check/terminalinfostring), [MVP-01D](MVP-01D.md).

## Broker symbol discovery

Run 16 passed native and broker jobs, but Strategy Tester rejected the literal EURUSD symbol. Before launching the historical matrix, the backtest job now uses MetaQuotes' official Python IPC package in a pinned, isolated CI-only Python 3.12 virtual environment. This is a read-only test adapter, not a new runtime or trading architecture. It attaches to the authenticated portable terminal, verifies exact demo login/server and investor mode, enumerates broker symbols and matches EUR/USD by currency metadata and full FX trading eligibility. It selects a unique exact canonical name first, otherwise a unique eligible alias; ambiguous or missing matches fail with a catalog. Set SymbolOverride in demo-account.psd1 only to an exact eligible catalog name if needed. The resolved name is selected in Market Watch and passed to every tester case; all native evidence must match it. Real history, reports and trade acceptance criteria remain unchanged. Symbol resolution has 13 offline tests. The broker job still uses the proven journal-only flow. Run 17 verified the actual symbol EURUSD_o and all three native historical runs.

Reference: https://www.mql5.com/en/docs/python_metatrader5/mt5symbolsget_py

## MVP-02A evaluation

The existing backtest job now uses a predeclared JSON plan for the original development interval and two non-overlapping historical holdout windows. Each window runs the same three native scenarios with unchanged risk settings and strict history/report checks. The evaluation reporter checks all nine unique run IDs, source commit, window dates, frozen parameters, common environment and within-window history consistency. Reports are saved under evaluation/; the original development reports remain under backtests/. Negative return is valid evidence, not CI failure. No winner selection, tuning, live trading, cost decomposition or pinned historical dataset is introduced. Job timeout is 95 minutes to bound nine native runs (8 minutes per run) plus setup. See [MVP-02A](MVP-02A.md).

## MVP-02B — cost and tick-model audit

The existing nine generated-tick cases are retained and repeated in native real-tick mode (Model=4) across the same three windows. Unique per-window/model output files and run IDs prevent stale evidence. The tester-only audit exports individual deal financial fields, entry request quotes and tick spread observations. Python reconciles signed deal profit, commission, swap, fee and adjustments with native net profit, and matches each entry request to its actual simulated fill. Native journal excerpts are scoped to fresh log lines; report tick counts and History Quality are validated. A real-mode journal and real-tick availability before the end of each window are required; fallback warnings and incomplete/unknown coverage are reported, not disguised. No claim of 100% real ticks based on History Quality. Both models retain no-delay execution and original risk/strategy settings. Artifacts include cost-audit/audit.json, audit.csv, comparison.csv and audit.md. The new job bound is 210 minutes for the worst-case 18 individual test timeouts plus installation; ordinary runs may finish much sooner. See [MVP-02B](MVP-02B.md).

## Run 21 data-availability follow-up

Run 21 completed all 18 native simulations, but all nine Model=4 runs explicitly fell back to generated ticks. Preserve cost evidence and classify full-window fallback as unavailable for real-mode comparison. A recent fixed diagnostic week adds six native runs; 24 total. Only verified real replay contributes a model difference; fallback remains N/A. All three recent cases must prove real-tick evidence before CI passes. Historical coverage limitations remain separately reported. The 270-minute job bound accommodates 24 worst-case native test timeouts and setup. Missing actual recent data is a blocker requiring a verified data source.

## MVP-02C walk-forward research

After successful standard 24-run backtest/cost evidence, a separate `walkforward` job uses the same signed broker setup and native tester runner in generated-tick mode. The frozen plan adds 19 native runs, training cost audits, a SHA-256-bound training-only selection manifest, then forward and final runs. The integration gate now requires `walkforward` in addition to the prior jobs; no profitability threshold or live configuration change. See [MVP-02C](MVP-02C.md). Existing older real-tick gaps remain unresolved, as does live/demo fill validation.
