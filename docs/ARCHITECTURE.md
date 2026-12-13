# Architecture

Status: proposed baseline, subject to iterative validation.

## 1. Trading core (MQL5)

| Module | Responsibility |
| --- | --- |
| Market Data | Normalize symbol properties, closed-bar data, timestamps and current quotes. |
| Strategy Engine | Evaluate versioned strategy rules without submitting orders. |
| Signal Engine | Produce typed signals or no-action results, with unique IDs and expiry. |
| Risk Engine | Check volume, stop distance, exposure, spread, loss limits and trading permission. |
| Execution Engine | Validate and submit orders; inspect broker results and reconcile uncertain outcomes. |
| Position Manager | Track EA-owned positions, manage exits and recover state after restart. |
| Configuration | Validate input parameters, defaults and configuration versions. |
| Audit Log | Record decisions, rejection reasons, execution outcomes and configuration versions. |

Target source layout (partially implemented through MVP-01C):

```text
mql5/
  Experts/MarketIris.mq5
  Include/MarketIris/
    Core/
    MarketData/
    Strategy/
    Signals/
    Risk/
    Execution/
    Positions/
    Config/
    Logging/
  Tests/
  Presets/
```

The core implements the Expert Advisor, Core, Config, Logging, MarketData, Strategy and Signals modules, plus a native test script. The experimental EMA strategy is separate from application orchestration; see [MVP-01B](MVP-01B.md). Risk, Execution and account Exposure checks are added in MVP-01C; see [MVP-01C](MVP-01C.md) for limitations. Remaining capabilities are intentionally not scaffolded with empty implementations.

Strategy output must not bypass the risk engine. The execution layer must check live market conditions again immediately before submitting orders. Account mode (netting or hedging), broker-specific lot steps, stop levels and order filling modes must be handled explicitly. Position ownership must be unambiguous; in netting mode, mixed ownership on the same symbol must be rejected or handled by an explicitly tested policy.

## 2. Future Laravel control plane

A modular monolith manages accounts, authorized devices, configuration profiles, signals, trade history, notifications, AI provider settings, usage budgets and reports. PostgreSQL stores durable records; Redis supports queues and cache. The EA communicates with the backend using authenticated HTTPS and versioned contracts.

Proposed API responsibilities: heartbeat, telemetry, signal publication, configuration retrieval, approval commands and acknowledgements. Define payload schemas before integration. Use idempotency keys, command expiry, account binding, replay protection and bounded retry behavior. Network failure must not block local position protection; new externally dependent entries must fail closed.

## 3. Future AI layer

The provider adapter receives timestamped market context, strategy version and approved configuration. It returns a schema-validated advisory result (e.g. accept/reject/abstain, reason codes, score and expiry). Scores are not probabilities unless calibrated. No AI output may override hard risk limits. Use bounded timeouts, spending limits, model/prompt versioning and recorded outputs. Keep credentials server-side. Initially run AI in shadow mode; compare against the non-AI baseline before granting decision influence.

MCP may later expose narrowly scoped read-only tools. Any write capability requires separate authorization and enforcement by the trading core.

## 4. Interfaces and deployment

Telegram will provide signals, reports and authorized controls. The web panel will manage configuration and analytics later. The MQL5 runtime is separate from the backend deployment. Start with one demo account and symbol; add accounts and workers only after measuring load and reliability.
