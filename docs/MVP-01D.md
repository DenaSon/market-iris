# MVP-01D — historical integration and backtest

## Automated first increment

The independent Windows native job requires clean MQL5 compilation and all 68 assertions. A separate broker job confirms read-only demo authorization from fresh native terminal journal records. After both jobs pass, a fresh backtest job repeats authorization and runs the actual MarketIris EA in the local MT5 Strategy Tester three times, using the official command-line configuration. No live trading is allowed. A disposable LiteFinance MT5 demo investor login provides historical data. Local agents only; no cloud or remote agents.

| Scenario | EMA | Execution |
| --- | --- | --- |
| signal-only | 9/21 | disabled (must generate no deals or trades) |
| baseline | 9/21 | tester enabled |
| comparison | 12/26 | tester enabled |

Common experimental fixture: EUR/USD (resolved broker symbol), M15, January 6 to February 1, 2025 (exclusive end), 10,000 simulated USD, 1:100 leverage, generated every-tick model, no delay, same 14-period simple ATR and existing risk defaults. The interval and alternative parameters were selected for integration coverage, not optimized or recommended. Broker/vendor data availability must be proven by each run; actual first/last tick and count are checked. A missing report, insufficient coverage, zero executed trades in either execution case, or differing history across scenarios fails CI. Negative profit does not fail CI.

## Reports

The tester-only OnTester handler exports native statistics with a unique run ID. The harness verifies loaded inputs and date coverage, preserves native HTML, input set, redacted ini file, CSV statistics, diagnostic excerpts, and generates summary JSON/CSV/Markdown plus a GitHub job summary. Includes net and gross P/L, trade count, win rate, expectancy, profit factor, maximum relative equity drawdown and maximum monetary equity drawdown. Undefined ratios are null/N/A. Separate drawdown statistics need not occur at the same instant.

Actual broker commissions, swaps, spread, history quality and forced end-of-test liquidation must be reviewed in the native report. The generated-tick model and no-delay fills are approximations; no pinned vendor data snapshot yet. No optimization, no walk-forward selection, no guaranteed profitability.

## Remaining acceptance

- First hosted native historical run must actually finish successfully; terminal history or account setup may be a blocker.
- Run a dedicated demo-account smoke test for permissions, actual fill/rejection, attached stops, ledger persistence/restart, uncertain submission handling and disconnect.
- Add a reproducible broker-history snapshot or real-tick dataset and out-of-sample windows in MVP-02; compare costs and parameter sensitivity without tuning against holdout.
- Review individual risk/exposure outcomes and broker report, not only aggregate performance.

References: [MT5 command-line tester configuration](https://www.metatrader5.com/en/terminal/help/start_advanced/start), [TesterStatistics](https://www.mql5.com/en/docs/common/testerstatistics), [history preparation](https://www.metatrader5.com/en/terminal/help/algotrading/test_preparation).

## Diagnosing headless startup

CI run 8 compiled both sources and passed 68 assertions, but the control tester exited without either result file. The diagnostic artifact showed that the startup INI was loaded, not that the tester completed. The revised runtime probe records account presence, connectivity, synchronization and actual terminal paths (no login or password), and publishes redacted tester journal lines and separate CSV/HTML existence checks. An unconfigured account is a possible startup blocker; a dedicated demo account or trusted Windows runner may be required. Run 9 confirmed the tester requires an account. The demo login and server are configured in scripts/ci/demo-account.psd1. Set the MT5_PASSWORD repository Actions secret to the demo investor password. Never commit a password or use real-account access. The broker job verifies the configured demo server and login, account synchronization and investor-only access from fresh native journal records. The Strategy Tester alone establishes historical access and coverage; the native assertions never require login. Each tester run receives the same demo connection settings. Do not weaken the evidence gate.

The final `integration` gate requires native, broker and backtest jobs to succeed. A skipped backtest is not a successful historical validation. See [CI](CI.md).

Run 16 confirmed the independent broker and native jobs, but the tester rejected the fixed EURUSD name. The backtest runner now resolves the broker instrument using verified symbol metadata and passes the same exact symbol to all three cases. Catalog and resolution JSON are saved; no guessing among ambiguous aliases. See [CI](CI.md).
