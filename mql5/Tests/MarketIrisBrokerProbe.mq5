#property description "Read-only demo authorization and market-data probe; no trading."

// Persist progress before potentially blocking history operations.
void MI_ProbeProgress(const string phase,const int attempt=0,const int bars=0,const int error=0)
{
   const string message=StringFormat("phase=%s attempt=%d bars=%d error=%d",phase,attempt,bars,error);
   Print("[MarketIrisProbe] ",message);
   const int handle=FileOpen("marketiris-broker-progress.txt",FILE_WRITE|FILE_READ|FILE_TXT|FILE_ANSI|FILE_SHARE_READ);
   if(handle!=INVALID_HANDLE)
   {
      FileSeek(handle,0,SEEK_END);
      FileWriteString(handle,message+"\r\n");
      FileFlush(handle);
      FileClose(handle);
   }
}

void OnStart()
{
   MI_ProbeProgress("START");
   const ulong auth_deadline=GetTickCount64()+60000;
   bool connected=false,configured=false,demo=false,selected=false,synchronized=false;
   bool history_ready=false;
   string server="";
   int bars=0,history_error=0;
   datetime first=0,last=0;
   const datetime from=D'2025.01.06 00:00';
   const datetime to=D'2025.02.01 00:00';
   while(!IsStopped() && GetTickCount64()<auth_deadline)
   {
      connected=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);
      configured=(AccountInfoInteger(ACCOUNT_LOGIN)>0);
      demo=(AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO);
      server=AccountInfoString(ACCOUNT_SERVER);
      if(connected && configured && demo && server=="LiteFinance-MT5-Demo") break;
      Sleep(250);
   }
   if(connected && configured && demo && server=="LiteFinance-MT5-Demo" && !IsStopped())
   {
      MI_ProbeProgress("AUTHORIZED");
      ResetLastError();
      selected=SymbolSelect("EURUSD",true);
      MI_ProbeProgress(selected?"SYMBOL_SELECTED":"SYMBOL_UNAVAILABLE",0,0,GetLastError());
      if(selected)
      {
         // CopyRates can wait internally while MT5 downloads/builds timeseries.
         // Limit calls, not only the surrounding loop; a separate host watchdog
         // bounds any call that does not return.
         MqlRates rates[];
         ArraySetAsSeries(rates,false);
         const ulong history_deadline=GetTickCount64()+180000;
         for(int attempt=1; attempt<=3 && !IsStopped() && GetTickCount64()<history_deadline; attempt++)
         {
            MI_ProbeProgress("COPY_BEGIN",attempt);
            ResetLastError();
            bars=CopyRates("EURUSD",PERIOD_M15,from,to-1,rates);
            history_error=GetLastError();
            MI_ProbeProgress("COPY_RETURN",attempt,bars,history_error);
            synchronized=(bool)SeriesInfoInteger("EURUSD",PERIOD_M15,SERIES_SYNCHRONIZED);
            first=0;
            last=0;
            if(bars>0)
            {
               first=rates[0].time;
               last=rates[bars-1].time;
            }
            history_ready=(bars>1000 && first>=from && first<=from+86400 &&
                           last>=to-2*86400 && last<to && last>first);
            if(synchronized && history_ready) break;
            Sleep(1500);
         }
      }
   }
   // Recheck connection at completion rather than trusting a stale auth result.
   connected=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);
   configured=(AccountInfoInteger(ACCOUNT_LOGIN)>0);
   demo=(AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO);
   server=AccountInfoString(ACCOUNT_SERVER);
   const bool pass=(connected && configured && demo && server=="LiteFinance-MT5-Demo" &&
                    selected && synchronized && history_ready);
   MI_ProbeProgress(pass?"COMPLETE":"INCOMPLETE",0,bars,history_error);
   const int handle=FileOpen("marketiris-broker-probe.txt",FILE_WRITE|FILE_TXT|FILE_UNICODE);
   if(handle==INVALID_HANDLE)
   {
      Print("[MarketIrisProbe] WRITE_FAILED ",GetLastError());
      TerminalClose(2);
      return;
   }
   FileWriteString(handle,StringFormat("account_configured=%d\r\nconnected=%d\r\ndemo_mode=%d\r\naccount_server=%s\r\nsymbol_selected=%d\r\nseries_synchronized=%d\r\nhistory_ready=%d\r\nhistory_bars=%d\r\nhistory_first=%I64d\r\nhistory_last=%I64d\r\nhistory_error=%d\r\ncommon_path=%s\r\ndata_path=%s\r\n",
                   (configured?1:0),(connected?1:0),(demo?1:0),server,
                   (selected?1:0),(synchronized?1:0),(history_ready?1:0),bars,
                   (long)first,(long)last,history_error,
                   TerminalInfoString(TERMINAL_COMMONDATA_PATH),TerminalInfoString(TERMINAL_DATA_PATH)));
   FileFlush(handle);
   FileClose(handle);
   PrintFormat("[MarketIrisProbe] connected=%d demo=%d synchronized=%d bars=%d",
               (connected?1:0),(demo?1:0),(synchronized?1:0),bars);
   if(!TerminalClose(pass?0:1)) Print("[MarketIrisProbe] CLOSE_REQUEST_FAILED ",GetLastError());
}
