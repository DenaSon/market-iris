#ifndef MARKETIRIS_TESTER_AUDIT_MQH
#define MARKETIRIS_TESTER_AUDIT_MQH

// Observational only. No order placement, risk decisions or live file writes.
struct SMIAuditFill
{
   ulong deal;
   bool buy;
   double requested;
   double bid;
   double ask;
   double point;
};
SMIAuditFill mi_audit_fills[];
bool mi_audit_enabled=false;
bool mi_audit_valid=true;
long mi_audit_spread_samples=0;
long mi_audit_invalid_quotes=0;
double mi_audit_spread_sum=0;
double mi_audit_spread_max=0;

void MI_AuditStart(const string run_id)
{
   mi_audit_enabled=(MQLInfoInteger(MQL_TESTER) && !MQLInfoInteger(MQL_OPTIMIZATION) && run_id!="");
   mi_audit_valid=true;
   ArrayFree(mi_audit_fills);
   mi_audit_spread_samples=0;
   mi_audit_invalid_quotes=0;
   mi_audit_spread_sum=0;
   mi_audit_spread_max=0;
}

void MI_AuditTick()
{
   if(!mi_audit_enabled) return;
   MqlTick tick;
   if(!SymbolInfoTick(_Symbol,tick) || _Point<=0 ||
      !MathIsValidNumber(tick.bid) || !MathIsValidNumber(tick.ask) ||
      tick.bid<=0 || tick.ask<tick.bid)
   {
      mi_audit_invalid_quotes++;
      return;
   }
   const double spread=(tick.ask-tick.bid)/_Point;
   mi_audit_spread_samples++;
   mi_audit_spread_sum+=spread;
   mi_audit_spread_max=MathMax(mi_audit_spread_max,spread);
}

void MI_AuditFill(const MqlTradeRequest &request,const MqlTradeResult &result,const MqlTick &quote)
{
   if(!mi_audit_enabled || result.retcode!=TRADE_RETCODE_DONE || result.deal==0) return;
   const int n=ArraySize(mi_audit_fills);
   if(ArrayResize(mi_audit_fills,n+1,128)!=n+1)
   {
      mi_audit_valid=false;
      return;
   }
   mi_audit_fills[n].deal=result.deal;
   mi_audit_fills[n].buy=(request.type==ORDER_TYPE_BUY);
   mi_audit_fills[n].requested=request.price;
   mi_audit_fills[n].bid=quote.bid;
   mi_audit_fills[n].ask=quote.ask;
   mi_audit_fills[n].point=SymbolInfoDouble(request.symbol,SYMBOL_POINT);
}

bool MI_AuditExportDeals(const string prefix)
{
   if(!HistorySelect(0,TimeCurrent()+86400)) return false;
   const int file=FileOpen(prefix+"-deals.csv",FILE_COMMON|FILE_WRITE|FILE_CSV|FILE_ANSI,';');
   if(file==INVALID_HANDLE) return false;
   bool ok=(FileWrite(file,"ticket","order","position","time_msc","symbol","type","entry","reason",
                      "volume","price","profit","commission","swap","fee")>0);
   const int total=HistoryDealsTotal();
   for(int i=0;i<total && ok;i++)
   {
      const ulong ticket=HistoryDealGetTicket(i);
      if(ticket==0){ok=false;break;}
      double profit,commission,swap,fee,volume,price;
      if(!HistoryDealGetDouble(ticket,DEAL_PROFIT,profit) ||
         !HistoryDealGetDouble(ticket,DEAL_COMMISSION,commission) ||
         !HistoryDealGetDouble(ticket,DEAL_SWAP,swap) ||
         !HistoryDealGetDouble(ticket,DEAL_FEE,fee) ||
         !HistoryDealGetDouble(ticket,DEAL_VOLUME,volume) ||
         !HistoryDealGetDouble(ticket,DEAL_PRICE,price))
      {ok=false;break;}
      ok=(FileWrite(file,ticket,HistoryDealGetInteger(ticket,DEAL_ORDER),
                    HistoryDealGetInteger(ticket,DEAL_POSITION_ID),
                    HistoryDealGetInteger(ticket,DEAL_TIME_MSC),
                    HistoryDealGetString(ticket,DEAL_SYMBOL),
                    EnumToString((ENUM_DEAL_TYPE)HistoryDealGetInteger(ticket,DEAL_TYPE)),
                    EnumToString((ENUM_DEAL_ENTRY)HistoryDealGetInteger(ticket,DEAL_ENTRY)),
                    EnumToString((ENUM_DEAL_REASON)HistoryDealGetInteger(ticket,DEAL_REASON)),
                    volume,price,profit,commission,swap,fee)>0);
   }
   FileFlush(file);
   FileClose(file);
   return ok;
}

bool MI_AuditExportFills(const string prefix)
{
   const int file=FileOpen(prefix+"-fills.csv",FILE_COMMON|FILE_WRITE|FILE_CSV|FILE_ANSI,';');
   if(file==INVALID_HANDLE) return false;
   bool ok=(FileWrite(file,"deal","side","requested","bid","ask","point")>0);
   for(int i=0;i<ArraySize(mi_audit_fills) && ok;i++)
      ok=(FileWrite(file,mi_audit_fills[i].deal,(mi_audit_fills[i].buy?"buy":"sell"),
                    mi_audit_fills[i].requested,mi_audit_fills[i].bid,
                    mi_audit_fills[i].ask,mi_audit_fills[i].point)>0);
   FileFlush(file);
   FileClose(file);
   return ok;
}

bool MI_AuditExport(const string run_id)
{
   if(!mi_audit_enabled || !mi_audit_valid || mi_audit_spread_samples<=0) return false;
   const string prefix="marketiris-audit-"+run_id;
   if(!MI_AuditExportDeals(prefix) || !MI_AuditExportFills(prefix)) return false;
   const int file=FileOpen(prefix+"-quotes.csv",FILE_COMMON|FILE_WRITE|FILE_CSV|FILE_ANSI,';');
   if(file==INVALID_HANDLE) return false;
   const bool ok=(FileWrite(file,"run_id","spread_samples","invalid_quotes","spread_sum_points","spread_max_points","fill_count")>0 &&
                  FileWrite(file,run_id,mi_audit_spread_samples,mi_audit_invalid_quotes,
                            mi_audit_spread_sum,mi_audit_spread_max,ArraySize(mi_audit_fills))>0);
   FileFlush(file);
   FileClose(file);
   return ok;
}
#endif
