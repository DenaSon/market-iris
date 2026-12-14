# Decision log

| ID | Status | Decision |
| --- | --- | --- |
| ADR-001 | Agreed | Product name: MarketIris. |
| ADR-002 | Agreed | Public GitHub repository under DenaSon, named market-iris. |
| ADR-003 | Agreed | Start with MQL5/MetaTrader 5; add Laravel only in a later phase. |
| ADR-004 | Agreed | Modular monolith, incremental development and feedback-driven scope. |
| ADR-005 | Agreed | Use hosted AI API first after the validated strategy baseline; Python is limited to justified CI evidence tooling, with custom training and production Python deferred. |
| ADR-006 | Agreed | Keep risk and execution deterministic and independent of AI. |
| ADR-007 | Proposed | Default to signal-only; allow demo execution explicitly for testing. |
| ADR-008 | Proposed | English public-facing repository documentation; retain existing master as default branch for now (main was originally proposed). |
| ADR-009 | Pending | Choose software license; public visibility alone is not an open-source license. |
| ADR-010 | Pending | Select production strategy, instrument, timeframe, broker, account mode and risk parameters. |
| ADR-011 | Experimental | EMA crossover (9/21) plus simple ATR (14) is a configurable baseline for signal tests, not an approved profitable strategy. |
| ADR-012 | Experimental | Opt-in demo/tester only; one flat dedicated account, FOK and attached SL/TP, persistent intent fail-closed on uncertainty. Risk defaults are test parameters and not approved production limits. |
| ADR-013 | Agreed | 2026-12-14: Do not start MVP-03 or later platform development until Phase 02 operational and after-cost performance evidence is accepted. Technical green CI alone is insufficient. |
| ADR-014 | Agreed | Keep MQL5, one primary research instrument at a time (initially EUR/USD; see ADR-020), independent deterministic risk/execution, and small controlled experiments. No risk escalation to recover losses; do not retain complexity without measured benefit. |
| ADR-015 | Agreed | Adopt MVP-02C–F sequence: locked walk-forward, operational demo smoke, incremental strategy improvement, and final independent real-tick/forward-demo validation. See [Phase 02 plan](MVP-02.md). |
| ADR-016 | Agreed | Adopt Phase 02 research acceptance targets: positive net after costs, PF >= 1.3, Sharpe >= 1, maximum equity drawdown <= 5%, at least 200 out-of-sample trades, 6–12 months of verified real-tick history and at least eight weeks of forward demo, plus cost stress and regime robustness. These are research gates, not guarantees or approved production limits. |
| ADR-017 | Agreed | Runtime AI is deferred until the non-AI baseline is validated. Start with advisory shadow evaluation; grant influence only after measured incremental benefit. |
| ADR-018 | Agreed | Merge only after required technical CI succeeds. Preserve negative results and failed/blocked research evidence; never alter acceptance thresholds to make a run look successful. |
| ADR-019 | Agreed | CI-02: classify exact tested file changes and run only applicable documentation, native verification and full research stages. Unknown changes and manual runs require the full suite. Preserve the always-run integration check and reject unexpected skips. No reduction in trading evidence requirements. |
| ADR-020 | Agreed | Following the merged instrument comparison, prioritize XAU/USD for research while retaining EUR/USD regression. Start with extended locked gold evaluation (02E-01), then diagnose losses and test incremental improvements. Operational demo checks and full Phase 02 acceptance remain mandatory. No change to production defaults or risk ceilings. |

Update this log when a decision changes. Proposed items are not approvals. Record rationale and consequences for material architectural changes.
