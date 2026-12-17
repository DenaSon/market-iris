# Development roadmap

**2026-12-17 · [Candidate 02](EMA-BODY-FREEZE.md) is frozen for research.** Validate execution delay and spread separately, then collect independent and forward-demo evidence. The 76 simulated gold trades are development evidence only. Phase 02F remains open.

Each phase is a small, testable increment. The sequence follows evidence rather than deadlines. As agreed on 2026-12-14, Phase 02 must demonstrate credible, after-cost, positive and robust performance before platform expansion begins. The agreed research thresholds are in [MVP-02](MVP-02.md); they are not profit promises or production risk approvals.

| Phase | Deliverable | Exit gate |
| --- | --- | --- |
| MVP-01 | Standalone MQL5 trading core, configuration, logs and demo-only execution. | Clean compilation and deterministic risk/execution tests; historical integration established. Dedicated demo execution checks are tracked in MVP-02D and remain mandatory. |
| MVP-02 | Research, strategy improvement and historical/forward-demo validation. | Complete MVP-02A–F and obtain documented Phase 02 acceptance; no unresolved material execution or data-quality blockers. |
| MVP-03 | Laravel integration and durable data. | **Blocked until MVP-02 is accepted.** Then authenticated API, idempotency, recovery and disconnect tests. |
| MVP-04 | Telegram bot for signals, status and authorized controls. | Access control, stale-command handling and notification failure tests. |
| MVP-05 | OpenAI integration in shadow mode. | Structured output validation, budgets, replay and measured comparison with the validated non-AI baseline. |
| MVP-06 | Controlled AI-assisted decision making and semi-automatic workflow. | Measured incremental benefit and verified hard risk gates; demo only until separately approved. |
| MVP-07 | Web dashboard and versioned configuration. | Auditable and reversible reporting and configuration changes. |
| MVP-08 | Measured scale improvements, multiple symbols/accounts and optional MCP. | Load, isolation and failure-recovery tests satisfy agreed targets. |

## CI foundation

CI-02 selectively routes documentation, native verification and full research jobs without weakening the required integration gate. Merged in PR #9; required integration gate preserved. See [CI](CI.md).

## Phase 02 sequence

| Increment | Responsibility | Status at 2026-12-14 |
| --- | --- | --- |
| MVP-02A | Frozen multi-window evaluation. | Merged; historical research baseline, not proven profitable. |
| MVP-02B | Deal-cost reconciliation, spread and entry-slippage audit, tick-model comparison. | Merged; recent real-tick evidence verified, older history gaps remain. |
| MVP-02C | Training-only parameter selection, walk-forward folds and locked final evaluation. | Merged (PR #7, run 26); 144 software checks and 43 native runs passed. No stable positive EMA candidate established. |
| MVP-02D | Dedicated forward-demo operational smoke: permissions, fills/rejections, attached stops, ledger restart, disconnect and uncertain submissions. | Planned; complete before final Phase 02 acceptance. |
| MVP-02E-00 | Compare EUR/USD and gold with the same core and risk ceilings. | Merged in PR #10; 18 native cases passed. |
| MVP-02E-01 | Extended gold research: locked training, forward/final and real-mode diagnostic. | Merged in PR #11; 25 native cases passed; profitability not established. |
| MVP-02E-02 | Reconcile positions and diagnose losses. | Merged in PR #12. |
| MVP-02E-03A | [Observational signal context](MVP-02E-03A.md). | Merged in PR #13; all three workflows passed. |
| MVP-02E-03B | [Fixed H1 ADX25 experiment](MVP-02E-03B.md). | Implemented on research branch; native validation and research verdict pending. |
| MVP-02E-03C–04 | Further filters or independent alternatives only as justified by evidence. | Conditional; not a fixed feature backlog. |
| MVP-02F | Freeze a candidate and validate sustained after-cost profitability and robustness using independent real-tick and forward-demo evidence. | Planned; mandatory business/research gate before MVP-03. |

Gold is the primary research instrument after the comparison; EUR/USD remains the regression comparator. The core stays single-symbol and unchanged. Do not start Laravel, Telegram, dashboard or runtime AI integration while Phase 02 is incomplete. Keep implementation simple; add strategy variants and filters one at a time, retaining only measured improvements. Never increase risk merely to turn negative returns positive.

Technical CI must pass before any merge; negative but valid research results may still pass technical CI. Phase 02 acceptance is a separate, explicit decision based on performance and evidence quality.

No real-money release is authorized by this roadmap. A separate readiness and risk review is required even if Phase 02 succeeds.
