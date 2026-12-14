# Execution reliability fix — definitive market-closed rejection

Date: 2026-12-14. Separate prerequisite for MVP-02E-03C. Base: 5a4aff188668ae1e8ea34cc412abb98eeb66bf0a.

## Evidence

Failed regime workflow [49282380841](https://github.com/DenaSon/market-iris/actions/runs/49282380841), artifact 16748737915. All six primary generated native cases ran. The baseline in regime-eval-02 recorded a SELL on 2026-03-17 (server time), outcome UNRESOLVED, reason TRADE_INTENT_UNRESOLVED_10018 and deal 0. The native context has 139 subsequent UNRESOLVED_TRADE_INTENT blocks in the same run. The report correctly failed; this evidence cannot be used to accept or reject the trading hypothesis. Do not remove the unresolved-outcome validation.

MetaQuotes documents 10018 as TRADE_RETCODE_MARKET_CLOSED. OrderSend's boolean alone does not establish a fill. See [return codes](https://www.mql5.com/en/docs/constants/errorswarnings/enum_trade_return_codes), [result structure](https://www.mql5.com/en/docs/constants/structures/mqltraderesult), and [OrderSend](https://www.mql5.com/en/docs/trading/ordersend).

## Narrow recovery

Keep the existing account-wide exclusive intent ledger and all risk, signal, exposure, protected-order and account-mode checks. After sending, only the observed market-closed retcode is eligible for definitive rejection recovery, with zero deal ticket, order ticket, executed volume and external retcode, unchanged account login, account-wide flat state, and connectivity (tester uses its existing simulated mode). Persist the same consumed bar with pending=false through the existing verified ledger transition. Never retry the same signal. If persistence fails or any condition is not met, retain the unresolved path and manual reconciliation. Other server return codes, timeouts, partial fills, connection issues and unconfirmed successful responses remain fail-closed. No generic unlock, reset or retry. Log definitive rejection as BLOCKED / ORDER_SEND_REJECTED_10018 without an entry deal.

## Verification

19 additional native assertions cover exact rejection, contradictory result fields, changed account, exposure, connectivity, timeouts, connection loss, partial/done/unknown results, pending state, same-bar duplicate prevention and eligibility of a newer signal. The complete native suite now expects 100 assertions. Independent PR must pass applicable CI; the previously failing H4 workflow must subsequently be rerun against the corrected source with the original frozen dates, signal parameters, risk and research acceptance policy intact. That replay is required to establish native behavior for the actual observed incident; unit tests do not establish live/demo recovery or authorize real-money trading. Existing results before/after this execution fix must be identified by source revision; do not treat reruns as independent samples. This is a reliability correction, not a financial improvement or an approval of the H4 filter.
