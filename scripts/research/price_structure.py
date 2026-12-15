"""08A-02: reuse the frozen 08A archive checks and response screen, with causal swings."""
from collections import Counter


def signals(ts, ready, highs, lows):
    """Return None for unavailable, else (direction state, fresh signal)."""
    high, low = [], []
    prev = None
    run = 0
    result = []
    for i, t in enumerate(ts):
        if not ready[i] or (i and t-ts[i-1] != 900):
            high, low, prev, run = [], [], None, 0
        if not ready[i]:
            result.append(None)
            continue
        run += 1
        if run >= 5:
            j = i-2
            neighbors = (j-2,j-1,j+1,j+2)
            h = all(highs[j] > highs[k] for k in neighbors)
            l = all(lows[j] < lows[k] for k in neighbors)
            if h and not l:
                high = (high+[highs[j]])[-2:]
            if l and not h:
                low = (low+[lows[j]])[-2:]
        state = None
        if len(high) == len(low) == 2:
            state = (1 if high[1]>high[0] and low[1]>low[0] else
                     -1 if high[1]<high[0] and low[1]<low[0] else 0)
        result.append((state, state if state and prev != state else 0)
                      if state is not None and prev is not None else None)
        prev = state
    return result


import argparse, csv, hashlib, json, zipfile
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
import numpy as np

MANIFEST={16757373093:('e0fbc28dbdaf753c1815aed8ef7473cfbe43ee3b6e0fa1198470f39f57346985',['wf-forward-01','wf-forward-02','wf-final']),16757397845:('86726003c9becb3570bfccc872754b14f30ca414b50a0fb69f4489ded464c00e',[f'adx-eval-{i:02}' for i in range(1,4)]),16757247967:('5717d710a47df6de18065e6a5293e537d39fd596e46d5a1b6a3b8cc0dede8061',[f'regime-eval-{i:02}' for i in range(1,4)]),16766022349:('b004cd91129894949cb1cdda87d297e02965dc8f8afa6b3ff05617a0fbcbdf37',[f'breakout-eval-{i:02}' for i in range(1,4)]),16768413631:('f6f296cba704954394f0387d674c6e712c96ec7c6e4fbe19c69296d03139f9d9',[f'pullback-eval-{i:02}' for i in range(1,9)])}

def rows(z,path):return list(csv.DictReader(z.read(path).decode('utf-8-sig').splitlines(),delimiter=';'))
def obj(z,path):return json.loads(z.read(path).decode('utf-8-sig'))

def read(z,window,model,case,seen):
 p=f'runs/XAUUSD/{model}/{window}'
 a=rows(z,p+'/'+case+'/signal-context.csv'); counts=rows(z,p+'/'+case+'/signal-context-counts.csv'); summary=next(x for x in obj(z,p+'/summary.json') if x['scenario']==case)
 assert len(counts)==1 and len(a)==int(counts[0]['rows']) and {r['run_id'] for r in a}=={summary['run_id']}=={counts[0]['run_id']}
 assert summary['run_id'] not in seen;seen.add(summary['run_id']); assert summary['symbol']=='XAUUSD_o' and summary['timeframe']=='PERIOD_M15' and summary['fast_ema']==9 and summary['slow_ema']==21
 cnt=Counter(r['action'] for r in a);assert set(cnt)<= {'BUY','SELL','NONE'} and all(cnt[k]==int(counts[0][k.lower()]) for k in ('BUY','SELL','NONE'))
 ts=[int(r['bar_time']) for r in a];assert all(x<y and (y-x)%900==0 for x,y in zip(ts,ts[1:]));assert all(t%900==0 for t in ts)
 start,end=[int(datetime.strptime(summary[k],'%Y.%m.%d').replace(tzinfo=timezone.utc).timestamp()) for k in ('from_requested','to_requested_exclusive')];assert all(start<=t<end for t in ts)
 return a,summary,ts,start,end

def study(z,name,model,case,seen,parity=False):
 a,s,ts,start,end=read(z,name,model,case,seen)
 if parity:
  b,_,bt,_,_=read(z,name,model,'signal-only',seen);assert ts==bt
  fields=['bar_time','decision_time','action','signal_reason','quote_status','bid','ask','fast_ema','slow_ema','signal_atr']+[k for k in a[0] if k.startswith('m15_')]
  assert all(all(x[k]==y[k] for k in fields) for x,y in zip(a,b)),name
 n=len(a); ready=[]; highs=[]; lows=[]; quote=[]; atr=[]
 for r,t in zip(a,ts):
  ok=r['m15_status']=='READY' and int(r['m15_bar'])==t
  if ok:
   o,h,l,c=[D(r['m15_'+k]) for k in ('open','high','low','close')];ok=all(v.is_finite() for v in (o,h,l,c)) and 0<l<=o<=h and l<=c<=h
  else:o=h=l=c=None
  ready.append(ok);highs.append(h);lows.append(l)
  q=None
  if r['quote_status']=='READY' and int(r['decision_time'])==t+900:
   x,y=D(r['bid']),D(r['ask']);q=(x,y) if x.is_finite() and y.is_finite() and 0<x<=y else None
  quote.append(q);atr.append(D(r['m15_atr14']) if ok else None)
 reconstructed=[False]*n
 for i in range(20,n):
  if ready[i] and all(ready[i-20:i]):
   assert abs(max(highs[i-20:i])-D(a[i]['m15_prior_high20']))<=D('1e-8') and abs(min(lows[i-20:i])-D(a[i]['m15_prior_low20']))<=D('1e-8'),(name,i)
   reconstructed[i]=True
 basevalid=[i>=20 and reconstructed[i] and quote[i] is not None and atr[i]>0 for i in range(n)]
 det={'trend':0,'ema':0}; elig={'trend':[],'ema':[]}; retained={'trend':[],'ema':[]}; occupancy=Counter()
 for i,item in enumerate(signals(ts,ready,highs,lows)):
  if item is None:continue
  state,side=item;occupancy[str(state)]+=1
  for k,side in {'trend':side,'ema':{'BUY':1,'SELL':-1,'NONE':0}[a[i]['action']]}.items():
   if not side:continue
   det[k]+=1;j=i+8
   if not basevalid[i] or j>=n or ts[j]-ts[i]!=8*900 or quote[j] is None:continue
   x,y=quote[i];u,v=quote[j];A=atr[i];net=(u-y if side==1 else x-v)/A;raw=side*(u-x)/A
   event={'t':ts[i],'entry':ts[i]+900,'end':ts[j]+900,'side':side,'net':float(net),'stress':float(2*net-raw),'raw':float(raw)};elig[k].append(event)
   if not retained[k] or event['entry']>=retained[k][-1]['end']:retained[k].append(event)
 return dict(name=name,model=model,start=start,end=end,first=ts[0],last=ts[-1],bars=n,basevalid=sum(basevalid),base_denominator=n-20,feature=sum(occupancy.values()),occupancy=dict(occupancy),detected=det,eligible={k:len(v) for k,v in elig.items()},retained=retained,run_id=s['run_id'])

