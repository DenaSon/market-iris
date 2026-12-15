# MVP-02E-07B — serverless daily native history collection

Date: 2026-12-14. Base: a373a80f671335a1fefa208eedec132ea074495f. Operator chose GitHub storage and no dedicated Windows host. Preserve 07A local live collector unchanged as optional future mode. This phase is daily broker history retrieval after close, never live shadow observation, never executed demo testing.

## Plan

Use existing investor-only LiteFinance MT5 demo CI installation, exact XAUUSD_o, verified bid chart, disabled terminal trading and MaxBars>=1,000,000. Freeze 56 calendar days starting 2026-12-16 UTC inclusive, ending 2027-02-10 exclusive. Start chosen prospectively before outcomes, not moved for missing days. Schedule 04:17 UTC daily, collect previous UTC day; manual dispatch with day permits recovery after 04:00 UTC next day through seven days after day end. Missed runs remain missing until recovered; no future/open days or pre-window days. PR-only smoke uses already observed 2026-10-13 and exports metadata only. No raw future acquisition in PR CI. Use default master only and trusted same-repository PRs for smoke; no trade APIs or EA changes. After collection interval, ordinary scheduled invocations skip broker installation; manual recovery remains bounded.

One artifact per date (marketiris-native-YYYY-MM-DD), successful artifacts checked before retrieval, concurrency serializes scheduled/manual invocations. Raw compressed NPZ containing native M1 and bid/ask tick arrays, SHA256 and audit manifest only. No terminal directory, account details, paths, credentials, broker logs or signal paths in artifact. Strict native day parity gate; bad quality produces metadata only, fails job and remains retryable. Empty day explicitly EMPTY_UNVERIFIED, not confirmed holiday; if later evidence changes, record discrepancy rather than silently overwrite. Native timebase is API UTC epoch convention. Exact boundary filtering and no interpolation as 06A. No state or EMA inference during collection; reconstruct frozen indicators/signals from retained history in separate approved evaluation, not claim actual live signal snapshots. Do not review future price outcomes to select hypotheses.

User approved storing market data on public GitHub; raw artifacts can be accessed by authorized GitHub users able to read public repository, not a private archive. Applicable broker data redistribution terms were not established here; use only with permission and disable publishing if terms disallow it. No credential exports. Existing 07A private local path remains available if required. No chargeable external service added.

## Retention and gaps

Request 90-day artifact retention, subject to repository settings; public GitHub maximum 90 days. At end of 56-day interval export a backup before earliest expiry, verify manifest hashes and exact date inventory. Scheduled jobs can be delayed/dropped and public repository inactivity can disable schedules after 60 days; manual dispatch recovers eligible days. No uptime claim. GitHub artifacts are not permanent storage. Do not count duplicate dates or capture retries as independent samples. Check archive list and quality after each week; no automatic evaluation or threshold changes.

Official GitHub references: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule ; https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository#configuring-the-retention-period-for-github-actions-artifacts-and-logs-in-your-repository .

## Acceptance

Offline fixtures and native historical smoke required. Real collection begins only after merge and first eligible successful scheduled run, with no guarantee of future schedule success. No independent OOS acceptance, six-month native coverage or eight-week executed demo evidence.
