# MVP-01A — MQL5 foundation

## Scope and implementation

This increment introduces a non-trading Expert Advisor, a validated configuration module, a small application lifecycle coordinator, structured terminal logging, and a native MQL5 smoke-test script. No market strategy, signal engine, execution or position management is implemented yet. It cannot place, modify or close an order.

- `InpTimeframe`: current chart timeframe by default, or an explicit supported timeframe.
- `InpLogFirstTick`: emit one diagnostic event on the first tick of each initialization.
- Symbol is the attached chart symbol. There is no fixed instrument, strategy or broker assumption.
- The terminal journal supplies timestamps; events carry version, configuration schema version, severity, symbol, timeframe and reason.
- Initialization failure returns `INIT_PARAMETERS_INCORRECT`. No processing occurs before successful initialization or after deinitialization.

## Install on MetaTrader 5

Use a demo terminal. From MT5 select File > Open Data Folder, then:

1. Copy the contents of repository `mql5/Include/` to terminal `MQL5/Include/`.
2. Copy `mql5/Experts/MarketIris.mq5` to terminal `MQL5/Experts/`.
3. Copy `mql5/Tests/MarketIrisConfigTests.mq5` to terminal `MQL5/Scripts/`.
4. In MetaEditor compile both MQ5 files individually (F7). Inspect errors and warnings; target is zero errors and zero warnings.
5. Refresh Navigator in MT5. Attach MarketIris to a demo chart; no DLL or WebRequest permission is required and algorithmic trading may remain disabled.

## Acceptance checks

| Check | Expected result |
| --- | --- |
| Compile EA and test script | Zero errors and warnings |
| Run test script on demo chart | Journal includes nine PASS cases and SUMMARY total=9 failed=0 |
| Attach with default inputs | INIT_OK with DIAGNOSTIC_ONLY_NO_TRADING and resolved chart timeframe |
| First tick while market is active | One FIRST_TICK log only per initialization |
| Disable first-tick logging and reinitialize | INIT_OK, no FIRST_TICK log |
| Select explicit timeframe and reinitialize | INIT_OK with selected timeframe |
| Remove EA | DEINIT event |
| Observe orders and positions | No changes caused by MarketIris |
| Strategy Tester basic smoke run | EA starts and stops; zero deals/orders generated |

## Verification status

Native MetaEditor compilation, script execution and terminal/tester smoke tests require a MetaTrader installation. They have not been performed by the authoring environment. Do not mark this phase validated until the actual results are recorded.

## Next increments

- MVP-01B: closed-bar market data, one agreed strategy and signal generation.
- MVP-01C: independent risk and demo-only execution controls.
- MVP-01D: integration testing and initial backtest.

Keep Laravel, Telegram, OpenAI and MCP outside this increment. Strategy, symbol and actual risk settings remain undecided.
