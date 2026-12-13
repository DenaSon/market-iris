# Development roadmap

Each phase is a small, testable increment. The sequence may change based on evidence; no dates or performance targets are committed yet.

| Phase | Deliverable | Exit gate |
| --- | --- | --- |
| MVP-01 | Standalone MQL5 trading core, one strategy, configuration, logs and demo-only execution. | Compiles; deterministic rules and risk tests pass; demo smoke test succeeds. |
| MVP-02 | Backtest and forward-demo evaluation. | Reproducible baseline, documented costs, out-of-sample results and known limitations. |
| MVP-03 | Laravel integration and durable data. | Authenticated API, idempotency, recovery and disconnect tests pass. |
| MVP-04 | Telegram bot for signals, status and authorized controls. | Access control, stale-command handling and notification failure tests pass. |
| MVP-05 | OpenAI integration in shadow mode. | Structured output validation, budgets, replay and baseline comparison available. |
| MVP-06 | Controlled AI-assisted decision making and semi-automatic workflow. | Measured benefit versus baseline and verified risk gates; demo only until separately approved. |
| MVP-07 | Web dashboard and versioned configuration. | Reporting and configuration changes are auditable and reversible. |
| MVP-08 | Measured scale improvements, multiple symbols/accounts/strategies and optional MCP. | Load, isolation and failure-recovery tests satisfy agreed targets. |

The first two phases require neither Laravel nor AI. No real-money release is authorized by this roadmap. A separate readiness and risk review is required.
