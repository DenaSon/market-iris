# MVP-01C — risk and demo execution

This phase introduces an independent risk gate, protected market-order planning, account exposure checks and a conservative execution/intent ledger. The EA defaults to signal-only. Only explicitly opted-in demo accounts or isolated Strategy Tester simulations can submit orders. No live or contest account execution. No external API or AI.

## Experimental inputs (not investment recommendations)

| Input | Default | Bound |
| --- | --- | --- |
| InpDemoExecution | false | demo or tester only |
| InpRiskPercent | 0.5 | >0 to 1% |
| InpDailyLossPercent | 2 | between risk percentage and 3% |
| InpMaxLots | 0.1 | >0 to 1 |
| InpStopATR | 2 | 1 to 10 |
| InpRewardRatio | 2 | 1 to 5 |
| InpMaxSpreadPoints | 30 | 1 to 100 broker points |
| InpDeviationPoints | 10 | 0 to 30 broker points |
| InpMaxSignalAgeSeconds | 60 | 1 to 60 |
| InpMagic | 20260101 | nonzero |

The account must be flat (no open positions or pending orders anywhere in the account), stricter than the original per-symbol target. Use a dedicated demo account, one chart and one terminal; manual/external trades or separate hosts cannot be synchronized atomically with a broker. Use FOK market orders with attached broker-side SL/TP only; unsupported broker properties, execution types or stops reject entries. No trailing stop, reversal, or position modification in this phase; broker-side protections manage exits.

Risk budget is the lower of configured equity fraction per trade and remaining daily gross-loss budget (broker server midnight, current equity denominator). Negative deal components, including fees and negative cash adjustments, count; winning deals never offset losses. History failure rejects entries. Volume is floored to broker grid and max lot; if minimum lot is too large, no trade. Loss is estimated with OrderCalcProfit at a deviation-adjusted entry, plus a 10% cost buffer; margin and OrderCheck are also required. This is an estimate, not a hard guarantee against gaps, commission, slippage or broker failures. Market execution may ignore requested deviation. No new entries after stale bars, gaps, spread or permission checks fail. Monthly gaps may be conservatively skipped.

## Intent handling

For demos the EA exclusively opens a local FILE_COMMON binary ledger scoped to account login on the same host, records the closed-bar timestamp plus pending status before OrderSend, flushes and reads it back. Account-wide watermark intentionally suppresses same or older timestamps across charts. A confirmed result requires DONE, a deal ID and a visible single position matching magic, direction, volume and attached protections. All other submission outcomes leave the pending record and block further entries. A successful OrderSend boolean alone is insufficient. Changed pre-send quote or state causes rejection without submission.

If TRADE_INTENT_UNRESOLVED appears, disable execution, inspect the broker's positions, orders and deal history, resolve any missing protection manually and verify that no submission is outstanding. Only then, with the EA stopped, may the operator remove the MarketIris-demo-<login>.bin file from the terminal Common Files folder. Never delete it to blindly retry. Account-login collisions between brokers on one host cause conservative blocking; no cross-host distributed lock. The ledger is not a substitute for broker reconciliation. Tester uses an in-memory ledger for isolation, reset per run. Do not copy real account credentials into CI.

## Verification

Native CI now expects 68 assertions, including account-mode policy, configuration bounds, risk budget, lot rounding, stale signals, stop calculations and in-memory intent transitions. It does not execute broker orders or verify live history, margin, disk-failure/restart behavior, real feed or Strategy Tester fills. These are explicit remaining MVP-01D acceptance items. Validate on a dedicated demo account before considering any additional capabilities. Never enable on a real account.

References: [OrderCheck](https://www.mql5.com/en/docs/trading/ordercheck), [OrderSend](https://www.mql5.com/en/docs/trading/ordersend), [OrderCalcProfit](https://www.mql5.com/en/docs/trading/ordercalcprofit).
