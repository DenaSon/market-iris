#ifndef MARKETIRIS_DEMO_EXECUTION_MQH
#define MARKETIRIS_DEMO_EXECUTION_MQH
#include <MarketIris/Risk/RiskMath.mqh>
#include <MarketIris/Positions/Exposure.mqh>
#include <MarketIris/Execution/IntentLedger.mqh>
#include <MarketIris/Logging/Logger.mqh>
#include <MarketIris/Testing/TesterAudit.mqh>
#include <MarketIris/Testing/SignalContext.mqh>

class CMIDemoExecution
{
private:
   CMIIntentLedger m_ledger;

   void Reject(const SMarketIrisConfig &config,const SMarketIrisSignal &signal,const string reason)
   {
      MI_ContextOutcome("BLOCKED",reason);
      MI_Log("WARN","ENTRY_BLOCKED",config.symbol,config.timeframe,"id="+signal.id+" reason="+reason);
   }

   bool Prepare(const SMarketIrisConfig &config,const SMIRiskConfig &risk,
                const SMarketIrisSignal &signal,MqlTradeRequest &request,MqlTick &tick,string &reason)
   {
      const bool tester=(bool)MQLInfoInteger(MQL_TESTER);
      if(!MI_ExecutionAllowed(risk.demo_execution,tester,
                             (ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE)))
      {reason="ACCOUNT_OR_MODE_BLOCKED";return false;}
      if(!MQLInfoInteger(MQL_TRADE_ALLOWED) ||
         (!tester && (!TerminalInfoInteger(TERMINAL_CONNECTED) ||
         !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) ||
         !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) ||
         !AccountInfoInteger(ACCOUNT_TRADE_EXPERT))))
      {reason="TRADING_NOT_ALLOWED";return false;}
      if(signal.action!=MI_SIGNAL_BUY && signal.action!=MI_SIGNAL_SELL)
      {reason="NO_ENTRY_SIGNAL";return false;}
      const datetime now=TimeCurrent();
      const datetime current_bar=iTime(config.symbol,config.timeframe,0);
      if(signal.bar_time!=iTime(config.symbol,config.timeframe,1) ||
         !MI_IsFreshSignal(signal.bar_time,current_bar,now,PeriodSeconds(config.timeframe),
                           risk.max_signal_age_seconds))
      {reason="STALE_SIGNAL";return false;}
      if(!MI_AccountFlat()) {reason="ACCOUNT_HAS_EXPOSURE";return false;}

      double point,tick_size,min_lot,max_lot,step,volume_limit;
      long digits,stops,mode,execution,filling,orders;
      if(!SymbolInfoTick(config.symbol,tick) ||
         !SymbolInfoDouble(config.symbol,SYMBOL_POINT,point) ||
         !SymbolInfoDouble(config.symbol,SYMBOL_TRADE_TICK_SIZE,tick_size) ||
         !SymbolInfoDouble(config.symbol,SYMBOL_VOLUME_MIN,min_lot) ||
         !SymbolInfoDouble(config.symbol,SYMBOL_VOLUME_MAX,max_lot) ||
         !SymbolInfoDouble(config.symbol,SYMBOL_VOLUME_STEP,step) ||
         !SymbolInfoDouble(config.symbol,SYMBOL_VOLUME_LIMIT,volume_limit) ||
         !SymbolInfoInteger(config.symbol,SYMBOL_DIGITS,digits) ||
         !SymbolInfoInteger(config.symbol,SYMBOL_TRADE_STOPS_LEVEL,stops) ||
         !SymbolInfoInteger(config.symbol,SYMBOL_TRADE_MODE,mode) ||
         !SymbolInfoInteger(config.symbol,SYMBOL_TRADE_EXEMODE,execution) ||
         !SymbolInfoInteger(config.symbol,SYMBOL_FILLING_MODE,filling) ||
         !SymbolInfoInteger(config.symbol,SYMBOL_ORDER_MODE,orders))
      {reason="SYMBOL_PROPERTIES_UNAVAILABLE";return false;}
      if(point<=0 || !MathIsValidNumber(point) || tick.time<=0 || now<tick.time ||
         now-tick.time>risk.max_signal_age_seconds || !MathIsValidNumber(tick.bid) ||
         !MathIsValidNumber(tick.ask) || tick.bid<=0 || tick.ask<tick.bid ||
         (tick.ask-tick.bid)/point>risk.max_spread_points+1e-8)
      {reason="INVALID_QUOTE_OR_SPREAD";return false;}
      const bool buy=(signal.action==MI_SIGNAL_BUY);
      if(mode!=SYMBOL_TRADE_MODE_FULL && !(buy && mode==SYMBOL_TRADE_MODE_LONGONLY) &&
         !(!buy && mode==SYMBOL_TRADE_MODE_SHORTONLY))
      {reason="SYMBOL_DIRECTION_BLOCKED";return false;}
      if((orders & SYMBOL_ORDER_MARKET)==0 || (orders & SYMBOL_ORDER_SL)==0 ||
         (orders & SYMBOL_ORDER_TP)==0)
      {reason="PROTECTED_MARKET_ORDER_UNSUPPORTED";return false;}
      if(execution!=SYMBOL_TRADE_EXECUTION_REQUEST && execution!=SYMBOL_TRADE_EXECUTION_INSTANT &&
         !(execution==SYMBOL_TRADE_EXECUTION_MARKET && (filling & SYMBOL_FILLING_FOK)!=0))
      {reason="FOK_EXECUTION_UNSUPPORTED";return false;}

      double entry,sl,tp,gross_loss;
      if(!MI_BuildStops(signal.action,tick.bid,tick.ask,signal.atr,tick_size,(int)digits,
                        (double)stops*point,risk,entry,sl,tp))
      {reason="INVALID_PROTECTIVE_STOPS";return false;}
      if(!MI_DailyGrossLoss(now,gross_loss)) {reason="DAILY_HISTORY_UNAVAILABLE";return false;}
      const double budget=MI_RiskBudget(AccountInfoDouble(ACCOUNT_EQUITY),gross_loss,risk);
      if(budget<=0) {reason="DAILY_LOSS_LIMIT";return false;}
      const ENUM_ORDER_TYPE type=(buy?ORDER_TYPE_BUY:ORDER_TYPE_SELL);
      const double worst_entry=entry+(buy?1.0:-1.0)*risk.deviation_points*point;
      double min_profit;
      if(worst_entry<=0 || min_lot<=0 || !OrderCalcProfit(type,config.symbol,min_lot,worst_entry,sl,min_profit) ||
         !MathIsValidNumber(min_profit) || min_profit>=0)
      {reason="RISK_ESTIMATE_UNAVAILABLE";return false;}
      const double cap=budget/(-min_profit*1.10)*min_lot;
      double max_allowed=MathMin(max_lot,risk.max_lots);
      if(volume_limit>0) max_allowed=MathMin(max_allowed,volume_limit);
      const double volume=MI_FloorVolume(cap,min_lot,max_allowed,step);
      double estimated_profit,margin;
      if(volume<=0 || !OrderCalcProfit(type,config.symbol,volume,worst_entry,sl,estimated_profit) ||
         !MathIsValidNumber(estimated_profit) || estimated_profit>=0 || -estimated_profit*1.10>budget ||
         !OrderCalcMargin(type,config.symbol,volume,entry,margin) ||
         !MathIsValidNumber(margin) || margin<=0 || margin>AccountInfoDouble(ACCOUNT_MARGIN_FREE))
      {reason="VOLUME_OR_MARGIN_LIMIT";return false;}

      ZeroMemory(request);
      request.action=TRADE_ACTION_DEAL; request.symbol=config.symbol; request.magic=risk.magic;
      request.type=type; request.volume=volume; request.price=entry;
      request.sl=sl; request.tp=tp; request.deviation=(ulong)risk.deviation_points;
      request.type_filling=ORDER_FILLING_FOK; request.comment="MarketIris demo";
      MqlTradeCheckResult check={};
      if(!OrderCheck(request,check) || (check.retcode!=0 && check.retcode!=TRADE_RETCODE_DONE))
      {reason=StringFormat("ORDER_CHECK_REJECTED_%u",check.retcode);return false;}
      reason="";return true;
   }

