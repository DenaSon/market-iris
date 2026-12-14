# MVP-02E-05A — Price behavior event study

Date: 2026-12-14. Base: 839ea793cb4f7b16b73eb82996e356ac82141d09. Scope: offline discovery only. No trading logic, inputs, execution, risk, or CI policy changes.

## Question and evidence

Does EMA crossover provide useful timing? Is a price-action event without EMA a better candidate for a separately preregistered experiment? Prior EMA parameter selection, ADX25, H4 location and EMA+breakout research did not establish an edge. Breakout V1 was rejected despite lower absolute drawdown. Investigate price behavior on all evaluated candles, including those without an executed signal.

### Source manifest

Use exactly one generated baseline context per nonoverlapping evaluation window. Matched signal-only contexts are used only for parity validation; never add them as independent observations. Training, diagnostic real/generated pairs, and alternative candidates are excluded. All dates below have been observed previously and are development data, not a new holdout.

| Artifact ID | Evaluation windows | SHA-256 of downloaded archive |
| --- | --- | --- |
| 16757373093 | wf-forward-01, wf-forward-02, wf-final | e0fbc28dbdaf753c1815aed8ef7473cfbe43ee3b6e0fa1198470f39f57346985 |
| 16757397845 | adx-eval-01, adx-eval-02, adx-eval-03 | 86726003c9becb3570bfccc872754b14f30ca414b50a0fb69f4489ded464c00e |
| 16757247967 | regime-eval-01, regime-eval-02, regime-eval-03 | 5717d710a47df6de18065e6a5293e537d39fd596e46d5a1b6a3b8cc0dede8061 |
| 16766022349 | breakout-eval-01, breakout-eval-02, breakout-eval-03 | b004cd91129894949cb1cdda87d297e02965dc8f8afa6b3ff05617a0fbcbdf37 |

Source runs: 49299759340 and 49312704441. Archive retention is limited; preserve source archives separately for future reproduction. For each window read runs/XAUUSD/generated/<window>/baseline/signal-context.csv, signal-context-counts.csv, audit-deals.csv, audit-fills.csv, matched signal-only context, and parent summary.json.

## Quality and reconstruction

44,082 chronological evaluated M15 bars; all M15 status READY, timestamps match bar, decision >= bar close, OHLC valid; baseline and matched signal-only raw signal identity, quote and M15 feature columns equal. Native run ID, counts and action totals reconcile. 43,842 bars with 20 previous observed rows exactly reproduce native prior high and low (absolute tolerance 1e-8); the first 20 rows per window excluded from this check. 0 mismatches. 43,592 bars have positive ATR, valid quote and decision exactly at the nominal close. 473 discontinuities (non-900-second steps) across the 12 windows; exclude forward paths across any discontinuity rather than interpolate. Native generated data is not actual real-tick evidence.

| Window | Start inclusive | End exclusive | Bars | EMA signals | Fresh breaks | Failed breaks | Pullbacks |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| breakout-eval-01 | 2024-01-08 | 2024-03-30 | 5405 | 269 | 387 | 122 | 13 |
| breakout-eval-02 | 2024-04-08 | 2024-06-29 | 5454 | 237 | 407 | 147 | 12 |
| breakout-eval-03 | 2024-07-08 | 2024-09-28 | 5505 | 257 | 429 | 129 | 15 |
| wf-forward-01 | 2025-06-02 | 2025-06-28 | 1824 | 77 | 120 | 36 | 9 |
| wf-forward-02 | 2025-09-01 | 2025-09-27 | 1828 | 85 | 129 | 35 | 4 |
| wf-final | 2025-10-06 | 2025-11-01 | 1839 | 71 | 139 | 35 | 7 |
| regime-eval-01 | 2025-11-03 | 2025-12-27 | 3542 | 155 | 247 | 73 | 8 |
| adx-eval-01 | 2026-01-05 | 2026-02-28 | 3657 | 163 | 239 | 66 | 11 |
| regime-eval-02 | 2026-03-02 | 2026-04-25 | 3587 | 186 | 243 | 81 | 11 |
| adx-eval-02 | 2026-05-04 | 2026-06-27 | 3653 | 156 | 276 | 95 | 11 |
| regime-eval-03 | 2026-06-29 | 2026-08-29 | 4123 | 173 | 303 | 83 | 7 |
| adx-eval-03 | 2026-09-07 | 2026-10-31 | 3665 | 174 | 287 | 98 | 13 |
| Total | | | 44082 | 2003 | 3206 | 1000 | 121 |

