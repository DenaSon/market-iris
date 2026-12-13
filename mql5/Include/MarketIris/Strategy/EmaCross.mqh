#ifndef MARKETIRIS_EMA_CROSS_MQH
#define MARKETIRIS_EMA_CROSS_MQH

#include <MarketIris/MarketData/ClosedBars.mqh>
#include <MarketIris/Strategy/Indicators.mqh>
#include <MarketIris/Signals/Signal.mqh>

// Pure evaluation: the same inputs always produce the same result.
bool MI_EvaluateEmaCross(const SMarketIrisConfig &config, const MqlRates &rates[],
                         SMarketIrisSignal &signal, string &reason)
{
   signal.action = MI_SIGNAL_NONE;
   signal.id = "";
   signal.bar_time = 0;
   signal.reason = "";
   signal.fast_ema = 0.0;
   signal.slow_ema = 0.0;
   signal.atr = 0.0;
   signal.close_price = 0.0;
   if(config.fast_period < 2 || config.slow_period <= config.fast_period ||
      config.slow_period > 200 || config.atr_period < 2 || config.atr_period > 200)
   {
      reason = "INVALID_STRATEGY_PERIODS";
      return false;
   }
   if(!MI_ValidateClosedBars(rates, MI_RequiredBars(config), reason))
      return false;

   double fast_previous, slow_previous;
   if(!MI_EMAPair(rates, config.fast_period, fast_previous, signal.fast_ema) ||
      !MI_EMAPair(rates, config.slow_period, slow_previous, signal.slow_ema) ||
      !MI_SimpleATR(rates, config.atr_period, signal.atr))
   {
      reason = "INDICATOR_NOT_READY";
      return false;
   }
   const int last = ArraySize(rates)-1;
   signal.bar_time = rates[last].time;
   signal.close_price = rates[last].close;
   signal.id = MI_SignalId(config, signal.bar_time);
   if(fast_previous <= slow_previous && signal.fast_ema > signal.slow_ema)
   {
      signal.action = MI_SIGNAL_BUY;
      signal.reason = "BULLISH_EMA_CROSS";
   }
   else if(fast_previous >= slow_previous && signal.fast_ema < signal.slow_ema)
   {
      signal.action = MI_SIGNAL_SELL;
      signal.reason = "BEARISH_EMA_CROSS";
   }
   else
      signal.reason = "NO_EMA_CROSS";
   return true;
}

#endif
