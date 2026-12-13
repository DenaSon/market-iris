# Automated verification

## Independent jobs

- `verify`: generic signed MetaQuotes installer and the previously validated offline native script, 68 assertions, clean compilation, no account secret or network history dependency beyond installation. Includes syntax checks for CI PowerShell scripts.
- `broker`: signed LiteFinance installer, dedicated read-only probe, confirmed demo authorization on the expected server and January 2025 EURUSD/M15 history availability. Runs independently of native tests. Uses the existing MT5_PASSWORD secret (investor password only).
- `backtest`: starts only when verify and broker succeed. A fresh hosted runner repeats authorization, because runtime/account state cannot be safely transferred across runners. Executes all three native tester scenarios with the existing evidence checks.
- `integration`: final strict gate; failure or skipping of any prerequisite is not success.

Jobs publish separate artifacts even on failure. Broker diagnostics are collected on timeout and missing-marker errors; account access is not published. No terminal account cache is uploaded. Fork PRs do not get secrets; historical integration remains blocked on untrusted forks. The code is not merged until the integration gate succeeds. Repository administrators should require both verify and integration in branch protection for master; this document does not modify repository settings.

## Troubleshooting

Run 12 showed unconfirmed authorization on the generic installer. Run 13 installed and compiled using LiteFinance but failed to produce the assertion marker. Neither establishes that the password is wrong. Native tests have been restored to the previously successful environment. Broker-only startup uses the configured demo account and a separate probe with a bounded wait, without the additional /login argument. The broker-specific startup remains unverified. If it still fails, inspect the broker-diagnostics artifact before changing account settings. No fabricated report or relaxed backtest gate.

## References

- [Installation](https://www.metatrader5.com/en/terminal/help/start_advanced/installation)
- [Terminal command-line startup](https://www.metatrader5.com/en/terminal/help/start_advanced/start)
- [MVP-01D](MVP-01D.md)

## Broker probe progress (run 14 follow-up)

Run 14 passed all 68 native assertions. The LiteFinance journal confirmed authorization, account synchronization, 380 symbols and investor-only access; the broker probe was loaded, but did not complete before its 150-second host watchdog. The revised probe persists START, AUTHORIZED, SYMBOL_SELECTED, COPY_BEGIN and COPY_RETURN checkpoints before and after potentially blocking calls. It uses a separate 60-second authorization budget, at most three history requests and a 360-second host watchdog with heartbeats. The terminal is explicitly closed after writing the final result. Both native and host checks require date coverage (not just a bar count). The progress artifact is retained even on failure. Actual historical completion remains unverified. Reference: https://www.mql5.com/en/docs/series/copyrates .
