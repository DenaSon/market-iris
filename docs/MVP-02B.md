# MVP-02B — execution cost and tick-model audit

## Scope and frozen experiment

Retain the three MVP-02A windows, both EMA configurations, signal-only control, M15, USD 10,000 independent deposits, leverage, no-delay fills and all risk settings. Run each of the nine existing cases with generated ticks (Model=0) and again with Every tick based on real ticks (Model=4). Eighteen native tests; no optimization, promotion, live trading or strategy tuning.

## Native audit

The tester-only instrumentation exports actual deal IDs, trade direction, position/order identifiers, time, price, volume and signed profit, commission, swap and fee. Initial funding is separated from trading P/L. Standalone commission operations and other adjustments remain visible. Reconcile signed amounts with native net profit within two cents and validate trade deal count. Match each entry request to its actual deal ID and executed price; report direction-adjusted slippage in broker points (positive = adverse), absolute mean and adverse count. Sample bid/ask spread on observed OnTick callbacks and at requested entries; invalid samples are counted. The trade decision path and order requests are unchanged; no file export in live/demo operation outside Strategy Tester.

Spread/slippage are embedded in executed-price P/L, not extra charges. No-delay tester entry slippage is not measured live slippage; exit slippage is not estimated. The recorded costs are simulated broker charges, not live invoices.

## Tick evidence and limitations

Require native HTML and CSV, same input parameters, fresh log records, matching report/native tick counts, History Quality and real-mode confirmation with evidence of a real tick start before the window end. Preserve missing/discarded tick warnings and indicate partial/unknown coverage. Model 4 may synthesize ticks for gaps; neither History Quality nor a real-tick start date alone proves complete real-tick coverage. The fraction of real ticks is not inferred. No pinned market history snapshot is redistributed or committed; vendor history and compiler version can change. Data provenance comprises broker, resolved symbol, dates, native quality evidence, source commit and model. A licensed reproducible data snapshot is still deferred.

## Acceptance

- 102 existing checks plus 18 new deterministic cost/history evidence tests.
- All 18 native runs pass the unchanged execution and history gates and cost evidence validation; nine matched model comparisons. Negative net returns are valid measurements.
- Per-run native audit CSVs and history evidence, consolidated audit.json, audit.csv, comparison.csv and audit.md.
- No claims of profitability or readiness for real money.
- Remaining: MVP-02C controlled parameter sensitivity and walk-forward selection on training only with new final evaluation windows; MVP-02D dedicated forward-demo smoke, including real observed execution costs. This increment does not establish live fills or complete real-tick coverage.

References: [Tester startup Model](https://www.metatrader5.com/en/terminal/help/start_advanced/start), [deal properties](https://www.mql5.com/en/docs/constants/tradingconstants/dealproperties), [real and generated ticks](https://www.metatrader5.com/en/terminal/help/algotrading/tick_generation), [tester journal](https://www.metatrader5.com/en/terminal/help/algotrading/tester_journal).

## Run 21 remediation: unavailable historical real ticks

All 18 native simulations completed and the new audit rejected missing real data. The nine requested real-mode native journals explicitly reported full-window `no real ticks, every tick generation used`, and their HTML reports reported `0% real ticks`. This is a data-availability blocker, not a strategy failure. Preserve and label those historical results as generated fallback; omit real-vs-generated deltas unless real replay evidence exists. Do not count fallback runs as verified real comparisons. Add a fixed recent diagnostic (2026-12-07 inclusive to 2026-12-12 exclusive), with both models and all three existing scenarios. This is not a new holdout and cannot be used for selection. The strict gate now requires all three recent real-mode runs to have native evidence of real ticks (explicit positive native real-tick label, or native start-date evidence and differing tick count versus the matched generated case). Unknown or unavailable recent data remains a failure, even if all cost reconciliations pass. Historical real-tick validation remains incomplete if fallback persists. Reports survive this gate failure. There are now 24 native runs, 12 paired requested-model results, and 25 cost/history evidence tests (127 total checks). No change to execution, risk or cost reconciliation. If the recent fixture also lacks ticks, a broker/data source with actual tick history is required; do not lower the gate. References: https://www.metatrader5.com/en/terminal/help/algotrading/tester_journal and https://www.metatrader5.com/en/terminal/help/algotrading/tick_generation .
