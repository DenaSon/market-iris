#ifndef MARKETIRIS_TESTER_REPORT_MQH
#define MARKETIRIS_TESTER_REPORT_MQH

// Run-scoped result from the actual local Strategy Tester, never from a live account.
bool MI_ValidRunId(const string id)
{
   if(StringLen(id)!=32) return false;
   for(int i=0;i<32;i++)
   {
      const ushort c=StringGetCharacter(id,i);
      if(!((c>=48 && c<=57) || (c>=97 && c<=102))) return false;
   }
   return true;
}

double MI_ExportTesterReport(const string run_id,const bool execution,
                             const int fast,const int slow,const int atr_period,
                             const double risk_pct,const double daily_pct,
                             const double max_lots,const double stop_atr,
                             const double reward,const int spread,const int deviation,
                             const int age,const long tick_count,
                             const datetime first_tick,const datetime last_tick,const bool research_adx=false,const bool research_breakout=false)
{
   const double profit=TesterStatistics(STAT_PROFIT);
   if(!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION) ||
      !MI_ValidRunId(run_id)) return profit;
   const string name="marketiris-backtest-"+run_id+".csv";
   const int handle=FileOpen(name,FILE_COMMON|FILE_WRITE|FILE_CSV|FILE_ANSI,';');
   if(handle==INVALID_HANDLE)
   {
      Print("[MarketIris] TESTER_EXPORT_FAILED ",GetLastError());
      return profit;
   }
   FileWrite(handle,"schema","run_id","symbol","timeframe","server","currency","leverage",
             "execution","fast_ema","slow_ema","atr_period","risk_pct","daily_pct","max_lots",
             "stop_atr","reward","spread_points","deviation_points","max_age_seconds",
             "ticks","first_tick","last_tick","deposit","net_profit","gross_profit","gross_loss",
             "trades","winning_trades","losing_trades","deals","equity_dd_money","equity_dd_pct",
             "expectancy","research_adx","research_breakout");
   const uint written=FileWrite(handle,1,run_id,_Symbol,EnumToString(_Period),
             AccountInfoString(ACCOUNT_SERVER),AccountInfoString(ACCOUNT_CURRENCY),
             AccountInfoInteger(ACCOUNT_LEVERAGE),(execution?1:0),fast,slow,atr_period,
             risk_pct,daily_pct,max_lots,stop_atr,reward,spread,deviation,age,tick_count,
             (long)first_tick,(long)last_tick,TesterStatistics(STAT_INITIAL_DEPOSIT),profit,
             TesterStatistics(STAT_GROSS_PROFIT),TesterStatistics(STAT_GROSS_LOSS),
             (long)TesterStatistics(STAT_TRADES),(long)TesterStatistics(STAT_PROFIT_TRADES),
             (long)TesterStatistics(STAT_LOSS_TRADES),(long)TesterStatistics(STAT_DEALS),
             TesterStatistics(STAT_EQUITY_DD),TesterStatistics(STAT_EQUITY_DDREL_PERCENT),
             TesterStatistics(STAT_EXPECTED_PAYOFF),(research_adx?1:0),(research_breakout?1:0));
   FileFlush(handle);
   FileClose(handle);
   if(written==0) Print("[MarketIris] TESTER_EXPORT_FAILED ",GetLastError());
   else Print("[MarketIris] TESTER_EXPORT_COMPLETE ",run_id);
   return profit;
}
#endif