def stats(events):
 x=np.array([r['net'] for r in events]);return dict(n=len(x),mean=float(x.mean()),median=float(np.median(x)),positive=float((x>0).mean()),stress=float(np.mean([r['stress'] for r in events])),raw=float(np.mean([r['raw'] for r in events]))) if len(x) else dict(n=0,mean=None,median=None,positive=None,stress=None,raw=None)
def aggregate(w):return {k:stats([r for s in w for r in s['retained'][k]]) for k in ['trend','ema']}
def week(t):return (t//86400+3)//7

def bootstrap(w):
 rng=np.random.default_rng(20261215);tot=np.zeros((10000,4))
 for s in w:
  lo,hi=week(s['first']),week(s['last']);a=np.zeros((hi-lo+1,4))
  for k,off in [('trend',0),('ema',2)]:
   for e in s['retained'][k]:a[week(e['t'])-lo,off:off+2]+=[e['net'],1]
  tot+=a[rng.integers(0,len(a),size=(10000,len(a)))].sum(axis=1)
 good=tot[:,1]>0;both=good&(tot[:,3]>0);mean=tot[good,0]/tot[good,1];diff=tot[both,0]/tot[both,1]-tot[both,2]/tot[both,3]
 return {k:dict(undefined=10000-len(x),ci=np.quantile(x,[.025,.975]).tolist(),lower=float(np.quantile(x,.05))) for k,x in [('mean',mean),('difference',diff)]}

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('artifacts',type=Path);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
 w=[];diag=[];seen=set()
 for artifact,(expected,names) in MANIFEST.items():
  p=args.artifacts/f'github-actions-artifact-{artifact}.zip';assert hashlib.sha256(p.read_bytes()).hexdigest()==expected,(artifact,'sha')
  with zipfile.ZipFile(p) as z:
   for name in names:w.append(study(z,name,'generated','signal-only' if artifact==16768413631 else 'baseline',seen,artifact!=16768413631))
   if artifact==16768413631:
    assert obj(z,'pullback-research.json')['verified_real_diagnostic'] is True
    diag=[study(z,'pullback-coverage',model,'signal-only',seen) for model in ['generated','real']]
 w.sort(key=lambda s:s['start']);assert len(w)==20 and all(a['end']<=b['start'] for a,b in zip(w,w[1:]));assert sum(s['bars'] for s in w)==90873
 cohorts=[w[:8],w[8:]];cs=[aggregate(x) for x in cohorts];pooled=aggregate(w);boot=bootstrap(w)
 checks=dict(bars=all(s['basevalid']/s['base_denominator']>=.95 for s in w),eligibility=all(s['detected']['trend'] and s['eligible']['trend']/s['detected']['trend']>=.85 for s in w),sample=pooled['trend']['n']>=200 and all(x['trend']['n']>=100 for x in cs) and all(len(s['retained']['trend'])>=8 for s in w),ema=all(bool(s['retained']['ema']) for s in w),bootstrap=all(x['undefined']<=500 for x in boot.values()),positive=all(x['trend']['mean']>0 for x in cs),improved=all(x['trend']['mean']>x['ema']['mean'] for x in cs),stress=all(x['trend']['stress']>0 for x in cs),stable=all(sum(stats(s['retained']['trend'])['mean']>0 for s in ss)>=m for ss,m in zip(cohorts,[6,9])),lower=all(x['lower']>0 for x in boot.values()))
 result=dict(windows=w,diagnostics=diag,pooled=pooled,cohorts=cs,bootstrap=boot,checks=checks,verdict='INCONCLUSIVE' if not all(checks[k] for k in ['bars','eligibility','sample','ema','bootstrap']) else 'ADVANCE_TO_FURTHER_RESEARCH' if all(checks.values()) else 'DO_NOT_ADVANCE')
 args.output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
 print(json.dumps({k:v for k,v in result.items() if k not in ('windows','diagnostics')},indent=2))

if __name__=='__main__':main()
