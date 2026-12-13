#property description "Read-only demo authorization and market-data probe; no trading."

void OnStart()
{
   const ulong deadline=GetTickCount64()+90000;
   bool connected=false,configured=false,demo=false,selected=false,synchronized=false;
   bool history_ready=false;
   int bars=0;
   string server="";
   MqlRates rates[];
   while(!IsStopped() && GetTickCount64()<deadline)
   {
      connected=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);
      configured=(AccountInfoInteger(ACCOUNT_LOGIN)>0);
      demo=(AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO);
      server=AccountInfoString(ACCOUNT_SERVER);
      if(connected && configured && demo)
      {
         selected=SymbolSelect("EURUSD",true);
         if(selected)
         {
            bars=CopyRates("EURUSD",PERIOD_M15,D'2025.01.06 00:00',D'2025.01.31 23:59',rates);
            synchronized=(bool)SeriesInfoInteger("EURUSD",PERIOD_M15,SERIES_SYNCHRONIZED);
            history_ready=(bars>1000);
            if(synchronized && history_ready) break;
         }
      }
      Sleep(500);
   }
   const int handle=FileOpen("marketiris-broker-probe.txt",FILE_WRITE|FILE_TXT|FILE_UNICODE);
   if(handle==INVALID_HANDLE)
   {
      Print("[MarketIrisProbe] WRITE_FAILED ",GetLastError());
      return;
   }
   FileWriteString(handle,StringFormat("account_configured=%d\r\nconnected=%d\r\ndemo_mode=%d\r\naccount_server=%s\r\nsymbol_selected=%d\r\nseries_synchronized=%d\r\nhistory_ready=%d\r\nhistory_bars=%d\r\ncommon_path=%s\r\ndata_path=%s\r\n",
                   (configured?1:0),(connected?1:0),(demo?1:0),server,
                   (selected?1:0),(synchronized?1:0),(history_ready?1:0),bars,
                   TerminalInfoString(TERMINAL_COMMONDATA_PATH),TerminalInfoString(TERMINAL_DATA_PATH)));
   FileClose(handle);
   PrintFormat("[MarketIrisProbe] connected=%d demo=%d synchronized=%d bars=%d",
               (connected?1:0),(demo?1:0),(synchronized?1:0),bars);
}
