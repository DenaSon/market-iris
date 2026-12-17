#property description "MarketIris configuration, lifecycle, indicators and signal tests."

#include <MarketIris/Config/Config.mqh>
#include <MarketIris/Core/Application.mqh>
#include <MarketIris/Strategy/BodyShadow.mqh>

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

void MI_TestRisk(int &failures)
{
   SMIRiskConfig risk;
   string reason;
   bool ok=MI_LoadRiskConfig(risk,reason);
   MI_Expect(ok && !risk.demo_execution,"default_signal_only",failures);
   MI_Expect(!MI_ExecutionAllowed(false,true,ACCOUNT_TRADE_MODE_DEMO),"disabled_even_in_tester",failures);
   MI_Expect(!MI_ExecutionAllowed(true,false,ACCOUNT_TRADE_MODE_REAL),"real_account_blocked",failures);
   MI_Expect(!MI_ExecutionAllowed(true,false,ACCOUNT_TRADE_MODE_CONTEST),"contest_account_blocked",failures);
   MI_Expect(MI_ExecutionAllowed(true,false,ACCOUNT_TRADE_MODE_DEMO),"demo_allowed",failures);
   MI_Expect(MI_ExecutionAllowed(true,true,ACCOUNT_TRADE_MODE_REAL),"simulation_allowed",failures);
   MI_Expect(!MI_LoadRiskConfig(risk,reason,true,1.1),"risk_hard_cap",failures);
   MI_Expect(!MI_LoadRiskConfig(risk,reason,true,0.5,0.2),"daily_below_trade_risk",failures);
   MI_Expect(!MI_LoadRiskConfig(risk,reason,true,0.5,3.1),"daily_hard_cap",failures);
   MI_Expect(!MI_LoadRiskConfig(risk,reason,true,0.5,2.0,1.1),"lot_hard_cap",failures);
   MI_Expect(!MI_LoadRiskConfig(risk,reason,true,0.5,2.0,0.1,0.5),"stop_multiplier_invalid",failures);
   MI_Expect(MI_LoadRiskConfig(risk,reason),"restore_risk_defaults",failures);
   MI_Expect(MathAbs(MI_RiskBudget(1000,0,risk)-5)<1e-8,"trade_risk_budget",failures);
   MI_Expect(MathAbs(MI_RiskBudget(1000,18,risk)-2)<1e-8,"remaining_daily_budget",failures);
   MI_Expect(MI_RiskBudget(1000,20,risk)==0,"daily_limit_blocks",failures);
   MI_Expect(MI_RiskBudget(0,0,risk)==0 && MI_RiskBudget(1000,-1,risk)==0,"invalid_equity_or_loss",failures);
   MI_Expect(MI_FloorVolume(0.009,0.01,1,0.01)==0,"reject_below_minimum",failures);
   MI_Expect(MathAbs(MI_FloorVolume(0.039,0.01,1,0.01)-0.03)<1e-8,"round_volume_down",failures);
   MI_Expect(MathAbs(MI_FloorVolume(2,0.01,0.1,0.01)-0.1)<1e-8,"cap_volume",failures);
   MI_Expect(MI_FloorVolume(1,0.01,0.1,0)==0,"reject_invalid_step",failures);
   MI_Expect(MathAbs(MI_FloorVolume(0.08,0.03,1,0.02)-0.07)<1e-8,"minimum_anchored_grid",failures);
   MI_Expect(MI_IsFreshSignal(100,160,161,60,30),"fresh_signal",failures);
   MI_Expect(!MI_IsFreshSignal(100,160,191,60,30),"expired_signal",failures);
   MI_Expect(!MI_IsFreshSignal(100,220,221,60,30),"gap_signal_rejected",failures);
   MI_Expect(!MI_IsFreshSignal(100,160,159,60,30),"future_bar_rejected",failures);

   double entry,sl,tp;
   ok=MI_BuildStops(MI_SIGNAL_BUY,99.9,100.0,1.0,0.1,1,0.2,risk,entry,sl,tp);
   MI_Expect(ok && MathAbs(entry-100)<1e-8 && MathAbs(sl-98)<0.11 &&
             tp>=104.0 && sl<99.9,"buy_protective_stops",failures);
   ok=MI_BuildStops(MI_SIGNAL_SELL,100.0,100.1,1.0,0.1,1,0.2,risk,entry,sl,tp);
   MI_Expect(ok && MathAbs(entry-100)<1e-8 && MathAbs(sl-102)<0.11 &&
             tp<=96.0 && sl>100.1,"sell_protective_stops",failures);
   MI_Expect(!MI_BuildStops(MI_SIGNAL_BUY,99,100,0.1,0.1,1,0.2,risk,entry,sl,tp),
             "spread_crosses_stop",failures);
   MI_Expect(!MI_BuildStops(MI_SIGNAL_BUY,99.9,100,1,0.1,1,3.0,risk,entry,sl,tp),
             "broker_minimum_stop_distance",failures);
   MI_Expect(!MI_BuildStops(MI_SIGNAL_NONE,99.9,100,1,0.1,1,0.2,risk,entry,sl,tp),
             "no_action_no_stops",failures);

   CMIIntentLedger ledger;
   MI_Expect(ledger.Open(true,0,reason) && ledger.Eligible(100,reason),"tester_ledger_open",failures);
   MI_Expect(ledger.Begin(100,reason),"record_pending_before_send",failures);
   ledger.Close();
   MI_Expect(ledger.Open(true,0,reason) && !ledger.Eligible(160,reason) &&
             reason=="UNRESOLVED_TRADE_INTENT","unresolved_blocks_new_signal",failures);
   MI_Expect(ledger.Confirm(),"confirm_intent",failures);
   MI_Expect(!ledger.Eligible(100,reason) && reason=="DUPLICATE_OR_OLD_TRADE_INTENT",
             "confirmed_intent_not_repeated",failures);
   MI_Expect(ledger.Eligible(160,reason),"new_intent_eligible",failures);
   ledger.Reset();
   MI_Expect(ledger.Open(true,0,reason) && ledger.Eligible(100,reason),"isolated_tester_reset",failures);
   ledger.Close();
}

