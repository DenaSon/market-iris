#ifndef MARKETIRIS_APPLICATION_MQH
#define MARKETIRIS_APPLICATION_MQH

#include <MarketIris/Config/Config.mqh>
#include <MarketIris/Logging/Logger.mqh>

class CMarketIrisApp
{
private:
   SMarketIrisConfig m_config;
   bool m_ready;
   bool m_seen_tick;

public:
   CMarketIrisApp()
   {
      m_ready = false;
      m_seen_tick = false;
   }

   int Start(const string symbol,
             const ENUM_TIMEFRAMES chart_timeframe,
             const ENUM_TIMEFRAMES requested_timeframe,
             const bool log_first_tick)
   {
      m_ready = false;
      m_seen_tick = false;
      string reason;
      if(!MI_LoadConfig(symbol, chart_timeframe, requested_timeframe,
                        log_first_tick, m_config, reason))
      {
         MI_Log("ERROR", "INIT_REJECTED", symbol, requested_timeframe, reason);
         return INIT_PARAMETERS_INCORRECT;
      }
      m_ready = true;
      MI_Log("INFO", "INIT_OK", m_config.symbol, m_config.timeframe,
             "DIAGNOSTIC_ONLY_NO_TRADING");
      return INIT_SUCCEEDED;
   }

   void Tick()
   {
      if(!m_ready || m_seen_tick)
         return;

      m_seen_tick = true;
      if(m_config.log_first_tick)
         MI_Log("INFO", "FIRST_TICK", m_config.symbol, m_config.timeframe,
                "EVENT_LOOP_ACTIVE");

      // MVP-01B will introduce market data and strategy evaluation.
      // No signal generation, order submission or position modification here.
   }

   void Stop(const int reason)
   {
      if(m_ready)
         MI_Log("INFO", "DEINIT", m_config.symbol, m_config.timeframe,
                IntegerToString(reason));
      m_ready = false;
      m_seen_tick = false;
   }
};

#endif
