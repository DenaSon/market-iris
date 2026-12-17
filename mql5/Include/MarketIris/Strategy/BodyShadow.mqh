#ifndef MARKETIRIS_BODY_SHADOW_MQH
#define MARKETIRIS_BODY_SHADOW_MQH
#include <MarketIris/Strategy/EmaCross.mqh>
#include <MarketIris/Risk/RiskMath.mqh>

// Select the latest 107 complete M15 buckets from a single server month.
// Missing buckets are allowed only before the final 24-bar continuous run.
bool MI_BodyWindow(const MqlRates &minutes[],const datetime start,MqlRates &bars[])
{
   if(ArrayGetAsSeries(minutes) || start<=0 || start%900!=0 || ArrayResize(bars,107)!=107)
      return false;
   MqlDateTime month;
   if(!TimeToStruct(start-900,month)) return false;
   month.day=1;
   month.hour=0;
   month.min=0;
   month.sec=0;
   const datetime boundary=StructToTime(month);
   int n=106;
   for(int i=ArraySize(minutes)-1;i>=14 && n>=0;i--)
   {
      const datetime first=minutes[i].time-840;
      if(first<boundary) break;
      if(first%900!=0 || first>=start) continue;
      bool complete=true;
      for(int k=0;k<15;k++)
         if(minutes[i-14+k].time!=first+k*60) { complete=false; break; }
      if(!complete) continue;
      if(n>=83 && first!=start-(107-n)*900) return false;
      bars[n]=minutes[i-14];
      for(int j=i-13;j<=i;j++)
      {
         bars[n].high=MathMax(bars[n].high,minutes[j].high);
         bars[n].low=MathMin(bars[n].low,minutes[j].low);
      }
      bars[n].close=minutes[i].close;
      n--;
      i-=14;
   }
   return n<0;
}

bool MI_BodyBlocked(const MqlRates &bar,const MI_SIGNAL_ACTION action,const int digits)
{
   const double scale=MathPow(10.0,digits);
   const long span=(long)MathRound(bar.high*scale)-(long)MathRound(bar.low*scale);
   const long body=(long)MathRound(bar.close*scale)-(long)MathRound(bar.open*scale);
   const int side=(action==MI_SIGNAL_BUY ? 1 : (action==MI_SIGNAL_SELL ? -1 : 0));
   return span>0 && 2*side*body>=span;
}

string MI_BodyGate(const long stamp,const long start,const long reserved,
                   const double bid,const double ask,const double point)
{
   if(stamp<start || stamp-start>=60000) return "EXPIRED";
   if(stamp<reserved) return "RESERVED";
   if(point<=0 || bid<=0 || ask<bid) return "BAD_QUOTE";
   if((ask-bid)/point>30.0+1e-8) return "SPREAD";
   return "ELIGIBLE";
}

string MI_ShadowExit(const bool buy,const double quote,const double sl,const double tp,
                     const long stamp,const long deadline)
{
   if(buy ? quote<=sl : quote>=sl) return "STOP";
   if(buy ? quote>=tp : quote<=tp) return "TARGET";
   if(stamp>=deadline) return "TIMEOUT";
   return "";
}
#endif
