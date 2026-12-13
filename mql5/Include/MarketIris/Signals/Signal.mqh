#ifndef MARKETIRIS_SIGNAL_MQH
#define MARKETIRIS_SIGNAL_MQH

#include <MarketIris/Config/Config.mqh>

#define MI_STRATEGY_VERSION "ema-cross-v1"

enum MI_SIGNAL_ACTION
{
   MI_SIGNAL_NONE = 0,
   MI_SIGNAL_BUY = 1,
   MI_SIGNAL_SELL = 2
};

struct SMarketIrisSignal
{
   MI_SIGNAL_ACTION action;
   datetime bar_time;
   string id;
   string reason;
   double fast_ema;
   double slow_ema;
   double atr;
   double close_price;
};

string MI_SignalId(const SMarketIrisConfig &config, const datetime bar_time)
{
   // Stable for a symbol, timeframe, strategy parameters and closed-bar open time.
   return StringFormat("%s:%s:%I64d:%s:%d:%d:%d", config.symbol,
                       EnumToString(config.timeframe), (long)bar_time,
                       MI_STRATEGY_VERSION, config.fast_period, config.slow_period,
                       config.atr_period);
}

string MI_ActionName(const MI_SIGNAL_ACTION action)
{
   if(action == MI_SIGNAL_BUY) return "BUY";
   if(action == MI_SIGNAL_SELL) return "SELL";
   return "NONE";
}

#endif
