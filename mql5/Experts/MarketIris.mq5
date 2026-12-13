// Pre-release version is recorded by MI_VERSION in Logger.mqh.
// Market distribution metadata is deferred until a release is planned.
#property description "MarketIris MVP-01C: closed-bar signals and opt-in demo execution."

#include <MarketIris/Config/Config.mqh>
#include <MarketIris/Core/Application.mqh>

input ENUM_TIMEFRAMES InpTimeframe = PERIOD_CURRENT;
input bool InpLogFirstTick = true;
input int InpFastEMA = 9;
input int InpSlowEMA = 21;
input int InpATRPeriod = 14;
input bool InpDemoExecution = false;
input double InpRiskPercent = 0.5;
input double InpDailyLossPercent = 2.0;
input double InpMaxLots = 0.1;
input double InpStopATR = 2.0;
input double InpRewardRatio = 2.0;
input int InpMaxSpreadPoints = 30;
input int InpDeviationPoints = 10;
input int InpMaxSignalAgeSeconds = 60;
input ulong InpMagic = 20260101;

CMarketIrisApp g_app;

int OnInit()
{
   return g_app.Start(_Symbol, _Period, InpTimeframe, InpLogFirstTick,
                      InpFastEMA, InpSlowEMA, InpATRPeriod,
                      InpDemoExecution,InpRiskPercent,InpDailyLossPercent,InpMaxLots,
                      InpStopATR,InpRewardRatio,InpMaxSpreadPoints,InpDeviationPoints,
                      InpMaxSignalAgeSeconds,InpMagic);
}

void OnTick()
{
   g_app.Tick();
}

void OnDeinit(const int reason)
{
   g_app.Stop(reason);
}