void MI_TestMarketClosedRecovery(int &failures)
{
   CMIIntentLedger ledger;
   string reason;
   MI_Expect(ledger.Open(true,0,reason) && ledger.Begin(100,reason),
             "market_closed_fixture_pending",failures);
   MqlTradeResult result={};
   result.retcode=TRADE_RETCODE_MARKET_CLOSED;
   MI_Expect(!ledger.ResolveMarketClosed(result,false,true,true),"market_closed_account_changed",failures);
   MI_Expect(!ledger.ResolveMarketClosed(result,true,false,true),"market_closed_exposure_blocks",failures);
   MI_Expect(!ledger.ResolveMarketClosed(result,true,true,false),"market_closed_disconnect_blocks",failures);
   result.deal=1;
   MI_Expect(!ledger.ResolveMarketClosed(result,true,true,true),"market_closed_deal_present",failures);
   result.deal=0; result.order=1;
   MI_Expect(!ledger.ResolveMarketClosed(result,true,true,true),"market_closed_order_present",failures);
   result.order=0; result.volume=0.01;
   MI_Expect(!ledger.ResolveMarketClosed(result,true,true,true),"market_closed_volume_present",failures);
   result.volume=0; result.retcode_external=1;
   MI_Expect(!ledger.ResolveMarketClosed(result,true,true,true),"market_closed_external_code",failures);
   result.retcode_external=0;
   result.retcode=TRADE_RETCODE_TIMEOUT;
   MI_Expect(!ledger.ResolveMarketClosed(result,true,true,true),"timeout_stays_unresolved",failures);
   result.retcode=TRADE_RETCODE_CONNECTION;
   MI_Expect(!ledger.ResolveMarketClosed(result,true,true,true),"connection_stays_unresolved",failures);
   result.retcode=TRADE_RETCODE_DONE_PARTIAL;
   MI_Expect(!ledger.ResolveMarketClosed(result,true,true,true),"partial_stays_unresolved",failures);
   result.retcode=TRADE_RETCODE_DONE;
   MI_Expect(!ledger.ResolveMarketClosed(result,true,true,true),"done_without_confirmation_stays_unresolved",failures);
   result.retcode=0;
   MI_Expect(!ledger.ResolveMarketClosed(result,true,true,true),"unknown_stays_unresolved",failures);
   ledger.Close();
   MI_Expect(ledger.Open(true,0,reason) && !ledger.Eligible(160,reason) &&
             reason=="UNRESOLVED_TRADE_INTENT","uncertain_intent_remains_pending",failures);
   result.retcode=TRADE_RETCODE_MARKET_CLOSED;
   MI_Expect(ledger.ResolveMarketClosed(result,true,true,true),"definitive_market_closed_resolved",failures);
   ledger.Close();
   MI_Expect(ledger.Open(true,0,reason) && !ledger.Eligible(100,reason) &&
             reason=="DUPLICATE_OR_OLD_TRADE_INTENT","market_closed_same_bar_consumed",failures);
   MI_Expect(ledger.Eligible(160,reason),"market_closed_next_signal_eligible",failures);
   MI_Expect(!ledger.ResolveMarketClosed(result,true,true,true),"no_pending_intent_cannot_resolve",failures);
   MI_Expect(ledger.Begin(160,reason) && ledger.Confirm(),"next_intent_can_complete",failures);
   ledger.Close();
}

