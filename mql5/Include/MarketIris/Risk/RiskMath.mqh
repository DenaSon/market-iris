#ifndef MARKETIRIS_RISK_MATH_MQH
#define MARKETIRIS_RISK_MATH_MQH
#include <MarketIris/Risk/RiskConfig.mqh>
#include <MarketIris/Signals/Signal.mqh>

bool MI_IsFreshSignal(const datetime closed_bar,const datetime current_bar,const datetime now,
                      const int period_seconds,const int max_age_seconds)
{
   return closed_bar>0 && current_bar>closed_bar && period_seconds>0 &&
          current_bar-closed_bar<=period_seconds && now>=current_bar &&
          now-current_bar<=max_age_seconds;
}

double MI_RiskBudget(const double equity,const double gross_losses,const SMIRiskConfig &risk)
{
   if(!MathIsValidNumber(equity) || !MathIsValidNumber(gross_losses) || equity<=0 || gross_losses<0)
      return 0.0;
   return MathMax(0.0,MathMin(equity*risk.risk_pct/100.0,
                  equity*risk.daily_loss_pct/100.0-gross_losses));
}

double MI_FloorVolume(const double cap,const double minimum,const double maximum,const double step)
{
   if(!MathIsValidNumber(cap) || !MathIsValidNumber(minimum) ||
      !MathIsValidNumber(maximum) || !MathIsValidNumber(step) ||
      minimum<=0 || maximum<minimum || step<0.00000001 || cap<minimum)
      return 0.0;
   const double limit=MathMin(cap,maximum);
   const double units=MathFloor((limit-minimum)/step+1e-10);
   double volume=NormalizeDouble(minimum+units*step,8);
   if(volume>limit+1e-12) volume=NormalizeDouble(volume-step,8);
   if(volume<minimum || volume>limit+1e-12) return 0.0;
   return volume;
}

bool MI_BuildStops(const MI_SIGNAL_ACTION action,const double bid,const double ask,
                   const double atr,const double tick_size,const int digits,
                   const double min_distance,const SMIRiskConfig &risk,
                   double &entry,double &sl,double &tp)
{
   entry=0; sl=0; tp=0;
   if((action!=MI_SIGNAL_BUY && action!=MI_SIGNAL_SELL) ||
      !MathIsValidNumber(bid) || !MathIsValidNumber(ask) || !MathIsValidNumber(atr) ||
      !MathIsValidNumber(tick_size) || !MathIsValidNumber(min_distance) ||
      bid<=0 || ask<bid || atr<=0 || tick_size<=0 || min_distance<0 || digits<0 || digits>8)
      return false;
   const bool buy=(action==MI_SIGNAL_BUY);
   entry=(buy?ask:bid);
   const double distance=atr*risk.stop_atr;
   if(!MathIsValidNumber(distance) || distance<=0) return false;
   if(buy)
   {
      sl=NormalizeDouble(MathFloor((entry-distance)/tick_size)*tick_size,digits);
      tp=NormalizeDouble(MathCeil((entry+(entry-sl)*risk.reward_ratio)/tick_size)*tick_size,digits);
      return sl>0 && sl<bid && tp>ask && bid-sl>=min_distance && tp-bid>=min_distance;
   }
   sl=NormalizeDouble(MathCeil((entry+distance)/tick_size)*tick_size,digits);
   tp=NormalizeDouble(MathFloor((entry-(sl-entry)*risk.reward_ratio)/tick_size)*tick_size,digits);
   return tp>0 && sl>ask && tp<bid && sl-ask>=min_distance && ask-tp>=min_distance;
}
#endif
