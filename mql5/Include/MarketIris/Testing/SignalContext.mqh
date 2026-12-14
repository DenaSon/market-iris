#ifndef MARKETIRIS_SIGNAL_CONTEXT_MQH
#define MARKETIRIS_SIGNAL_CONTEXT_MQH
#include <MarketIris/MarketData/ClosedBars.mqh>
#include <MarketIris/Strategy/Indicators.mqh>
#include <MarketIris/Signals/Signal.mqh>

// Tester-only observation and explicitly opted-in fixed research gates.
#define MI_CONTEXT_BARS 70
#define MI_CONTEXT_PERIOD 14

struct SMIContextFeatures
{
   datetime bar;
   double open,high,low,close,ema,ema_previous,atr,adx,plus_di,minus_di,prior_high,prior_low;
};

// Fixed 70 closed bars, Wilder-smoothed TR/DM and DX. Flat range => zero DX.
// A finite-window research feature, not a claim of exact iADX buffer parity.
bool MI_ContextFeatures(const MqlRates &source[],SMIContextFeatures &f)
{
   ZeroMemory(f);
   const int count=ArraySize(source);
   if(count<MI_CONTEXT_BARS || ArrayGetAsSeries(source)) return false;
   MqlRates r[];
   if(ArrayResize(r,MI_CONTEXT_BARS)!=MI_CONTEXT_BARS) return false;
   for(int i=0;i<MI_CONTEXT_BARS;i++) r[i]=source[count-MI_CONTEXT_BARS+i];
   string reason;
   if(!MI_ValidateClosedBars(r,MI_CONTEXT_BARS,reason) ||
      !MI_EMAPair(r,20,f.ema_previous,f.ema) || !MI_SimpleATR(r,14,f.atr)) return false;
   double tr_sum=0,plus_sum=0,minus_sum=0,adx=0;
   int dx_count=0;
   for(int i=1;i<MI_CONTEXT_BARS;i++)
   {
      const double up=r[i].high-r[i-1].high;
      const double down=r[i-1].low-r[i].low;
      const double pdm=(up>down && up>0?up:0);
      const double mdm=(down>up && down>0?down:0);
      const double tr=MathMax(r[i].high-r[i].low,MathMax(MathAbs(r[i].high-r[i-1].close),
                                                        MathAbs(r[i].low-r[i-1].close)));
      if(i<=MI_CONTEXT_PERIOD){tr_sum+=tr;plus_sum+=pdm;minus_sum+=mdm;}
      else
      {
         tr_sum=tr_sum-tr_sum/MI_CONTEXT_PERIOD+tr;
         plus_sum=plus_sum-plus_sum/MI_CONTEXT_PERIOD+pdm;
         minus_sum=minus_sum-minus_sum/MI_CONTEXT_PERIOD+mdm;
      }
      if(i<MI_CONTEXT_PERIOD) continue;
      f.plus_di=(tr_sum>0?100*plus_sum/tr_sum:0);
      f.minus_di=(tr_sum>0?100*minus_sum/tr_sum:0);
      const double denom=f.plus_di+f.minus_di;
      const double dx=(denom>0?100*MathAbs(f.plus_di-f.minus_di)/denom:0);
      dx_count++;
      if(dx_count<=MI_CONTEXT_PERIOD) adx+=dx/MI_CONTEXT_PERIOD;
      else adx+=(dx-adx)/MI_CONTEXT_PERIOD;
   }
   f.adx=adx;
   const int last=MI_CONTEXT_BARS-1;
   f.bar=r[last].time; f.open=r[last].open; f.high=r[last].high;
   f.low=r[last].low; f.close=r[last].close;
   f.prior_high=r[last-1].high;f.prior_low=r[last-1].low;
   for(int i=last-20;i<last;i++)
   {
      f.prior_high=MathMax(f.prior_high,r[i].high);
      f.prior_low=MathMin(f.prior_low,r[i].low);
   }
   return MathIsValidNumber(f.adx) && f.adx>=0 && f.adx<=100.00000001 &&
          MathIsValidNumber(f.plus_di) && MathIsValidNumber(f.minus_di);
}

bool MI_ContextClosed(const datetime bar,const int seconds,const datetime asof)
{
   return bar>0 && seconds>0 && asof>=bar && asof-bar>=seconds;
}

bool MI_ContextHigher(const string symbol,const ENUM_TIMEFRAMES tf,const datetime asof,SMIContextFeatures &f)
{
   MqlRates r[];
   ArraySetAsSeries(r,false);
   if(CopyRates(symbol,tf,1,MI_CONTEXT_BARS,r)!=MI_CONTEXT_BARS ||
      !SeriesInfoInteger(symbol,tf,SERIES_SYNCHRONIZED)) return false;
   const datetime current=iTime(symbol,tf,0);
   if(current<=r[MI_CONTEXT_BARS-1].time || current>asof || r[MI_CONTEXT_BARS-1].time!=iTime(symbol,tf,1) ||
      !MI_ContextClosed(r[MI_CONTEXT_BARS-1].time,PeriodSeconds(tf),asof)) return false;
   return MI_ContextFeatures(r,f);
}