void MI_TestSignalContext(int &failures)
{
   MqlRates rates[];
   SMIContextFeatures f;
   MI_Fixture(rates,MI_CONTEXT_BARS,100.0);
   bool ok=MI_ContextFeatures(rates,f);
   MI_Expect(ok && MathAbs(f.ema-100)<1e-8 && f.adx==0 && f.plus_di==0 && f.minus_di==0,
             "context_flat_market",failures);
   for(int i=0;i<ArraySize(rates);i++)
   {
      rates[i].open=100+i;rates[i].close=100+i;
      rates[i].high=101+i;rates[i].low=99+i;
   }
   ok=MI_ContextFeatures(rates,f);
   MI_Expect(ok && MathAbs(f.adx-100)<1e-8 && f.plus_di>0 && f.minus_di==0 && f.ema>f.ema_previous,
             "context_rising_market",failures);
   MI_Expect(ok && f.prior_high==169 && f.high==170 && f.prior_low==148,
             "context_prior_range_excludes_signal_bar",failures);
   for(int i=0;i<ArraySize(rates);i++)
   {
      rates[i].open=200-i;rates[i].close=200-i;
      rates[i].high=201-i;rates[i].low=199-i;
   }
   ok=MI_ContextFeatures(rates,f);
   MI_Expect(ok && MathAbs(f.adx-100)<1e-8 && f.minus_di>0 && f.plus_di==0 && f.ema<f.ema_previous,
             "context_falling_market",failures);
   rates[MI_CONTEXT_BARS-1].time=rates[MI_CONTEXT_BARS-2].time;
   MI_Expect(!MI_ContextFeatures(rates,f),"context_reject_duplicate_bar",failures);
   ArrayResize(rates,MI_CONTEXT_BARS-1);
   MI_Expect(!MI_ContextFeatures(rates,f),"context_reject_short_history",failures);
   MI_Expect(MI_ContextClosed(3600,3600,7200) && !MI_ContextClosed(3600,3600,7199) &&
             !MI_ContextClosed(7200,3600,7199),"context_reject_forming_or_future_bar",failures);
   MI_ContextStart("test",true);
   MI_Expect(!mi_context_enabled && mi_context_file==INVALID_HANDLE,
             "context_disabled_outside_tester",failures);
   MI_ContextClose();
}

