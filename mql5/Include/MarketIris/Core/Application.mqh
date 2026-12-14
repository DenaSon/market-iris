#ifndef MARKETIRIS_APPLICATION_MQH
#define MARKETIRIS_APPLICATION_MQH

#include <MarketIris/Config/Config.mqh>
#include <MarketIris/Logging/Logger.mqh>
#include <MarketIris/Strategy/EmaCross.mqh>
#include <MarketIris/Execution/DemoExecution.mqh>

class CMarketIrisApp
{
private:
   SMarketIrisConfig m_config;
   CClosedBarGate m_gate;
   SMIRiskConfig m_risk;
   CMIDemoExecution m_execution;
   bool m_ready;
   bool m_seen_tick;
   datetime m_warning_bar;
   string m_warning_reason;

   void WarnOnce(const datetime bar_time, const string reason)
   {
      if(m_warning_bar == bar_time && m_warning_reason == reason)
         return;
      m_warning_bar = bar_time;
      m_warning_reason = reason;
      MI_ContextPending();
      MI_Log("WARN", "DATA_PENDING", m_config.symbol, m_config.timeframe, reason);
   }

public:
   CMarketIrisApp()
   {
      m_ready = false;
      m_seen_tick = false;
      m_warning_bar = 0;
      m_warning_reason = "";
   }

   int Start(const string symbol, const ENUM_TIMEFRAMES chart_timeframe,
             const ENUM_TIMEFRAMES requested_timeframe, const bool log_first_tick,
             const int fast_period = 9, const int slow_period = 21, const int atr_period = 14,
             const bool demo_execution=false, const double risk_pct=0.5,
             const double daily_loss_pct=2.0, const double max_lots=0.1,
             const double stop_atr=2.0, const double reward_ratio=2.0,
             const int max_spread_points=30, const int deviation_points=10,
             const int max_signal_age_seconds=60, const ulong magic=20260101)
   {
      m_ready = false;
      m_seen_tick = false;
      m_gate.Reset();
      m_execution.Reset();
      m_warning_bar = 0;
      m_warning_reason = "";
      string reason;
      if(!MI_LoadConfig(symbol, chart_timeframe, requested_timeframe, log_first_tick,
                        m_config, reason, fast_period, slow_period, atr_period))
      {
         MI_Log("ERROR", "INIT_REJECTED", symbol, requested_timeframe, reason);
         return INIT_PARAMETERS_INCORRECT;
      }
      if(!MI_LoadRiskConfig(m_risk,reason,demo_execution,risk_pct,daily_loss_pct,max_lots,
                            stop_atr,reward_ratio,max_spread_points,deviation_points,max_signal_age_seconds,magic) ||
         (demo_execution && !MI_ExecutionAllowed(true,(bool)MQLInfoInteger(MQL_TESTER),
                             (ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE))))
      {
         if(reason=="") reason="DEMO_ONLY";
         MI_Log("ERROR","INIT_REJECTED",symbol,requested_timeframe,reason);
         return INIT_PARAMETERS_INCORRECT;
      }
      m_ready = true;
      MI_Log("INFO", "INIT_OK", m_config.symbol, m_config.timeframe,
             StringFormat("mode=%s strategy=%s fast=%d slow=%d atr=%d",
                          (demo_execution?"DEMO_OR_TESTER":"SIGNAL_ONLY_NO_TRADING"), MI_STRATEGY_VERSION, fast_period, slow_period, atr_period));
      return INIT_SUCCEEDED;
   }

   void Tick()
   {
      if(!m_ready)
         return;

      if(!m_seen_tick)
      {
         m_seen_tick = true;
         if(m_config.log_first_tick)
            MI_Log("INFO", "FIRST_TICK", m_config.symbol, m_config.timeframe,
                   "EVENT_LOOP_ACTIVE");
      }

      const datetime candidate = iTime(m_config.symbol, m_config.timeframe, 1);
      if(candidate <= 0)
      {
         WarnOnce(0, "NO_CLOSED_BAR");
         return;
      }
      if(!m_gate.ShouldEvaluate(candidate))
         return;

      MqlRates rates[];
      string reason;
      SMarketIrisSignal signal;
      if(!MI_ReadClosedBars(m_config, candidate, rates, reason) ||
         !MI_EvaluateEmaCross(m_config, rates, signal, reason))
      {
         WarnOnce(candidate, reason);
         return;
      }

      m_gate.Commit(candidate);
      m_warning_bar = 0;
      m_warning_reason = "";
      MI_Log("INFO", "BAR_DECISION", m_config.symbol, m_config.timeframe,
             StringFormat("id=%s action=%s reason=%s bar_open=%I64d close=%.10g fast=%.10g slow=%.10g atr=%.10g",
                          signal.id, MI_ActionName(signal.action), signal.reason,
                          (long)signal.bar_time, signal.close_price, signal.fast_ema,
                          signal.slow_ema, signal.atr));
      MI_ContextBegin(m_config,signal,m_risk.demo_execution);
      if(MI_ContextAllowsEntry(signal,m_risk.demo_execution))
         m_execution.Process(m_config,m_risk,signal);
      else
         MI_Log("INFO","RESEARCH_ENTRY_BLOCKED",m_config.symbol,m_config.timeframe,
                "id="+signal.id+" reason="+mi_context_reason);
      MI_ContextRecord(m_config,signal,rates);
   }

   void Stop(const int reason)
   {
      if(m_ready)
         MI_Log("INFO", "DEINIT", m_config.symbol, m_config.timeframe,
                IntegerToString(reason));
      m_ready = false;
      m_seen_tick = false;
      m_gate.Reset();
      m_execution.Reset();
   }
};

#endif