public:
   void Reset() {m_ledger.Reset();}

   void Process(const SMarketIrisConfig &config,const SMIRiskConfig &risk,const SMarketIrisSignal &signal)
   {
      if(!risk.demo_execution || signal.action==MI_SIGNAL_NONE) return;
      const bool tester=(bool)MQLInfoInteger(MQL_TESTER);
      const long login=AccountInfoInteger(ACCOUNT_LOGIN);
      string reason;
      if(!MI_ExecutionAllowed(risk.demo_execution,tester,
                              (ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE)))
      {Reject(config,signal,"ACCOUNT_OR_MODE_BLOCKED");return;}
      if(!m_ledger.Open(tester,login,reason))
      {Reject(config,signal,reason);return;}
      if(!m_ledger.Eligible(signal.bar_time,reason))
      {Reject(config,signal,reason);m_ledger.Close();return;}
      MqlTradeRequest request={};
      MqlTick quote;
      if(!Prepare(config,risk,signal,request,quote,reason))
      {Reject(config,signal,reason);m_ledger.Close();return;}
      if(!m_ledger.Begin(signal.bar_time,reason))
      {Reject(config,signal,reason);m_ledger.Close();return;}

      MqlTick current;
      if(AccountInfoInteger(ACCOUNT_LOGIN)!=login || !MI_AccountFlat() ||
         !MI_ExecutionAllowed(risk.demo_execution,tester,
                              (ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE)) ||
         !SymbolInfoTick(config.symbol,current) || current.bid!=quote.bid || current.ask!=quote.ask ||
         signal.bar_time!=iTime(config.symbol,config.timeframe,1))
      {
         Reject(config,signal,"PRE_SEND_STATE_CHANGED");
         // No submission; consume this intent. Persistence failure leaves it blocked.
         if(!m_ledger.Confirm()) Reject(config,signal,"INTENT_PERSIST_FAILED");
         m_ledger.Close();return;
      }

      MqlTradeResult result={};
      const bool sent=OrderSend(request,result);
      if(tester && sent) MI_AuditFill(request,result,quote);
      bool confirmed=false;
      if(sent && result.retcode==TRADE_RETCODE_DONE && result.deal>0 &&
         PositionSelect(config.symbol) && PositionsTotal()==1 && OrdersTotal()==0)
      {
         const double tolerance=SymbolInfoDouble(config.symbol,SYMBOL_TRADE_TICK_SIZE)*0.1;
         const double volume_step=SymbolInfoDouble(config.symbol,SYMBOL_VOLUME_STEP);
         const ENUM_POSITION_TYPE wanted=(signal.action==MI_SIGNAL_BUY?POSITION_TYPE_BUY:POSITION_TYPE_SELL);
         confirmed=((ulong)PositionGetInteger(POSITION_MAGIC)==risk.magic &&
                    PositionGetInteger(POSITION_TYPE)==wanted &&
                    PositionGetDouble(POSITION_SL)>0 && PositionGetDouble(POSITION_TP)>0 &&
                    tolerance>0 && volume_step>0 &&
                    MathAbs(PositionGetDouble(POSITION_SL)-request.sl)<=tolerance &&
                    MathAbs(PositionGetDouble(POSITION_TP)-request.tp)<=tolerance &&
                    MathAbs(PositionGetDouble(POSITION_VOLUME)-request.volume)<volume_step*0.1);
      }
      const ulong audit_deal=(sent && result.retcode==TRADE_RETCODE_DONE?result.deal:0);
      if(confirmed && m_ledger.Confirm())
      {
         MI_ContextOutcome("CONFIRMED","",audit_deal);
         MI_Log("INFO","DEMO_ORDER_CONFIRMED",config.symbol,config.timeframe,
                StringFormat("id=%s retcode=%u deal=%I64u volume=%.8f sl=%.10g tp=%.10g",
                             signal.id,result.retcode,result.deal,request.volume,request.sl,request.tp));
      }
      else if(m_ledger.ResolveMarketClosed(result,
                  AccountInfoInteger(ACCOUNT_LOGIN)==login,MI_AccountFlat(),
                  tester || (bool)TerminalInfoInteger(TERMINAL_CONNECTED)))
      {
         // Definitive non-execution; never resend this signal.
         Reject(config,signal,"ORDER_SEND_REJECTED_10018");
      }
      else
      {
         MI_ContextOutcome("UNRESOLVED",StringFormat("TRADE_INTENT_UNRESOLVED_%u",result.retcode),audit_deal);
         MI_Log("ERROR","TRADE_INTENT_UNRESOLVED",config.symbol,config.timeframe,
                StringFormat("id=%s retcode=%u deal=%I64u MANUAL_RECONCILIATION_REQUIRED",
                             signal.id,result.retcode,result.deal));
      }
      m_ledger.Close();
   }
};
#endif
