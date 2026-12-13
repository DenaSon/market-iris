#property description "MarketIris configuration and lifecycle smoke tests."

#include <MarketIris/Config/Config.mqh>
#include <MarketIris/Core/Application.mqh>

void MI_Expect(const bool condition, const string name, int &failures)
{
   if(condition)
      Print("[MarketIrisTest] PASS ", name);
   else
   {
      Print("[MarketIrisTest] FAIL ", name);
      failures++;
   }
}

void OnStart()
{
   int failures = 0;
   SMarketIrisConfig config;
   string reason;
   bool ok = MI_LoadConfig("TEST", PERIOD_M15, PERIOD_CURRENT, true, config, reason);
   MI_Expect(ok && config.symbol == "TEST" && config.timeframe == PERIOD_M15 &&
             config.log_first_tick && reason == "", "resolve_current", failures);

   ok = MI_LoadConfig("TEST", PERIOD_M15, PERIOD_H1, false, config, reason);
   MI_Expect(ok && config.timeframe == PERIOD_H1 && !config.log_first_tick,
             "explicit_timeframe", failures);

   ok = MI_LoadConfig("", PERIOD_M15, PERIOD_CURRENT, true, config, reason);
   MI_Expect(!ok && reason == "EMPTY_SYMBOL", "reject_empty_symbol", failures);

   ok = MI_LoadConfig("TEST", PERIOD_M15, (ENUM_TIMEFRAMES)999, true, config, reason);
   MI_Expect(!ok && reason == "INVALID_TIMEFRAME", "reject_invalid_timeframe", failures);

   ok = MI_LoadConfig("TEST", PERIOD_CURRENT, PERIOD_CURRENT, true, config, reason);
   MI_Expect(!ok && reason == "INVALID_TIMEFRAME", "reject_unresolved_current", failures);

   ok = MI_LoadConfig("TEST", PERIOD_M15, PERIOD_MN1, false, config, reason);
   MI_Expect(ok && config.timeframe == PERIOD_MN1 && reason == "",
             "valid_monthly_and_clear_reason", failures);

   CMarketIrisApp app;
   app.Tick();
   MI_Expect(app.Start("", PERIOD_M15, PERIOD_CURRENT, false) == INIT_PARAMETERS_INCORRECT,
             "reject_invalid_start", failures);
   app.Tick();
   app.Stop(0);
   MI_Expect(app.Start("TEST", PERIOD_M15, PERIOD_CURRENT, false) == INIT_SUCCEEDED,
             "valid_start", failures);
   app.Tick();
   app.Tick();
   app.Stop(0);
   MI_Expect(app.Start("TEST", PERIOD_M15, PERIOD_H1, false) == INIT_SUCCEEDED,
             "restart", failures);
   app.Stop(0);

   string summary = StringFormat("SUMMARY total=9 failed=%d", failures);
   Print("[MarketIrisTest] ", summary);
   int handle = FileOpen("marketiris-test-result.txt", FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(handle == INVALID_HANDLE)
   {
      Print("[MarketIrisTest] ERROR result file unavailable: ", GetLastError());
      return;
   }
   FileWriteString(handle, summary);
   FileClose(handle);
}
