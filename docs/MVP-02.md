# MVP-02 — evidence-first strategy research and acceptance

**2026-12-17 · [Candidate 02](EMA-BODY-FREEZE.md) is frozen for research.** Validate execution delay and spread separately, then collect independent and forward-demo evidence. The 76 simulated gold trades are development evidence only. Phase 02F remains open. See [independent evidence preparation](EMA-BODY-INDEPENDENT.md) for source feasibility and separation from the sealed study.

**Decision date:** 2026-12-14. This is the governing Phase 02 plan; earlier increment documents preserve historical experiment protocols. Current scope is research and demo/tester only. Positive results are empirical evidence, not proof of future profitability.

## Objective and current state

Before developing Laravel, Telegram, dashboards or runtime AI, establish a credible after-cost trading advantage with simple, reliable MQL5 rules. Prefer no trade over a weak trade. Do not compensate for poor performance by increasing risk.

- MVP-01A–D: core, deterministic controls and initial historical integration merged. Dedicated broker execution/restart checks remain in MVP-02D.
- MVP-02A: merged (PR #5); initial frozen three-window evaluation.
- MVP-02B: merged (PR #6, commit 793935f). CI run 23 passed 127 software checks and 24 native runs, including cost reconciliation and three verified recent real-mode comparisons.
- MVP-02C: merged (PR #7, commit fad5a7a). Run 26 passed 144 software checks and 43 native runs. The first selected EMA 12/26 lost USD 76.10 in forward evaluation; no candidate qualified for the second fold or final selection. The engine correctly abstained. Persistent profitability is not established.
- MVP-02E-00: merged (PR #10, commit f8f0879). The 18-run matched comparison passed, with six positive active gold cases and six negative active EUR/USD cases. Real-mode replay was verified for the recent diagnostic; not full-history validation. See [comparison](MVP-02E-00.md).
- MVP-02E-01: merged (PR #11, aabbee8); all 25 gold research runs and the November real-mode diagnostic passed technical evidence checks, but the 93 selected generated evaluation trades lost USD 692.15 across independent accounts. No candidate promoted.
- MVP-02E-02: merged (PR #12, 4fced86); reconciled trade-level loss diagnosis and report generation. The fixed baseline showed directional asymmetry; no filter was approved based on those post-hoc results.
- Older real-tick history remains unavailable in the previously tested 2025 windows; generated fallback is not real-tick validation. Demo execution and sustained positive performance remain unproven.

## CI foundation

CI-02 is a small engineering increment before symbol expansion: documentation-only changes use a lightweight offline check, allowlisted test-only changes use native verification, and trading/risk/configuration/CI changes require the full research suite. The always-run integration gate enforces applicable checks. This is not a change to the financial acceptance criteria. See [CI](CI.md).

## Ordered increments

| Increment | Scope | Deliverable |
| --- | --- | --- |
| 02C | Locked training-only selection, forward folds and final evaluation. | Review completed CI and frozen selection reports; do not promote a candidate merely because CI passes. |
| 02E | Extended gold research, loss diagnosis and small strategy experiments. | Validate the baseline before changing rules; add one testable rule or alternative strategy at a time. |
| 02D | Dedicated operational demo smoke (before 02F). | Verify actual demo fills/rejections, SL/TP, state persistence and restart, disconnect/reconnect, stale signals, duplicate intents and fail-closed uncertain submissions. |
| 02F | Final strategy validation. | Freeze the candidate; collect independent after-cost real-tick and forward-demo evidence, stress tests and explicit acceptance decision. |

The initial 02D operational smoke is not a substitute for the extended 02F forward-demo performance study.

## MVP-02E — controlled strategy improvement

| Step | Experiment | Purpose |
| --- | --- | --- |
| 02E-00 | Compare instruments (merged). | Choose the primary research focus based on matched cost-audited evidence. |
| 02E-01 | [Extended gold research](MVP-02E-01.md). | Lock training-only choices; evaluate broader historical intervals and separate real-mode evidence. |
| 02E-02 | [Analyze losing trades and rejected signals](MVP-02E-02.md). | Identify regimes, hours, spread, volatility and recurring loss patterns before changing rules. |
| 02E-03A | [Observational signal context](MVP-02E-03A.md). | Capture closed-bar M15/H1/H4 features and all evaluated signal outcomes before changing decisions. |
| 02E-03B | [Fixed H1 ADX25 experiment](MVP-02E-03B.md). | Single strength filter; preregistered new intervals and screening decision. |
| 02E-03C–D | Further independent hypotheses only if justified. | H4 direction remains a candidate; subsequent ordering follows new evidence. |
| 02E-04 | Test separate alternative strategies if justified. | Mean reversion and breakout; consider a simple regime selector only if independently validated candidates merit combination. |

These are planned experiments, not pre-approved trading rules. Do not implement all filters at once. Each step needs a frozen baseline, hypothesis, cost-consistent matched comparisons, chronological development and independent evaluation, and documented retain/reject reasoning. Reject additions without meaningful reproducible improvement. Avoid selection based solely on the most favorable observed outcome. No repeated tuning on the final interval.

Use XAU/USD as the primary research instrument and retain EUR/USD as the regression comparator, use the existing MQL5 core and independent risk engine, and reuse existing native CI/reporting. Do not create additional services, a plugin framework, unnecessary abstractions or an AI dependency for these experiments.

## MVP-02F — mandatory acceptance before MVP-03

The following initial research thresholds were agreed on 2026-12-14. Evaluate a frozen strategy with active trades, after realistic trading costs and on independent out-of-sample evidence.

| Criterion | Target |
| --- | --- |
| Net return after all applicable costs | Strictly positive |
| Profit factor | >= 1.3 |
| Sharpe ratio | >= 1 |
| Maximum equity drawdown | <= 5% |
| Completed out-of-sample trades | >= 200 |
| Verified actual real-tick history | 6–12 months |
| Prospective forward-demo study | At least eight weeks |
| Cost robustness | Stress increased commissions, spreads and slippage; document sensitivity and material failures. |
| Regime robustness | Evaluate varied trend, range and volatility conditions; document stability and weaknesses. |
| Operational readiness | MVP-02D complete; no unresolved material execution or risk-control failures. |

Before the final evaluation, specify exact measurement conventions, annualization and sampling for Sharpe, the final date ranges, cost-stress scenarios, and the precise regime evaluation rules. Use equity time series for drawdown and daily portfolio returns for risk-adjusted statistics; do not sum independent-window drawdowns or treat independent deposits as one equity curve. Missing history, inadequate sample sizes, undefined metrics and unavailable evidence must be explicitly classified as incomplete rather than successful. Do not count synthetic fallback ticks toward verified real history. Acquire an appropriate verified data source if the current broker cannot supply sufficient coverage.

Technical CI success and financial/research acceptance are separate. A losing experiment may pass technical CI when correctly executed and reported; it cannot satisfy the positive-performance gate. No trading/no eligible candidate is a legitimate result, but cannot satisfy the active-trade sample or profitability requirement. Preserve all results, including unfavorable ones. Do not revise thresholds after seeing final results. If a candidate fails, return to development with a new reserved evaluation protocol; do not repeatedly optimize against the same final holdout.

MVP-03 is blocked until the owner reviews the complete evidence and explicitly accepts the Phase 02 gate. Even then, real-money trading requires separate authorization and risk review. No profitability guarantee or investment recommendation is implied.

## AI and platform sequencing

Defer Laravel, Telegram, dashboards and runtime AI until Phase 02 acceptance. The future AI baseline comparison starts in MVP-05 shadow mode: market-regime assessment, signal-quality review, economic-news context and post-trade analysis. Evaluate with timestamped inputs, recorded responses, latency and cost, and prospective evidence. Only grant constrained advisory influence after demonstrated incremental value; never allow AI to override deterministic risk rules, issue direct broker orders or increase risk.

## Engineering discipline

- One small, reviewable change per experiment; avoid unnecessary architecture and dependencies.
- All required CI jobs must actually pass before merge; preserve artifacts and exact commit IDs.
- Keep existing strategy and risk defaults unchanged until an approved evidence-based change.
- Separate technical correctness, research profitability and real-money readiness.
- Reuse the current MQL5 execution core and CI-only Python evidence tooling.

See [roadmap](ROADMAP.md), [testing](TESTING.md), [architecture](ARCHITECTURE.md), and [decision log](DECISIONS.md).
