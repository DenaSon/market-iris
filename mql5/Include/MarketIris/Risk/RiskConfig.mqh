#ifndef MARKETIRIS_RISK_CONFIG_MQH
#define MARKETIRIS_RISK_CONFIG_MQH

struct SMIRiskConfig
{
   bool demo_execution;
   double risk_pct;
   double daily_loss_pct;
   double max_lots;
   double stop_atr;
   double reward_ratio;
   int max_spread_points;
   int deviation_points;
   int max_signal_age_seconds;
   ulong magic;
};

bool MI_LoadRiskConfig(SMIRiskConfig &risk,string &reason,
                       const bool demo_execution=false,const double risk_pct=0.5,
                       const double daily_loss_pct=2.0,const double max_lots=0.1,
                       const double stop_atr=2.0,const double reward_ratio=2.0,
                       const int max_spread_points=30,const int deviation_points=10,
                       const int max_signal_age_seconds=60,const ulong magic=20260101)
{
   reason="";
   if(!MathIsValidNumber(risk_pct) || risk_pct<=0 || risk_pct>1.0 ||
      !MathIsValidNumber(daily_loss_pct) || daily_loss_pct<risk_pct || daily_loss_pct>3.0 ||
      !MathIsValidNumber(max_lots) || max_lots<=0 || max_lots>1.0 ||
      !MathIsValidNumber(stop_atr) || stop_atr<1.0 || stop_atr>10.0 ||
      !MathIsValidNumber(reward_ratio) || reward_ratio<1.0 || reward_ratio>5.0 ||
      max_spread_points<1 || max_spread_points>100 ||
      deviation_points<0 || deviation_points>30 ||
      max_signal_age_seconds<1 || max_signal_age_seconds>60 || magic==0)
   {reason="INVALID_RISK_SETTINGS";return false;}
   risk.demo_execution=demo_execution;
   risk.risk_pct=risk_pct; risk.daily_loss_pct=daily_loss_pct;
   risk.max_lots=max_lots; risk.stop_atr=stop_atr; risk.reward_ratio=reward_ratio;
   risk.max_spread_points=max_spread_points; risk.deviation_points=deviation_points;
   risk.max_signal_age_seconds=max_signal_age_seconds; risk.magic=magic;
   return true;
}

bool MI_ExecutionAllowed(const bool enabled,const bool tester,const ENUM_ACCOUNT_TRADE_MODE mode)
{
   return enabled && (tester || mode==ACCOUNT_TRADE_MODE_DEMO);
}
#endif