bool mi_context_enabled=false,mi_context_valid=true,mi_context_quote=false;
bool mi_context_adx_filter=false,mi_context_h1_ready=false;
bool mi_context_breakout_filter=false,mi_context_m15_ready=false;
SMIContextFeatures mi_context_h1,mi_context_m15;
int mi_context_file=INVALID_HANDLE;
long mi_context_rows=0,mi_context_buy=0,mi_context_sell=0,mi_context_none=0,mi_context_pending=0;
datetime mi_context_asof=0;
double mi_context_bid=0,mi_context_ask=0;
string mi_context_status="",mi_context_reason="",mi_context_id="";
ulong mi_context_deal=0;

string MI_ContextNum(const double value){return DoubleToString(value,10);}
string MI_ContextHeader(const string prefix)
{
   return prefix+"_status;"+prefix+"_bar;"+prefix+"_open;"+prefix+"_high;"+prefix+"_low;"+
          prefix+"_close;"+prefix+"_ema20;"+prefix+"_ema20_previous;"+prefix+"_atr14;"+
          prefix+"_adx14;"+prefix+"_plus_di;"+prefix+"_minus_di;"+prefix+"_prior_high20;"+prefix+"_prior_low20";
}
string MI_ContextPack(const bool ready,const SMIContextFeatures &f)
{
   if(!ready) return "UNAVAILABLE;;;;;;;;;;;;;";
   return "READY;"+IntegerToString((long)f.bar)+";"+MI_ContextNum(f.open)+";"+MI_ContextNum(f.high)+";"+
          MI_ContextNum(f.low)+";"+MI_ContextNum(f.close)+";"+MI_ContextNum(f.ema)+";"+
          MI_ContextNum(f.ema_previous)+";"+MI_ContextNum(f.atr)+";"+MI_ContextNum(f.adx)+";"+
          MI_ContextNum(f.plus_di)+";"+MI_ContextNum(f.minus_di)+";"+MI_ContextNum(f.prior_high)+";"+
          MI_ContextNum(f.prior_low);
}

void MI_ContextClose()
{
   if(mi_context_file!=INVALID_HANDLE){FileClose(mi_context_file);mi_context_file=INVALID_HANDLE;}
   mi_context_enabled=false;
   mi_context_adx_filter=false;
   mi_context_breakout_filter=false;
}

void MI_ContextStart(const string id,const bool requested,const bool adx_filter=false,const bool breakout_filter=false)
{
   MI_ContextClose();
   mi_context_enabled=requested && MQLInfoInteger(MQL_TESTER) && !MQLInfoInteger(MQL_OPTIMIZATION) && id!="";
   mi_context_adx_filter=mi_context_enabled && adx_filter;
   mi_context_breakout_filter=mi_context_enabled && breakout_filter;
   mi_context_valid=true;
   mi_context_id=id;
   mi_context_rows=0;mi_context_buy=0;mi_context_sell=0;mi_context_none=0;mi_context_pending=0;
   if(!mi_context_enabled) return;
   mi_context_file=FileOpen("marketiris-context-"+id+".csv",FILE_COMMON|FILE_WRITE|FILE_TXT|FILE_ANSI);
   if(mi_context_file==INVALID_HANDLE){mi_context_valid=false;return;}
   const string header="run_id;bar_time;decision_time;signal_id;action;signal_reason;outcome;outcome_reason;deal;quote_status;bid;ask;fast_ema;slow_ema;signal_atr;"+
                       MI_ContextHeader("m15")+";"+MI_ContextHeader("h1")+";"+MI_ContextHeader("h4");
   if(FileWriteString(mi_context_file,header+"\r\n")!=(uint)(StringLen(header)+2)) mi_context_valid=false;
}

void MI_ContextPending()
{
   if(mi_context_enabled) mi_context_pending++;
}

void MI_ContextBegin(const SMarketIrisConfig &config,const SMarketIrisSignal &signal,const bool execution,const MqlRates &rates[])
{
   if(!mi_context_enabled) return;
   mi_context_asof=TimeCurrent();
   mi_context_status=(signal.action==MI_SIGNAL_NONE?"NO_SIGNAL":(execution?"PENDING":"SIGNAL_ONLY"));
   mi_context_reason="";mi_context_deal=0;
   MqlTick quote;
   mi_context_quote=SymbolInfoTick(config.symbol,quote) && quote.time>0 && quote.time<=mi_context_asof &&
                    MathIsValidNumber(quote.bid) && MathIsValidNumber(quote.ask) && quote.bid>0 && quote.ask>=quote.bid;
   mi_context_bid=(mi_context_quote?quote.bid:0);
   mi_context_ask=(mi_context_quote?quote.ask:0);
   ZeroMemory(mi_context_h1);
   mi_context_h1_ready=MI_ContextHigher(config.symbol,PERIOD_H1,mi_context_asof,mi_context_h1);
   ZeroMemory(mi_context_m15);
   mi_context_m15_ready=config.timeframe==PERIOD_M15 && MI_ContextFeatures(rates,mi_context_m15) &&
                       mi_context_m15.bar==signal.bar_time && MI_ContextClosed(mi_context_m15.bar,900,mi_context_asof);
}
void MI_ContextOutcome(const string status,const string reason,const ulong deal=0)
{
   if(!mi_context_enabled) return;
   mi_context_status=status;
   if(mi_context_reason!="" && reason!="") mi_context_reason+="|";
   mi_context_reason+=reason;
   mi_context_deal=deal;
}

