# Decision log

| ID | Status | Decision |
| --- | --- | --- |
| ADR-001 | Agreed | Product name: MarketIris. |
| ADR-002 | Agreed | Public GitHub repository under DenaSon, named market-iris. |
| ADR-003 | Agreed | Start with MQL5/MetaTrader 5; add Laravel only in a later phase. |
| ADR-004 | Agreed | Modular monolith, incremental development and feedback-driven scope. |
| ADR-005 | Agreed | Use hosted AI API first; defer custom training and Python unless justified. |
| ADR-006 | Agreed | Keep risk and execution deterministic and independent of AI. |
| ADR-007 | Proposed | Default to signal-only; allow demo execution explicitly for testing. |
| ADR-008 | Proposed | English public-facing repository documentation; retain existing master as default branch for now (main was originally proposed). |
| ADR-009 | Pending | Choose software license; public visibility alone is not an open-source license. |
| ADR-010 | Pending | Select production strategy, instrument, timeframe, broker, account mode and risk parameters. |
| ADR-011 | Experimental | EMA crossover (9/21) plus simple ATR (14) is a configurable baseline for signal tests, not an approved profitable strategy. |
| ADR-012 | Experimental | Opt-in demo/tester only; one flat dedicated account, FOK and attached SL/TP, persistent intent fail-closed on uncertainty. Risk defaults are test parameters and not approved production limits. |

Update this log when a decision changes. Proposed items are not approvals. Record rationale and consequences for material architectural changes.
