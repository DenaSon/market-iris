# MarketIris

**See Beyond the Market.**

MarketIris is a planned modular, scalable, AI-assisted trading platform, starting with MetaTrader 5 and forex. It will evolve incrementally based on reproducible tests, demo trading and measured user feedback.

**2026-12-17 · [Candidate 02](docs/EMA-BODY-FREEZE.md) is frozen for research.** Validate execution delay and spread separately, then collect independent and forward-demo evidence. The 76 simulated gold trades are development evidence only. Phase 02F remains open.

> **Earlier milestone (2026-12-14)** MQL5 core, MVP-02A–C, CI-02 and MVP-02E-00 are merged. Instrument-comparison run 5 passed 18 native runs; gold was positive in all six active cases, EUR/USD negative. Recent real-mode evidence was verified for both instruments, but full historical real-tick coverage and sustained profitability remain unproven. Gold is now the primary research instrument; EUR/USD remains the regression comparator. Signal-only remains the default; demo/tester only during development.

## Current development priority

**Evidence before platform expansion.** Complete [Phase 02](docs/MVP-02.md): validate demo execution, improve trading rules through small controlled experiments, then demonstrate credible positive after-cost performance and robustness using independent historical and forward-demo evidence. Laravel, Telegram, web dashboard and runtime AI integration are deferred until the Phase 02 gate is satisfied. No guarantee of future profit and no real-money authorization.

## Architecture

```mermaid
flowchart LR
  Broker[Broker] <--> MT5[MetaTrader 5]
  MT5 <--> EA[MQL5 Expert Advisor]
  EA <-->|Future authenticated API| Laravel[Laravel control plane]
  Laravel <--> AI[OpenAI API]
  Laravel <--> TG[Telegram bot]
  Laravel <--> Web[Web dashboard]
  Laravel <--> DB[(PostgreSQL and Redis)]
```

The initial release implements only the MQL5 Expert Advisor. Future services are not required to run the core. Risk checks and order execution remain under deterministic rules in the Expert Advisor, not the language model.

## Planned operating modes

| Mode | Behavior |
| --- | --- |
| Signal | Generate signals without submitting orders. |
| Semi-automatic | Submit an eligible order only after authorized, time-limited approval and fresh risk checks. |
| Autonomous | Submit eligible orders within configured risk limits. Demo only during MVP development. |

## Technology choices

- MQL5 / MetaTrader 5: market data, strategy, risk, execution, testing.
- Laravel: future management API, configuration, reporting and AI integration.
- OpenAI Responses API: future advisory analysis with structured responses.
- Telegram / Nutgram, Livewire / Mary UI / Tailwind CSS: future interfaces.
- PostgreSQL, Redis, Docker: future backend infrastructure.
- Windows VPS: proposed MetaTrader runtime when remote hosting is needed.
- GitHub Actions: selective documentation/native verification/research stages with a required integration gate.

Python is used only for isolated CI research/evidence tooling; it is not a production runtime dependency. Django, BaaS, ONNX, dedicated model training, GPU hosting and microservices remain out of scope unless measured requirements justify them. MCP is optional, not a launch dependency.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Development roadmap](docs/ROADMAP.md)
- [MVP-01 specification](docs/MVP-01.md)
- [MVP-01A installation and smoke tests](docs/MVP-01A.md)
- [MVP-01B signal engine](docs/MVP-01B.md)
- [MVP-01C risk and demo execution](docs/MVP-01C.md)
- [MVP-01D historical integration and backtest](docs/MVP-01D.md)
- [MVP-02 research and acceptance plan](docs/MVP-02.md)
- [MVP-02A historical evaluation](docs/MVP-02A.md)
- [MVP-02B costs and tick evidence](docs/MVP-02B.md)
- [MVP-02C walk-forward research](docs/MVP-02C.md)
- [MVP-02E-00 instrument comparison](docs/MVP-02E-00.md)
- [MVP-02E-01 extended gold research](docs/MVP-02E-01.md)
- [Testing and evaluation](docs/TESTING.md)
- [Automated verification](docs/CI.md)
- [Decision log](docs/DECISIONS.md)
- [Security policy](SECURITY.md)

## Getting started

The MQL5 foundation source is in `mql5/`. Follow the [MVP-01A installation guide](docs/MVP-01A.md) to compile and exercise the non-trading Expert Advisor and test script in a demo terminal. No compiled release is provided. The EMA crossover strategy is an experimental configurable test baseline; production strategy, symbol, timeframe, broker and risk settings remain to be agreed.

## License

Public visibility does not grant an open-source license. No license has been selected yet; a license decision is required before inviting third-party code contributions.
