# Automated verification

## CI-03 — dependency-aware research and exact-tree reuse

This supersedes CI-02 routing below (retained for historical context). The single required `integration` gate checks each applicable job, including the six specialized research suites. No native financial acceptance threshold, broker permissions, risk limit or strategy changes.

| Change | Offline | Native verify | Standard 43 | Specialized |
| --- | --- | --- | --- | --- |
| Markdown only | no | no | no | none |
| Explicit Python tests / documentation checker | yes | no | no | none |
| Shared loss/context validation | yes | no | no | gold, ADX, H4, Breakout and Pullback (context validator only) |
| Native/PowerShell tests or logging | yes | yes | no | none |
| ADX experiment code | yes | no | no | ADX and H4 (shared validator) |
| H4 observation code/workflow | yes | no | no | H4 only |
| Breakout experiment code/workflow | yes | no | no | Breakout only |
| Pullback observation code/workflow | yes | no | no | Pullback only |
| Gold experiment code | yes | no | no | gold, ADX, H4, Breakout and Pullback (shared imports) |
| Standard evaluation plan | yes | yes | yes | none |
| Shared walk-forward code | yes | yes | yes | gold, ADX and H4 |
| Walk-forward plan JSON | yes | yes | yes | gold and ADX |
| Trading/risk/execution, shared runner, cost audit, unknown paths or manual main workflow | yes | yes | yes | all six |

Explicit file allowlists, not broad test-name wildcards; unions preserve all required work. The native verification job retains PowerShell syntax, both PowerShell fixture suites, compilation and native assertions. Python fixtures run on Ubuntu. Pure presentation and test-only changes do not rerun native history. Changes to shared loss/context validators are not treated as presentation-only; the affected research suites remain required. All six experiment workflows are reusable from the main gate and retain manual dispatch; no independent automatic pull-request triggers. The H4 experiment is now an explicit required integration stage when selected; missing, skipped or failed required H4 evidence blocks integration. Shared runner changes remain full. Standard backtest and walk-forward use independent runners after broker success, in parallel, with both required. Concurrency capacity and broker availability can affect the actual time.

For normal two-parent master merge commits, reuse only a successful same-repository PR run of this workflow with matching parent/base, exact Git tree, route, expected stage results and run attempt, from its retained proof artifact and a separate GitHub API verification of the actual tested commit tree and parents. The push gate explicitly reports reuse, not fresh execution. No reuse for workflow/policy changes, forks, direct/squash/rebase pushes, manual runs, expired/missing artifacts or mismatches. Missing API access falls back to ordinary testing. Artifacts contain no credentials; the classifier has read-only Actions permission; the existing investor-secret isolation is retained. The first CI-03 merge deliberately runs the normal route because the policy changed. Reuse will require a subsequent normal merge to verify empirically.

The `integration` check remains the branch protection target. No GitHub ruleset change. Manual main workflow runs all standard and archived specialized suites; phase 02 financial validation is still separate. Current timings are not yet measured for the new routing.

## CI-02 — selective verification

The always-triggered `verify.yml` workflow classifies the exact tested Git diff and coordinates two reusable workflows: `docs.yml` (offline documentation checks) and `research.yml` (full broker/Strategy Tester research). There are no workflow-level path filters, so the existing `integration` check remains present on every pull request and master push. The manual Run workflow action requests the complete suite.

| Change category | Documentation | Native verification | Research (43 native scenarios) |
| --- | --- | --- | --- |
| README.md, SECURITY.md, Markdown under docs/ only | Required | Not required | Not required |
| Explicitly allowlisted test-only files | Not required | Required | Not required |
| Mixed documentation and allowlisted tests | Required | Required | Not required |
| Trading source, risk, execution, symbol/configuration, research plan, CI infrastructure or any unknown path | Required | Required | Required |
| Manual run, empty/unavailable diff, missing base or rewritten history | Required | Required | Required |

The classifier uses complete checkout history, the PR event base or push-before SHA and the exact tested checkout. Renames are treated as additions/deletions so moving trading code into docs cannot take the documentation-only route. Unknown paths default to full. Only explicitly listed test files can use the verify-only route; new test paths are full until reviewed. Do not mark an unexecuted stage as passed.

- `classify`: Ubuntu runner; deterministic routing and gate tests, exact Git diff and route outputs.
- `docs`: reusable documentation workflow; checks tracked UTF-8 Markdown and local inline/reference-definition file links, with offline fixture tests. No network link crawling or heading-anchor validation; not a full Markdown linter.
- `verify`: signed generic MetaQuotes installer; PowerShell syntax, journal and Python tests, clean compilation, 68 native assertions. No account credentials.
- `research`: invoked only for the full route after successful verify. Explicitly forwards only the existing investor-access secret. Contains broker, backtest (24 native cost/tick-model runs), walkforward (19 native research runs) and an internal research gate requiring all three to succeed.
- `integration`: always runs; validates successful classification, all required stage results and only the exact policy-authorized skips. Unexpected skips, failure, cancellation or missing evidence fail the gate. The legacy check name is preserved.

Keep `integration` as the required branch-protection check when configuring GitHub rules. Do not require conditional individual jobs as independent mandatory checks. Repository settings have not been modified. Fork PRs never receive broker credentials: docs/test-only changes may complete their applicable checks; a full-route fork PR remains blocked until full research is run on a trusted same-repository branch. There is no pull_request_target usage.

CI-02 adds 21 routing/gate tests and 9 documentation checker tests; 30 new tests (174 unique software checks when the complete suite runs, excluding repeated lightweight checks). No change to strategies, risk, native research criteria or tester settings. Actual success is required before merge. Technical CI remains separate from the [Phase 02 performance gate](MVP-02.md).

## Research workflow details

- `broker`: signed LiteFinance installer; fresh native journal authorization, exact demo login/server, synchronization and investor-only access. No historical download or MQL script.
- `backtest`: after broker success, fresh runner reconnects, resolves the symbol, compiles the EA and runs the required historical matrix with native CSV/HTML and cost/history checks.
- `walkforward`: after backtest success, fresh runner runs the locked training-only selection and reserved evaluation with native audit evidence.
- `research-gate`: actual success of broker, backtest and walkforward, never an unexpected skip.

Use the existing MT5_PASSWORD secret (investor password only). Redacted artifacts remain separate; never upload account configuration or terminal cache containing access credentials.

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

After successful standard 24-run backtest/cost evidence, a separate `walkforward` job uses the same signed broker setup and native tester runner in generated-tick mode. The frozen plan adds 19 native runs, training cost audits, a SHA-256-bound training-only selection manifest, then forward and final runs. At MVP-02C the integration gate was extended to require `walkforward`; CI-02 preserves this requirement inside the reusable research workflow; no profitability threshold or live configuration change. See [MVP-02C](MVP-02C.md). Existing older real-tick gaps remain unresolved, as does live/demo fill validation.
