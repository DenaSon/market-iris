// Pre-release version is recorded by MI_VERSION in Logger.mqh.
// Market distribution metadata is deferred until a release is planned.
#property description "MarketIris MVP-01D: closed-bar signals, demo execution and tester reporting."

#include <MarketIris/Config/Config.mqh>
#include <MarketIris/Core/Application.mqh>
#include <MarketIris/Testing/TesterReport.mqh>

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
input string InpBacktestRunId = ""; // Optional local tester-only report identifier.
input bool InpResearchContext = false; // Observational, non-optimization tester only.
input bool InpResearchAdxFilter = false; // Fixed H1 ADX25 experiment; tester only.
input bool InpResearchBreakoutFilter = false; // Fixed M15 breakout20 experiment; tester only.

CMarketIrisApp g_app;
long g_tester_ticks=0;
datetime g_first_tick=0;
datetime g_last_tick=0;

int OnInit()
{
   MI_AuditStart(InpBacktestRunId);
   g_tester_ticks=0;
   g_first_tick=0;
   g_last_tick=0;
   if(MQLInfoInteger(MQL_TESTER) && InpBacktestRunId!="" && !MI_ValidRunId(InpBacktestRunId))
      return INIT_PARAMETERS_INCORRECT;
   if(InpResearchAdxFilter && (!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION) ||
      !InpResearchContext || !InpDemoExecution || !MI_ValidRunId(InpBacktestRunId)))
      return INIT_PARAMETERS_INCORRECT;
   if(InpResearchBreakoutFilter && (!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION) ||
      !InpResearchContext || !InpDemoExecution || InpResearchAdxFilter || !MI_ValidRunId(InpBacktestRunId) ||
      (InpTimeframe!=PERIOD_M15 && !(InpTimeframe==PERIOD_CURRENT && _Period==PERIOD_M15)) ||
      InpFastEMA!=9 || InpSlowEMA!=21 || InpATRPeriod!=14))
      return INIT_PARAMETERS_INCORRECT;
   MI_ContextStart(InpBacktestRunId,InpResearchContext,InpResearchAdxFilter,InpResearchBreakoutFilter);
   return g_app.Start(_Symbol, _Period, InpTimeframe, InpLogFirstTick,
                      InpFastEMA, InpSlowEMA, InpATRPeriod,
                      InpDemoExecution,InpRiskPercent,InpDailyLossPercent,InpMaxLots,
                      InpStopATR,InpRewardRatio,InpMaxSpreadPoints,InpDeviationPoints,
                      InpMaxSignalAgeSeconds,InpMagic);
}

void OnTick()
{
   if(MQLInfoInteger(MQL_TESTER) && InpBacktestRunId!="")
   {
      const datetime now=TimeCurrent();
      if(g_tester_ticks==0) g_first_tick=now;
      g_last_tick=now;
      g_tester_ticks++;
      MI_AuditTick();
   }
   g_app.Tick();
}

void OnDeinit(const int reason)
{
   g_app.Stop(reason);
   MI_ContextClose();
}

double OnTester()
{
   if(MQLInfoInteger(MQL_TESTER) && !MQLInfoInteger(MQL_OPTIMIZATION) &&
      MI_ValidRunId(InpBacktestRunId) && !MI_AuditExport(InpBacktestRunId))
      Print("[MarketIris] TESTER_AUDIT_EXPORT_FAILED ",InpBacktestRunId);
   if(!MI_ContextExport(InpBacktestRunId))
      Print("[MarketIris] TESTER_CONTEXT_EXPORT_FAILED ",InpBacktestRunId);
   return MI_ExportTesterReport(InpBacktestRunId,InpDemoExecution,
                                InpFastEMA,InpSlowEMA,InpATRPeriod,InpRiskPercent,
                                InpDailyLossPercent,InpMaxLots,InpStopATR,
                                InpRewardRatio,InpMaxSpreadPoints,InpDeviationPoints,
                                InpMaxSignalAgeSeconds,g_tester_ticks,g_first_tick,g_last_tick,InpResearchAdxFilter,InpResearchBreakoutFilter);
}