## Event definitions (exploratory, fixed before computing these results)

At closed bar t let H and L be the high and low of exactly the preceding 20 bars, excluding t. Break direction B(t)=+1 if close >= H and close > L; -1 if close <= L and close < H; otherwise zero. Exclude ambiguous both-edge bar. Fresh breakout: B(t) nonzero and differs from B(t-1), adjacent bars exactly 900 seconds apart and both prior ranges reconstructed. EMA: native action BUY/SELL. EMA+breakout: native action agrees with B(t), no freshness requirement.

Failed breakout: a fresh breakout at t-1; t is contiguous and closes strictly inside the range [L(t-1),H(t-1)]; signal opposite breakout direction at t. Pullback: a fresh breakout at t-2; t-1 and t contiguous; for buy, H(t-2) <= close(t-1) < close(t-2), then close(t) >= high(t-1); for sell, L(t-2) >= close(t-1) > close(t-2), then close(t) <= low(t-1). This is one specific three-bar pattern, not a general Brooks strategy or an optimized definition.

Use event bar t only if prior range reconstructed and decision quote READY, positive ATR14, positive bid, ask >= bid and decision exactly t+900 seconds. Evaluate h=4,8,16 bars ahead (8 primary); require every intermediate timestamp contiguous and valid ending decision quote under the same conditions. Normalize by entry M15 ATR14. Buy spread-adjusted response=(future bid-entry ask)/ATR; sell=(entry bid-future ask)/ATR. Raw response=side*(future bid-entry bid)/ATR. This is a quote-to-quote observation, NOT a portfolio trade backtest: no commissions, swaps, slippage, stop/target, position sizing, exposure, or daily limits. MFE/MAE are nonnegative maximum favorable/adverse bid excursions over future bars t+1..t+h relative to entry bid, normalized by entry ATR; ask intrabar unavailable. No intrabar stop ordering inferred.

## Main results

Mean spread-adjusted response at 2h, after observed spread but before other costs; MFE/MAE bid-only; positive share is response >0, not strategy win rate.

| Family | n | Mean ATR | Raw mean ATR | Positive share | MFE | MAE | Positive windows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| EMA | 1839 | -0.0592 | -0.0246 | 46.71% | 1.8536 | 1.8344 | 4/12 |
| Fresh breakout | 3007 | -0.0946 | -0.0629 | 47.46% | 1.8532 | 1.8713 | 5/12 |
| EMA+breakout | 400 | -0.2186 | -0.1835 | 46.75% | 1.9396 | 2.0723 | 6/12 |
| Failed breakout | 951 | +0.0467 | +0.0790 | 50.16% | 1.7883 | 1.7249 | 6/12 |
| Pullback | 113 | +0.1952 | +0.2255 | 55.75% | 1.9695 | 1.4724 | 7/12 |

| Family | 1h n / mean ATR | 2h n / mean ATR | 4h n / mean ATR |
| --- | --- | --- | --- |
| EMA | 1910 / -0.0645 | 1839 / -0.0592 | 1708 / -0.0581 |
| Fresh breakout | 3106 / -0.0642 | 3007 / -0.0946 | 2843 / -0.0279 |
| EMA+breakout | 409 / -0.1173 | 400 / -0.2186 | 388 / -0.1561 |
| Failed breakout | 968 / -0.0263 | 951 / +0.0467 | 899 / -0.1792 |
| Pullback | 116 / +0.1053 | 113 / +0.1952 | 106 / +0.3466 |

### Stability by window (2h mean ATR)