// Match the ten-decimal research serialization at the threshold.
bool MI_AdxStrengthPass(const bool ready,const double adx)
{
   return ready && MathIsValidNumber(adx) && adx>=0 && adx<=100.00000001 &&
          StringToDouble(MI_ContextNum(adx))>=25.0;
}

// Match exactly the serialized closed-candle evidence (including equality).
bool MI_BreakoutPass(const bool ready,const SMarketIrisSignal &signal,const SMIContextFeatures &f)
{
   if(!ready || f.bar!=signal.bar_time || !MathIsValidNumber(f.close) ||
      !MathIsValidNumber(f.prior_high) || !MathIsValidNumber(f.prior_low) ||
      f.prior_low<=0 || f.prior_high<f.prior_low || f.close<=0) return false;
   const double close=StringToDouble(MI_ContextNum(f.close));
   if(signal.action==MI_SIGNAL_BUY) return close>=StringToDouble(MI_ContextNum(f.prior_high));
   if(signal.action==MI_SIGNAL_SELL) return close<=StringToDouble(MI_ContextNum(f.prior_low));
   return false;
}

bool MI_ContextAllowsEntry(const SMarketIrisSignal &signal,const bool execution)
{
   if(!execution || signal.action==MI_SIGNAL_NONE) return true;
   if(mi_context_breakout_filter)
   {
      if(MI_BreakoutPass(mi_context_m15_ready,signal,mi_context_m15)) return true;
      MI_ContextOutcome("BLOCKED",(mi_context_m15_ready?"BREAKOUT_NOT_CONFIRMED":"BREAKOUT_DATA_UNAVAILABLE"));
      return false;
   }
   if(!mi_context_adx_filter || MI_AdxStrengthPass(mi_context_h1_ready,mi_context_h1.adx)) return true;
   MI_ContextOutcome("BLOCKED",(mi_context_h1_ready?"ADX_BELOW_THRESHOLD":"ADX_DATA_UNAVAILABLE"));
   return false;
}

void MI_ContextRecord(const SMarketIrisConfig &config,const SMarketIrisSignal &signal)
{
   if(!mi_context_enabled) return;
   mi_context_rows++;
   if(signal.action==MI_SIGNAL_BUY) mi_context_buy++;
   else if(signal.action==MI_SIGNAL_SELL) mi_context_sell++;
   else mi_context_none++;
   if(mi_context_file==INVALID_HANDLE || mi_context_status=="PENDING"){mi_context_valid=false;return;}
   SMIContextFeatures h4;
   ZeroMemory(h4);
   // H1 is the exact decision-time snapshot; H4 remains observational.
   const bool h4_ready=MI_ContextHigher(config.symbol,PERIOD_H4,mi_context_asof,h4);
   const string row=mi_context_id+";"+IntegerToString((long)signal.bar_time)+";"+IntegerToString((long)mi_context_asof)+";"+
       signal.id+";"+MI_ActionName(signal.action)+";"+signal.reason+";"+mi_context_status+";"+mi_context_reason+";"+
       StringFormat("%I64u",mi_context_deal)+";"+(mi_context_quote?"READY":"UNAVAILABLE")+";"+
       (mi_context_quote?MI_ContextNum(mi_context_bid):"")+";"+(mi_context_quote?MI_ContextNum(mi_context_ask):"")+";"+
       MI_ContextNum(signal.fast_ema)+";"+MI_ContextNum(signal.slow_ema)+";"+MI_ContextNum(signal.atr)+";"+
       MI_ContextPack(mi_context_m15_ready,mi_context_m15)+";"+MI_ContextPack(mi_context_h1_ready,mi_context_h1)+";"+MI_ContextPack(h4_ready,h4);
   if(FileWriteString(mi_context_file,row+"\r\n")!=(uint)(StringLen(row)+2)) mi_context_valid=false;
}

bool MI_ContextExport(const string id)
{
   if(!mi_context_enabled) return true;
   if(mi_context_file==INVALID_HANDLE || !mi_context_valid || mi_context_rows<=0) return false;
   FileFlush(mi_context_file);
   FileClose(mi_context_file);mi_context_file=INVALID_HANDLE;
   const int file=FileOpen("marketiris-context-"+id+"-counts.csv",FILE_COMMON|FILE_WRITE|FILE_CSV|FILE_ANSI,';');
   if(file==INVALID_HANDLE) return false;
   const bool ok=FileWrite(file,"run_id","rows","buy","sell","none","pending_warnings")>0 &&
                 FileWrite(file,id,mi_context_rows,mi_context_buy,mi_context_sell,mi_context_none,mi_context_pending)>0;
   FileFlush(file);FileClose(file);
   return ok;
}
#endif
