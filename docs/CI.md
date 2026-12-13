# Automated verification — MVP-01A-CI

The `MarketIris CI / verify` job uses an ephemeral GitHub-hosted Windows 2022 runner. It downloads the official MetaQuotes installer, verifies its Authenticode signature, installs using the documented `/auto` flag, copies the installed terminal to a writable isolated directory and compiles both MQ5 programs using MetaEditor's command-line interface.

The job requires a fresh EX5 and a compiler log showing zero errors and warnings for each source. It then starts the terminal with a configuration file that invokes the native assertion script. The script writes a fresh result file. The job fails on timeout, missing files, nonzero failures or any unexpected summary. It never substitutes static checks or mocked results for native execution.

EURUSD/M15 is a diagnostic startup chart only, not a chosen trading strategy. No login, broker password, API key, DLL access or live-trading permission is supplied. A first-run account dialog or unavailable chart can prevent headless startup. The initial workflow succeeded on [run 2](https://github.com/DenaSon/market-iris/actions/runs/49163919091); subsequent runs still require actual success. The native script tests are not a Strategy Tester backtest or demo-broker integration test.

Logs are attached even on failure. The installer follows the current vendor release (not a pinned MT5 build); the compiler version is logged. Review vendor license terms before wider automation or distribution; no vendor executable is committed or redistributed.

## Required check and auto-merge

Once the first run validates the setup, repository administrators should enable a ruleset or branch protection for `master`, require pull requests and the `verify` status check, and optionally enable repository auto-merge. These are repository settings, not enforced by the workflow itself. Keep auto-merge off until the gate is confirmed. Never merge merely because the workflow is missing or skipped.

## Vendor references

- [Installation](https://www.metatrader5.com/en/terminal/help/start_advanced/installation)
- [MetaEditor command-line compilation](https://www.metatrader5.com/en/metaeditor/help/beginning/integration_ide)
- [Terminal command-line startup](https://www.metatrader5.com/en/terminal/help/start_advanced/start)

## Historical integration

The verification job now also invokes `scripts/ci/backtest-mql5.ps1` after the native assertion script. See [MVP-01D](MVP-01D.md) for the scenario matrix and strict evidence checks. Native tester results and summary files are included in the verification artifact.

### Demo history source

MVP-01D uses a disposable LiteFinance demo investor account for read-only access. Set `MT5_PASSWORD` in the repository Actions secrets. The login and server are in `scripts/ci/demo-account.psd1`. Native test startup waits for authorization and verifies demo mode/server before running the historical matrix. Credentials are excluded from published INI artifacts. The initial authenticated hosted run remains to be verified.

### Broker-specific installer

Run 12 passed syntax, both compilations and 68 assertions, but the generic MetaQuotes terminal had no confirmed broker connection. CI now uses the official [LiteFinance Windows MT5 distribution](https://www.litefinance.org/downloads/mt5/), installs directly into the isolated folder using documented /auto and /path flags, and adds explicit /login with the existing configuration. The auth probe allows up to 180 seconds and retains relevant network journal lines. Missing broker provisioning is a hypothesis, not a confirmed root cause. The account connection and three historical runs must still pass; no fallback to simulated success or relaxed checks.