| Window | EMA | Breakout | EMA+breakout | Failed | Pullback | Pullback n |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| breakout-eval-01 | 0.0047 | -0.3856 | 0.2575 | 0.3043 | -1.8435 | 12 |
| breakout-eval-02 | -0.2679 | -0.1825 | -0.5888 | -0.0426 | 0.8122 | 11 |
| breakout-eval-03 | -0.1753 | -0.2693 | -1.2932 | 0.0991 | -0.2240 | 14 |
| wf-forward-01 | -0.0437 | -0.0595 | 0.4123 | -0.2406 | 0.6536 | 9 |
| wf-forward-02 | -0.0055 | 0.2097 | 0.1862 | -0.1778 | 1.4311 | 4 |
| wf-final | -0.3774 | 0.2548 | -0.7330 | -0.6755 | 1.5389 | 7 |
| regime-eval-01 | 0.0980 | -0.1836 | -0.2982 | 0.4940 | -0.4154 | 8 |
| adx-eval-01 | 0.2236 | 0.0292 | -0.4065 | 0.0744 | 0.4072 | 10 |
| regime-eval-02 | -0.0075 | -0.0437 | -0.2782 | 0.0105 | -0.4459 | 8 |
| adx-eval-02 | -0.0290 | 0.0806 | 0.4516 | -0.0385 | 0.8168 | 11 |
| regime-eval-03 | 0.0196 | 0.1872 | 0.4598 | -0.2602 | -0.5927 | 6 |
| adx-eval-03 | -0.1561 | -0.1462 | 0.0101 | 0.2517 | 1.0305 | 13 |

Pullback by year: 2024 n=37 mean -0.4412, 2025 n=28 +0.6806, 2026 n=48 +0.4027. Buy n=71 +0.0228, sell n=42 +0.4868. Do not select direction based on these results.

### Dependence and uncertainty

Events can overlap within and across families; neither event counts nor paired cases are independent trading samples. Sensitivity: within each window and family sort by event time, greedily keep first event whose start >= previous retained end (7200s). Means (n): EMA -0.0327 (1341), fresh breakout -0.1362 (1979), EMA+breakout -0.2289 (383), failed +0.0160 (810), pullback +0.1996 (109). Positive windows respectively 6,3,6,6,7. Approximate exploratory 95% percentile bootstrap intervals for primary means, 10,000 replicates, NumPy default_rng seed 20261214, families in alphabetical order, windows in data insertion order as supplied in source manifest. Broker-server Monday-Sunday weeks within each window, sampling weeks with replacement separately within windows; include weeks having eligible observations in any family, zeros for absent family, combine sums/counts. Results: fresh breakout [-0.1875,-0.0004], EMA [-0.1385,+0.0240], EMA+breakout [-0.4778,+0.0331], failed [-0.1230,+0.2169], pullback [-0.1615,+0.5775]. All 10,000 defined. Approximate dependence adjustment only; no multiplicity correction, not confirmatory inference. Pullback interval includes zero and performance reverses in 2024.

## EMA timing

Among 1,843 EMA signals with reconstructed prior range and eight preceding contiguous bars, search for most recent same-direction fresh breakout from t-8 through t. 346 (18.77%) coincide, 154 (8.36%) follow a fresh breakout by 1–8 bars, 1,343 (72.87%) have no same-direction fresh breakout in that interval. 378 coincide with any same-direction breakout (fresh or repeated). Median lag among the 500 matched events is zero. This does not support a blanket explanation that EMA entries are simply delayed breakouts. It cannot establish causal timing advantage.

## Actual baseline trades

Reconstruct positions from native buy/sell deals only (exclude balance), one entry and one exit per position, entry ticket links exactly to audit-fills and CONFIRMED context. Sum profit+commission+swap+fee by position; count and net reconcile to every native summary. 916 positions, -1474.38 USD total (independent deposits, not a continuous account). Buy 444, +455.78 USD, expectancy +1.03, after-cost PF 1.0424; sell 472, -1930.16 USD, expectancy -4.09, PF 0.8417. Directional asymmetry is exploratory and insufficient to authorize a buy-only system. The pullback event observation has the opposite directional ordering, demonstrating that direction effects may be pattern dependent.

## Decision and next step

No strategy acceptance. Do not advance standalone fresh breakout or immediate EMA+breakout based on this study. Failed breakout has a weak and horizon-sensitive mean. Pullback is the sole suggested lead for 05B because its observed mean is positive at all three horizons and after within-family overlap removal; counterevidence is small sample, 2024 negative, and interval spanning zero. Do not implement as a trade strategy yet. In 05B, specify an independent observational validation with the exact three-bar definition, fixed 2h primary horizon, separate buy/sell reporting and no retuning; freeze sufficient new history before seeing results, verify availability and costs, and define adequacy/stability/uncertainty criteria. If adequate new data cannot be obtained, mark INCONCLUSIVE. Only passing independent evidence would justify a native candidate test. All MVP-02F requirements remain unchanged. No live or demo authorization.
