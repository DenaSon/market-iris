#ifndef MARKETIRIS_CONFIG_MQH
#define MARKETIRIS_CONFIG_MQH

#define MI_CONFIG_VERSION 3

struct SMarketIrisConfig
{
   string          symbol;
   ENUM_TIMEFRAMES timeframe;
   bool            log_first_tick;
   int             fast_period;
   int             slow_period;
   int             atr_period;
};

bool MI_IsSupportedTimeframe(const ENUM_TIMEFRAMES timeframe)
{
   switch(timeframe)
   {
      case PERIOD_M1: case PERIOD_M2: case PERIOD_M3:
      case PERIOD_M4: case PERIOD_M5: case PERIOD_M6:
      case PERIOD_M10: case PERIOD_M12: case PERIOD_M15:
      case PERIOD_M20: case PERIOD_M30:
      case PERIOD_H1: case PERIOD_H2: case PERIOD_H3:
      case PERIOD_H4: case PERIOD_H6: case PERIOD_H8:
      case PERIOD_H12: case PERIOD_D1: case PERIOD_W1:
      case PERIOD_MN1:
         return true;
   }
   return false;
}

bool MI_LoadConfig(const string symbol,
                   const ENUM_TIMEFRAMES chart_timeframe,
                   const ENUM_TIMEFRAMES requested_timeframe,
                   const bool log_first_tick,
                   SMarketIrisConfig &config,
                   string &reason,
                   const int fast_period = 9,
                   const int slow_period = 21,
                   const int atr_period = 14)
{
   const ENUM_TIMEFRAMES resolved = (requested_timeframe == PERIOD_CURRENT)
                                    ? chart_timeframe : requested_timeframe;
   reason = "";
   if(StringLen(symbol) == 0)
   {
      reason = "EMPTY_SYMBOL";
      return false;
   }
   if(!MI_IsSupportedTimeframe(resolved))
   {
      reason = "INVALID_TIMEFRAME";
      return false;
   }
   if(fast_period < 2 || slow_period <= fast_period || slow_period > 200 ||
      atr_period < 2 || atr_period > 200)
   {
      reason = "INVALID_STRATEGY_PERIODS";
      return false;
   }
   config.fast_period = fast_period;
   config.slow_period = slow_period;
   config.atr_period = atr_period;
   config.symbol = symbol;
   config.timeframe = resolved;
   config.log_first_tick = log_first_tick;
   return true;
}

#endif
