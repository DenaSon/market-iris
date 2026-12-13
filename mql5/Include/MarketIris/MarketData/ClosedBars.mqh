#ifndef MARKETIRIS_CLOSED_BARS_MQH
#define MARKETIRIS_CLOSED_BARS_MQH

#include <MarketIris/Config/Config.mqh>

int MI_RequiredBars(const SMarketIrisConfig &config)
{
   const int ema_bars = config.slow_period * 5 + 2;
   const int atr_bars = config.atr_period + 1;
   return (ema_bars > atr_bars ? ema_bars : atr_bars);
}

// Input is always chronological (oldest first), with no forming candle.
bool MI_ValidateClosedBars(const MqlRates &rates[], const int required, string &reason)
{
   reason = "";
   if(required < 2 || ArraySize(rates) != required || ArrayGetAsSeries(rates))
   {
      reason = "INSUFFICIENT_OR_UNORDERED_BARS";
      return false;
   }
   for(int i = 0; i < required; i++)
   {
      if(rates[i].time <= 0 || (i > 0 && rates[i].time <= rates[i-1].time) ||
         !MathIsValidNumber(rates[i].open) || !MathIsValidNumber(rates[i].high) ||
         !MathIsValidNumber(rates[i].low) || !MathIsValidNumber(rates[i].close) ||
         rates[i].low <= 0.0 || rates[i].high < rates[i].low ||
         rates[i].open < rates[i].low || rates[i].open > rates[i].high ||
         rates[i].close < rates[i].low || rates[i].close > rates[i].high)
      {
         reason = "INVALID_BAR";
         return false;
      }
   }
   return true;
}

bool MI_ReadClosedBars(const SMarketIrisConfig &config, const datetime expected,
                       MqlRates &rates[], string &reason)
{
   reason = "";
   if(!SeriesInfoInteger(config.symbol, config.timeframe, SERIES_SYNCHRONIZED))
   {
      reason = "HISTORY_NOT_SYNCHRONIZED";
      return false;
   }
   ArraySetAsSeries(rates, false);
   const int required = MI_RequiredBars(config);
   // Shift 1 deliberately excludes the currently forming candle.
   if(CopyRates(config.symbol, config.timeframe, 1, required, rates) != required)
   {
      reason = "HISTORY_NOT_READY";
      return false;
   }
   if(!MI_ValidateClosedBars(rates, required, reason))
      return false;
   if(rates[required-1].time != expected || iTime(config.symbol, config.timeframe, 1) != expected)
   {
      reason = "BAR_CHANGED_DURING_READ";
      return false;
   }
   return true;
}

// Prime at startup rather than replay the most recent historical signal.
// Repeated/stale bar timestamps are ignored; failed reads remain retryable.
class CClosedBarGate
{
private:
   datetime m_watermark;
public:
   CClosedBarGate() { m_watermark = 0; }
   void Reset() { m_watermark = 0; }
   bool ShouldEvaluate(const datetime candidate)
   {
      if(candidate <= 0)
         return false;
      if(m_watermark == 0)
      {
         m_watermark = candidate;
         return false;
      }
      return candidate > m_watermark;
   }
   void Commit(const datetime candidate)
   {
      if(candidate > m_watermark)
         m_watermark = candidate;
   }
};

#endif