void MI_TestBreakout(int &failures)
{
   SMarketIrisSignal signal;
   SMIContextFeatures f;
   ZeroMemory(f);
   signal.bar_time=100; signal.action=MI_SIGNAL_BUY;
   f.bar=100; f.prior_high=110; f.prior_low=90; f.close=110;
   MI_Expect(MI_BreakoutPass(true,signal,f),"breakout_buy_equal",failures);
   f.close=111;
   MI_Expect(MI_BreakoutPass(true,signal,f),"breakout_buy_above",failures);
   f.close=109;
   MI_Expect(!MI_BreakoutPass(true,signal,f),"breakout_buy_inside",failures);
   signal.action=MI_SIGNAL_SELL; f.close=90;
   MI_Expect(MI_BreakoutPass(true,signal,f),"breakout_sell_equal",failures);
   f.close=89;
   MI_Expect(MI_BreakoutPass(true,signal,f),"breakout_sell_below",failures);
   f.close=91;
   MI_Expect(!MI_BreakoutPass(true,signal,f),"breakout_sell_inside",failures);
   f.close=89;
   MI_Expect(!MI_BreakoutPass(false,signal,f),"breakout_unavailable",failures);
   f.bar=101;
   MI_Expect(!MI_BreakoutPass(true,signal,f),"breakout_wrong_bar",failures);
   f.bar=100; f.prior_low=0;
   MI_Expect(!MI_BreakoutPass(true,signal,f),"breakout_invalid_range",failures);
   f.prior_low=90; signal.action=MI_SIGNAL_NONE;
   MI_Expect(!MI_BreakoutPass(true,signal,f),"breakout_no_signal",failures);
   MI_ContextStart("test",true,false,true);
   MI_Expect(!mi_context_breakout_filter,"breakout_disabled_outside_research",failures);
   MI_ContextClose();
   signal.action=MI_SIGNAL_BUY;
   MI_Expect(MI_ContextAllowsEntry(signal,true),"disabled_filter_does_not_change_base",failures);
}

// CI-only synthetic fixtures. Standalone configuration tests need no input file.
bool MI_ExportSignalParity()
{
   SMarketIrisConfig config;
   SMIRiskConfig risk;
   string reason;
   if(!MI_LoadConfig("TEST", PERIOD_M15, PERIOD_CURRENT, false, config, reason) ||
      !MI_LoadRiskConfig(risk, reason) || MI_RequiredBars(config) != 107)
      return false;
   int source = FileOpen("marketiris-parity-bars.csv", FILE_READ|FILE_CSV|FILE_ANSI, ',');
   if(source == INVALID_HANDLE)
      return false;
   int target = FileOpen("marketiris-parity-native.csv", FILE_WRITE|FILE_CSV|FILE_ANSI, ',');
   if(target == INVALID_HANDLE)
   {
      FileClose(source);
      return false;
   }
   MqlRates bars[], rates[];
   bool ok = ArrayResize(bars, 320) == 320 && ArrayResize(rates, 107) == 107;
   for(int block=0; block<2 && ok; block++)
   {
      for(int i=0; i<320 && ok; i++)
      {
         if(FileIsEnding(source))
         {
            ok = false;
            break;
         }
         bars[i].time = (datetime)(long)FileReadNumber(source);
         const double cents = FileReadNumber(source);
         bars[i].open = cents/100.0;
         bars[i].close = bars[i].open;
         bars[i].high = FileReadNumber(source)/100.0;
         bars[i].low = FileReadNumber(source)/100.0;
         if(i < 106)
            continue;
         SMarketIrisSignal signal;
         if(ArrayCopy(rates, bars, 0, i-106, 107) != 107 ||
            !MI_EvaluateEmaCross(config, rates, signal, reason))
         {
            ok = false;
            break;
         }
         double entry=0.0, sl=0.0, tp=0.0;
         const int side = (signal.action == MI_SIGNAL_BUY ? 1 : (signal.action == MI_SIGNAL_SELL ? -1 : 0));
         if(side != 0 && !MI_BuildStops(signal.action, bars[i].close, (cents+15.0)/100.0,
                                        signal.atr, 0.01, 2, 0.0, risk, entry, sl, tp))
         {
            ok = false;
            break;
         }
         if(FileWrite(target, block, i, (long)signal.bar_time, side,
                      DoubleToString(signal.fast_ema,12), DoubleToString(signal.slow_ema,12),
                      DoubleToString(signal.atr,12), DoubleToString(entry,2),
                      DoubleToString(sl,2), DoubleToString(tp,2)) == 0)
            ok = false;
      }
   }
   FileClose(source);
   FileClose(target);
   return ok;
}

