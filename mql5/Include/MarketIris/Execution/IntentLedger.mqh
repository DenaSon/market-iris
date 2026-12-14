#ifndef MARKETIRIS_INTENT_LEDGER_MQH
#define MARKETIRIS_INTENT_LEDGER_MQH

// Local account-wide exclusive ledger. An uncertain submission blocks further entries.
class CMIIntentLedger
{
private:
   int m_handle;
   bool m_tester;
   bool m_pending;
   datetime m_last;

   bool Store(const datetime bar,const bool pending)
   {
      if(bar<=0) return false;
      if(!m_tester)
      {
         if(m_handle==INVALID_HANDLE || !FileSeek(m_handle,0,SEEK_SET)) return false;
         if(FileWriteLong(m_handle,(long)bar)!=8 ||
            FileWriteLong(m_handle,(long)(pending?1:0))!=8) return false;
         FileFlush(m_handle);
         if(FileSize(m_handle)!=16 || !FileSeek(m_handle,0,SEEK_SET)) return false;
         const long stored_bar=FileReadLong(m_handle);
         const long stored_state=FileReadLong(m_handle);
         if(stored_bar!=(long)bar || stored_state!=(pending?1:0)) return false;
      }
      m_last=bar; m_pending=pending;
      return true;
   }

public:
   CMIIntentLedger()
   {m_handle=INVALID_HANDLE; m_tester=false; m_pending=false; m_last=0;}

   void Close()
   {
      if(m_handle!=INVALID_HANDLE) FileClose(m_handle);
      m_handle=INVALID_HANDLE;
   }
   void Reset()
   {Close();m_pending=false;m_last=0;m_tester=false;}

   bool Open(const bool tester,const long login,string &reason)
   {
      Close(); reason=""; m_tester=tester;
      if(tester) return true;
      if(login<=0) {reason="INVALID_ACCOUNT";return false;}
      const string name=StringFormat("MarketIris-demo-%I64d.bin",login);
      // No FILE_SHARE flags; hold the handle through validation and send.
      m_handle=FileOpen(name,FILE_COMMON|FILE_BIN|FILE_READ|FILE_WRITE);
      if(m_handle==INVALID_HANDLE) {reason="LEDGER_UNAVAILABLE";return false;}
      const ulong size=FileSize(m_handle);
      if(size==0) {m_pending=false;m_last=0;return true;}
      if(size!=16) {reason="LEDGER_CORRUPT";Close();return false;}
      const long timestamp=FileReadLong(m_handle);
      const long state=FileReadLong(m_handle);
      if(timestamp<=0 || (state!=0 && state!=1))
      {reason="LEDGER_CORRUPT";Close();return false;}
      m_last=(datetime)timestamp; m_pending=(state==1);
      return true;
   }

   bool Eligible(const datetime bar,string &reason)
   {
      if(m_pending) {reason="UNRESOLVED_TRADE_INTENT";return false;}
      if(bar<=0 || bar<=m_last) {reason="DUPLICATE_OR_OLD_TRADE_INTENT";return false;}
      reason="";return true;
   }

   bool Begin(const datetime bar,string &reason)
   {
      if(!Eligible(bar,reason)) return false;
      if(!Store(bar,true)) {reason="INTENT_PERSIST_FAILED";return false;}
      return true;
   }

   bool Confirm()
   {
      if(!m_pending) return false;
      return Store(m_last,false);
   }

   // Only the observed definitive rejection is recoverable. A positive
   // OrderSend return alone is not proof of execution or non-execution.
   // Preserve the consumed bar and clear pending only via verified storage.
   bool ResolveMarketClosed(const MqlTradeResult &result,const bool same_account,
                            const bool account_flat,const bool connected)
   {
      if(result.retcode!=TRADE_RETCODE_MARKET_CLOSED || result.deal!=0 ||
         result.order!=0 || result.volume!=0.0 || result.retcode_external!=0 ||
         !same_account || !account_flat || !connected)
         return false;
      return Confirm();
   }
};
#endif
