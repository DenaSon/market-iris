// Pre-release version is recorded by MI_VERSION in Logger.mqh.
// Market distribution metadata is deferred until a release is planned.
#property description "MarketIris MVP-01B: closed-bar signals; no trading."

#include <MarketIris/Config/Config.mqh>
#include <MarketIris/Core/Application.mqh>

input ENUM_TIMEFRAMES InpTimeframe = PERIOD_CURRENT;
input bool InpLogFirstTick = true;
input int InpFastEMA = 9;
input int InpSlowEMA = 21;
input int InpATRPeriod = 14;

CMarketIrisApp g_app;

int OnInit()
{
   return g_app.Start(_Symbol, _Period, InpTimeframe, InpLogFirstTick,
                      InpFastEMA, InpSlowEMA, InpATRPeriod);
}

void OnTick()
{
   g_app.Tick();
}

void OnDeinit(const int reason)
{
   g_app.Stop(reason);
}
