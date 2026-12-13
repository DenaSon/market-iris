#property description "MarketIris configuration, lifecycle, indicators and signal tests."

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

void MI_Fixture(MqlRates &rates[], const int count, const double last_price)
{
   ArrayResize(rates, count);
   ArraySetAsSeries(rates, false);
   for(int i=0; i<count; i++)
   {
      const double price = (i == count-1 ? last_price : 100.0);
      rates[i].time = (datetime)(1700000000 + i*60);
      rates[i].open = price;
      rates[i].high = price+1.0;
      rates[i].low = price-1.0;
      rates[i].close = price;
      rates[i].tick_volume = 1;
      rates[i].spread = 0;
      rates[i].real_volume = 0;
   }
}

void MI_TestSignals(int &failures)
{
   SMarketIrisConfig config;
   string reason;
   bool ok = MI_LoadConfig("TEST", PERIOD_M15, PERIOD_CURRENT, false, config, reason, 2, 3, 2);
   MI_Expect(ok && config.fast_period == 2 && config.slow_period == 3 && config.atr_period == 2,
             "custom_strategy_parameters", failures);
   ok = MI_LoadConfig("TEST", PERIOD_M15, PERIOD_CURRENT, false, config, reason, 3, 3, 2);
   MI_Expect(!ok && reason == "INVALID_STRATEGY_PERIODS", "reject_equal_ema_periods", failures);
   ok = MI_LoadConfig("TEST", PERIOD_M15, PERIOD_CURRENT, false, config, reason, 2, 201, 2);
   MI_Expect(!ok && reason == "INVALID_STRATEGY_PERIODS", "reject_oversized_slow_period", failures);
   ok = MI_LoadConfig("TEST", PERIOD_M15, PERIOD_CURRENT, false, config, reason, 2, 3, 1);
   MI_Expect(!ok && reason == "INVALID_STRATEGY_PERIODS", "reject_invalid_atr_period", failures);

   const int count = MI_RequiredBars(config);
   MI_Expect(count == 17, "bounded_lookback", failures);
   MqlRates rates[];
   SMarketIrisSignal signal;
   MI_Fixture(rates, count, 100.0);
   ok = MI_EvaluateEmaCross(config, rates, signal, reason);
   MI_Expect(ok && signal.action == MI_SIGNAL_NONE && signal.reason == "NO_EMA_CROSS",
             "flat_market_no_action", failures);
   MI_Expect(ok && MathAbs(signal.fast_ema-100.0) < 1e-8 &&
             MathAbs(signal.slow_ema-100.0) < 1e-8 && MathAbs(signal.atr-2.0) < 1e-8,
             "flat_ema_and_atr", failures);

   MI_Fixture(rates, count, 106.0);
   ok = MI_EvaluateEmaCross(config, rates, signal, reason);
   MI_Expect(ok && signal.action == MI_SIGNAL_BUY && signal.reason == "BULLISH_EMA_CROSS",
             "bullish_cross", failures);
   MI_Expect(ok && MathAbs(signal.fast_ema-104.0) < 1e-8 &&
             MathAbs(signal.slow_ema-103.0) < 1e-8 && MathAbs(signal.atr-4.5) < 1e-8,
             "bullish_indicator_values_and_gap_atr", failures);
   const string first_id = signal.id;
   ok = MI_EvaluateEmaCross(config, rates, signal, reason);
   MI_Expect(ok && first_id != "" && signal.id == first_id, "deterministic_signal_id", failures);
   const string old_id = MI_SignalId(config, rates[count-1].time-60);
   MI_Expect(old_id != first_id, "different_bar_different_id", failures);

   rates[count-2].open=104.0;
   rates[count-2].close=104.0;
   rates[count-2].high=105.0;
   rates[count-2].low=103.0;
   ok = MI_EvaluateEmaCross(config, rates, signal, reason);
   MI_Expect(ok && signal.action == MI_SIGNAL_NONE, "no_repeat_without_fresh_cross", failures);

   MI_Fixture(rates, count, 94.0);
   ok = MI_EvaluateEmaCross(config, rates, signal, reason);
   MI_Expect(ok && signal.action == MI_SIGNAL_SELL && signal.reason == "BEARISH_EMA_CROSS",
             "bearish_cross", failures);
   rates[count-1].time = rates[count-2].time;
   ok = MI_EvaluateEmaCross(config, rates, signal, reason);
   MI_Expect(!ok && reason == "INVALID_BAR" && signal.id == "" && signal.action == MI_SIGNAL_NONE,
             "duplicate_bar_rejected_and_signal_cleared", failures);
   MI_Fixture(rates, count, 106.0);
   rates[count-1].high = rates[count-1].low;
   ok = MI_EvaluateEmaCross(config, rates, signal, reason);
   MI_Expect(!ok && reason == "INVALID_BAR", "malformed_ohlc_rejected", failures);
   MI_Fixture(rates, count-1, 106.0);
   ok = MI_EvaluateEmaCross(config, rates, signal, reason);
   MI_Expect(!ok && reason == "INSUFFICIENT_OR_UNORDERED_BARS", "insufficient_history_rejected", failures);
   MI_Fixture(rates, count, 106.0);
   ArraySetAsSeries(rates, true);
   ok = MI_EvaluateEmaCross(config, rates, signal, reason);
   MI_Expect(!ok && reason == "INSUFFICIENT_OR_UNORDERED_BARS", "series_order_rejected", failures);

   CClosedBarGate gate;
   MI_Expect(!gate.ShouldEvaluate(0) && !gate.ShouldEvaluate(100), "prime_without_replay", failures);
   MI_Expect(!gate.ShouldEvaluate(100) && !gate.ShouldEvaluate(90), "same_and_stale_skipped", failures);
   MI_Expect(gate.ShouldEvaluate(160) && gate.ShouldEvaluate(160), "uncommitted_bar_retryable", failures);
   gate.Commit(160);
   MI_Expect(!gate.ShouldEvaluate(160) && gate.ShouldEvaluate(220), "committed_bar_not_repeated", failures);
   gate.Reset();
   MI_Expect(!gate.ShouldEvaluate(160) && gate.ShouldEvaluate(220), "restart_does_not_replay_latest", failures);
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

   MI_TestSignals(failures);

   string summary = StringFormat("SUMMARY total=31 failed=%d", failures);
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
