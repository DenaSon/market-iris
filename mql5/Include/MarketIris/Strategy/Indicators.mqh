#ifndef MARKETIRIS_INDICATORS_MQH
#define MARKETIRIS_INDICATORS_MQH

// Finite-window EMA seeded by the first period's arithmetic mean.
bool MI_EMAPair(const MqlRates &rates[], const int period, double &previous, double &current)
{
   const int count = ArraySize(rates);
   if(period < 2 || count <= period)
      return false;
   double value = 0.0;
   for(int i = 0; i < period; i++)
      value += rates[i].close / period;
   const double alpha = 2.0 / (period + 1.0);
   previous = value;
   for(int i = period; i < count; i++)
   {
      previous = value;
      value += alpha * (rates[i].close - value);
   }
   current = value;
   return MathIsValidNumber(previous) && MathIsValidNumber(current);
}

// Simple average true range (SMA-ATR, not Wilder-smoothed ATR).
bool MI_SimpleATR(const MqlRates &rates[], const int period, double &atr)
{
   const int count = ArraySize(rates);
   if(period < 2 || count <= period)
      return false;
   atr = 0.0;
   for(int i = count-period; i < count; i++)
   {
      const double tr = MathMax(rates[i].high-rates[i].low,
                        MathMax(MathAbs(rates[i].high-rates[i-1].close),
                                MathAbs(rates[i].low-rates[i-1].close)));
      atr += tr / period;
   }
   return MathIsValidNumber(atr) && atr >= 0.0;
}

#endif
