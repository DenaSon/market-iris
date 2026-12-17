#property description "Frozen Candidate 02. Demo observation only. No order interface."
#include <MarketIris/Strategy/BodyShadow.mqh>

SMarketIrisConfig cfg;
SMIRiskConfig shadow_risk;
long last_slot=-1, reserved_until=0, previous_tick=0;
bool active=false, shadow_is_buy=false;
double shadow_entry=0, stop_price=0, target=0, cumulative=0;
int completed=0;

int OnInit()
{
   if(_Symbol!="XAUUSD_o" || _Period!=PERIOD_M15 ||
      (!MQLInfoInteger(MQL_TESTER) && AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO))
      return INIT_PARAMETERS_INCORRECT;
   string reason;
   if(!MI_LoadConfig(_Symbol,_Period,PERIOD_M15,false,cfg,reason,9,21,14) ||
      !MI_LoadRiskConfig(shadow_risk,reason,false,0.25)) return INIT_FAILED;
   last_slot=-1;
   reserved_until=0;
   previous_tick=0;
   active=false;
   cumulative=0;
   completed=0;
   Print("BODY02 NEW_SEGMENT shadow only, fixed 5 USD per R, no orders");
   return INIT_SUCCEEDED;
}

void ObserveExit(const MqlTick &tick)
{
   if(!active) return;
   const double price=shadow_is_buy ? tick.bid : tick.ask;
   const string cause=MI_ShadowExit(shadow_is_buy,price,stop_price,target,tick.time_msc,reserved_until);
   if(cause=="") return;
   const double fill=cause=="TARGET" ? target : price;
   const double net=(shadow_is_buy ? 1.0 : -1.0)*(fill-shadow_entry)/MathAbs(shadow_entry-stop_price)-0.05;
   cumulative+=net;
   completed++;
   active=false;
   PrintFormat("BODY02 EXIT %s stamp=%I64d quote=%.8f netR=%.8f count=%d simulatedUSD=%.2f",
               cause,tick.time_msc,price,net,completed,5.0*cumulative);
}

void OnTick()
{
   MqlTick tick;
   if(!SymbolInfoTick(_Symbol,tick) || tick.bid<=0 || tick.ask<tick.bid ||
      tick.time_msc<previous_tick) return;
   if(active && tick.time_msc-previous_tick>60000)
      PrintFormat("BODY02 GAP ms=%I64d",tick.time_msc-previous_tick);
   previous_tick=tick.time_msc;
   ObserveExit(tick);
   const long slot=tick.time_msc/900000*900000;
   if(slot==last_slot) return;
   const bool initial=last_slot<0;
   last_slot=slot;
   if(initial) { Print("BODY02 INITIAL_SLOT_SKIPPED"); return; }
   const datetime start=(datetime)(slot/1000);
   MqlRates minutes[],bars[];
   MqlDateTime month;
   if(!TimeToStruct(start-900,month)) return;
   month.day=1;
   month.hour=0;
   month.min=0;
   month.sec=0;
   const datetime first=StructToTime(month);
   if(CopyRates(_Symbol,PERIOD_M1,first,(datetime)(start-1),minutes)<1605 ||
      !MI_BodyWindow(minutes,start,bars))
   {
      PrintFormat("BODY02 WARMUP_OR_GAP slot=%I64d",slot);
      return;
   }
   string reason;
   SMarketIrisSignal signal;
   if(!MI_EvaluateEmaCross(cfg,bars,signal,reason))
   {
      Print("BODY02 INVALID ",reason);
      return;
   }
   if(signal.action==MI_SIGNAL_NONE) return;
   reason=MI_BodyBlocked(bars[106],signal.action,_Digits) ? "BODY" :
          MI_BodyGate(tick.time_msc,slot,reserved_until,tick.bid,tick.ask,_Point);
   PrintFormat("BODY02 CROSS slot=%I64d side=%s waitMs=%I64d spread=%.3f gate=%s",
               slot,MI_ActionName(signal.action),tick.time_msc-slot,(tick.ask-tick.bid)/_Point,reason);
   if(reason!="ELIGIBLE" || active) return;
   const double size=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);
   const double minimum=SymbolInfoInteger(_Symbol,SYMBOL_TRADE_STOPS_LEVEL)*_Point;
   if(!MI_BuildStops(signal.action,tick.bid,tick.ask,signal.atr,size,_Digits,minimum,
                     shadow_risk,shadow_entry,stop_price,target))
   {
      Print("BODY02 INVALID_STOPS");
      return;
   }
   shadow_is_buy=signal.action==MI_SIGNAL_BUY;
   reserved_until=slot+7200000;
   active=true;
   PrintFormat("BODY02 SHADOW entry=%.8f sl=%.8f tp=%.8f deadline=%I64d",shadow_entry,stop_price,target,reserved_until);
   ObserveExit(tick);
}

void OnDeinit(const int reason)
{
   PrintFormat("BODY02 END_SEGMENT reason=%d unfinished=%d completed=%d netR=%.8f",
               reason,(int)active,completed,cumulative);
}