void MI_TestBodyShadow(int &failures)
{
   MqlRates minutes[],bars[];
   MI_Fixture(minutes,1605,101.0);
   const datetime base=D'2026.08.03 00:00';
   for(int i=0;i<1605;i++) minutes[i].time=base+i*60;
   // Close the penultimate M15 bar lower to create a strict crossover, not an EMA tie.
   minutes[1589].close=99.0;
   const datetime start=base+1605*60;
   bool ok=MI_BodyWindow(minutes,start,bars);
   MI_Expect(ok && ArraySize(bars)==107 && bars[106].close==101 && bars[106].open==100,
             "body_complete_minutes",failures);
   if(!ok) return;
   SMarketIrisConfig config;
   SMarketIrisSignal signal;
   string reason;
   MI_Expect(MI_LoadConfig("TEST",PERIOD_M15,PERIOD_CURRENT,false,config,reason,9,21,14) &&
             MI_EvaluateEmaCross(config,bars,signal,reason) && signal.action==MI_SIGNAL_BUY &&
             MathAbs(signal.atr-29.0/14.0)<1e-9,"body_cross_and_atr",failures);
   bars[106].low=99.99;
   bars[106].high=100.03;
   bars[106].open=100;
   bars[106].close=100.02;
   MI_Expect(MI_BodyBlocked(bars[106],MI_SIGNAL_BUY,2) &&
             !MI_BodyBlocked(bars[106],MI_SIGNAL_SELL,2),"body_exact_boundary",failures);
   bars[106].close=100;
   bars[106].open=100.02;
   MI_Expect(MI_BodyBlocked(bars[106],MI_SIGNAL_SELL,2),"body_sell",failures);
   bars[106].open=100;
   bars[106].high=100;
   bars[106].low=100;
   MI_Expect(!MI_BodyBlocked(bars[106],MI_SIGNAL_BUY,2),"body_flat",failures);
   minutes[1570].time++;
   MI_Expect(!MI_BodyWindow(minutes,start,bars),"body_partial",failures);
   MI_Expect(MI_BodyGate(60000,0,0,100,100.30,0.01)=="EXPIRED","body_expiry",failures);
   MI_Expect(MI_BodyGate(59999,0,0,100,100.30,0.01)=="ELIGIBLE","body_at_cap",failures);
   MI_Expect(MI_BodyGate(5,0,0,100,100.31,0.01)=="SPREAD","body_over_cap",failures);
   MI_Expect(MI_BodyGate(5,0,10,100,100.20,0.01)=="RESERVED","body_reserved",failures);
   MI_Expect(MI_ShadowExit(true,98,99,102,10,10)=="STOP" &&
             MI_ShadowExit(false,98,101,98,10,10)=="TARGET","body_exit_precedence",failures);
   MI_Expect(MI_ShadowExit(false,100,101,98,10,10)=="TIMEOUT","body_timeout",failures);
}

void OnStart()
{
   int failures = 0;
   MI_TestBodyShadow(failures);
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
   MI_TestRisk(failures);
   MI_TestMarketClosedRecovery(failures);
   MI_TestSignalContext(failures);
   MI_TestBreakout(failures);
   MI_Expect(MI_AdxStrengthPass(true,25.0),"adx_threshold_inclusive",failures);
   MI_Expect(!MI_AdxStrengthPass(true,24.99),"adx_weak_trend_blocked",failures);
   MI_Expect(!MI_AdxStrengthPass(false,100.0),"adx_missing_data_blocked",failures);
   MI_Expect(MI_AdxStrengthPass(true,60.0) && !MI_AdxStrengthPass(true,101.0),"adx_valid_range",failures);
   MI_Expect(!mi_context_adx_filter,"adx_disabled_outside_research",failures);

   if(FileIsExist("marketiris-parity-bars.csv") && !MI_ExportSignalParity())
   {
      Print("[MarketIrisTest] ERROR synthetic parity export failed");
      return;
   }
   string summary = StringFormat("SUMMARY total=124 failed=%d", failures);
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
