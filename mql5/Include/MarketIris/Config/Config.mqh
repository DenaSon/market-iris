#ifndef MARKETIRIS_CONFIG_MQH
#define MARKETIRIS_CONFIG_MQH

#define MI_CONFIG_VERSION 1

struct SMarketIrisConfig
{
   string          symbol;
   ENUM_TIMEFRAMES timeframe;
   bool            log_first_tick;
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
                   string &reason)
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
   config.symbol = symbol;
   config.timeframe = resolved;
   config.log_first_tick = log_first_tick;
   return true;
}

#endif
