#ifndef MARKETIRIS_EXPOSURE_MQH
#define MARKETIRIS_EXPOSURE_MQH

bool MI_AccountFlat() {return PositionsTotal()==0 && OrdersTotal()==0;}

bool MI_DailyGrossLoss(const datetime now,double &loss)
{
   loss=0.0;
   MqlDateTime day;
   if(now<=0 || !TimeToStruct(now,day)) return false;
   day.hour=0; day.min=0; day.sec=0;
   const datetime start=StructToTime(day);
   if(start<=0 || !HistorySelect(start,now)) return false;
   const int count=HistoryDealsTotal();
   for(int i=0;i<count;i++)
   {
      const ulong ticket=HistoryDealGetTicket(i);
      if(ticket==0) return false;
      double profit,commission,swap,fee;
      if(!HistoryDealGetDouble(ticket,DEAL_PROFIT,profit) ||
         !HistoryDealGetDouble(ticket,DEAL_COMMISSION,commission) ||
         !HistoryDealGetDouble(ticket,DEAL_SWAP,swap) ||
         !HistoryDealGetDouble(ticket,DEAL_FEE,fee) ||
         !MathIsValidNumber(profit) || !MathIsValidNumber(commission) ||
         !MathIsValidNumber(swap) || !MathIsValidNumber(fee)) return false;
      // Negative cash adjustments count conservatively; gains never offset losses.
      loss+=MathMax(0.0,-profit)+MathMax(0.0,-commission)+
            MathMax(0.0,-swap)+MathMax(0.0,-fee);
   }
   return MathIsValidNumber(loss);
}
#endif
