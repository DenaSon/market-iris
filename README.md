# MarketIris

**See Beyond the Market.**

MarketIris is a planned modular, scalable, AI-assisted trading platform, starting with MetaTrader 5 and forex. It will evolve incrementally based on reproducible tests, demo trading and measured user feedback.

> Status: MVP-01C adds opt-in demo/Strategy Tester execution and risk controls; signal-only remains the default. MVP-01D adds historical integration and reporting; the initial matrix and dedicated demo checks still require actual successful runs. No profitability or accuracy claims are made. Trading involves risk; use demo accounts during development.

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
- GitHub Actions: CI, with MQL5 compilation and tester automation subject to runner validation.

Python, Django, BaaS, ONNX, dedicated model training, GPU hosting and microservices are out of scope unless measured requirements justify them. MCP is optional, not a launch dependency.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Development roadmap](docs/ROADMAP.md)
- [MVP-01 specification](docs/MVP-01.md)
- [MVP-01A installation and smoke tests](docs/MVP-01A.md)
- [MVP-01B signal engine](docs/MVP-01B.md)
- [MVP-01C risk and demo execution](docs/MVP-01C.md)
- [MVP-01D historical integration and backtest](docs/MVP-01D.md)
- [Testing and evaluation](docs/TESTING.md)
- [Automated verification](docs/CI.md)
- [Decision log](docs/DECISIONS.md)
- [Security policy](SECURITY.md)

## Getting started

The MQL5 foundation source is in `mql5/`. Follow the [MVP-01A installation guide](docs/MVP-01A.md) to compile and exercise the non-trading Expert Advisor and test script in a demo terminal. No compiled release is provided. The EMA crossover strategy is an experimental configurable test baseline; production strategy, symbol, timeframe, broker and risk settings remain to be agreed.

## License

Public visibility does not grant an open-source license. No license has been selected yet; a license decision is required before inviting third-party code contributions.
