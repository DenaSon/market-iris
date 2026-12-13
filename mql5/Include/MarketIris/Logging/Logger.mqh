#ifndef MARKETIRIS_LOGGER_MQH
#define MARKETIRIS_LOGGER_MQH

#include <MarketIris/Config/Config.mqh>

#define MI_VERSION "0.10"

void MI_Log(const string level, const string event_name,
            const string symbol, const ENUM_TIMEFRAMES timeframe,
            const string detail)
{
   // The terminal journal supplies the timestamp. Never log credentials.
   PrintFormat("[MarketIris] version=%s config_version=%d level=%s event=%s symbol=%s timeframe=%s detail=%s",
               MI_VERSION, MI_CONFIG_VERSION, level, event_name, symbol,
               EnumToString(timeframe), detail);
}

#endif
