import json,math,os,sys
GAP_MIN=0.35
MAG_GATE=0.06
SPIKE_DETECT=0.12
SPIKE_MAG=0.18
SPIKE_MAX_DUR=14.0
REC_TOL=0.20
def median(xs):
 s=sorted(xs);n=len(s)
 if n==0:return 0.0
 return s[n//2] if n%2 else 0.5*(s[n//2-1]+s[n//2])
def split_runs(labels,gap,n_low,n_high):
 n=len(labels)
 hard,level=set(),set()
 runs=[]
 i=0
 while i<n:
  if labels[i]!='L':
   i+=1;continue
  j=i
  while j<n and labels[j]=='L':
   j+=1
  runs.append((i,j,j-i,(i==0) or (j==n)))
  i=j
 if not runs:
  return hard,level
 if all(length<=4 for (_,_,length,_) in runs):
  for (a,b,_,_) in runs:
   level.update(range(a,b))
  return hard,level
 if n_low>=n_high:
  return hard,level
 for (a,b,length,edge) in runs:
  if edge:
   if length>=3 and gap>=1.0:
    hard.update(range(a,b))
   elif length<=4:
    level.update(range(a,b))
  else:
   if length>=5:
    hard.update(range(a,b))
   else:
    level.update(range(a,b))
 return hard,level
def gap_split(y,idxs,depth=0):
 hard,levelex=set(),set()
 if depth>=3 or len(idxs)<8:return hard,levelex
 vals=sorted((y[i],i) for i in idxs)
 best_gap,best_pos=0.0,None
 for k in range(len(vals)-1):
  g=vals[k+1][0]-vals[k][0]
  if g>best_gap:best_gap,best_pos=g,k
 if best_gap<GAP_MIN or best_pos is None:return hard,levelex
 low_set=set(i for _,i in vals[:best_pos+1])
 labels=['L' if i in low_set else 'H' for i in idxs]
 h_pos,l_pos=split_runs(labels,best_gap,len(low_set),len(idxs)-len(low_set))
 hard|={idxs[p] for p in h_pos}
 levelex|={idxs[p] for p in l_pos}
 high_idxs=[i for i in idxs if i not in low_set]
 low_idxs=[i for i in idxs if i in low_set]
 h2,l2=gap_split(y,high_idxs,depth+1);hard|=h2;levelex|=l2
 if not h_pos and not l_pos:
  h3,l3=gap_split(y,low_idxs,depth+1);hard|=h3;levelex|=l3
 return hard,levelex
def valley_lows(y,idxs,thresh=0.30):
 lows=set()
 m=len(idxs)
 vals=[y[i] for i in idxs]
 for j in range(m):
  refs=[]
  if j>=2:refs.append(max(vals[max(0,j-5):j]))
  if m-j-1>=2:refs.append(max(vals[j+1:min(m,j+6)]))
  if refs and vals[j]<min(refs)-thresh:
   lows.add(idxs[j])
 return lows
def glitch_clean_level(lt,ly):
 keep=list(range(len(lt)))
 for _ in range(2):
  bad=set()
  m=len(keep)
  for j,idx in enumerate(keep):
   neigh=sorted(ly[keep[k]] for k in range(max(0,j-3),min(m,j+4)) if k!=j)
   if len(neigh)>=3 and abs(ly[idx]-neigh[len(neigh)//2])>0.6:
    bad.add(idx)
  if not bad:break
  keep=[i for i in keep if i not in bad]
 return keep
class PS:
 def __init__(self,t,y):
  n=len(t);self.n=n
  self.S1=[0.0]*(n+1);self.St=[0.0]*(n+1);self.Stt=[0.0]*(n+1)
  self.Sttt=[0.0]*(n+1);self.Stttt=[0.0]*(n+1)
  self.Sy=[0.0]*(n+1);self.Sty=[0.0]*(n+1);self.Stty=[0.0]*(n+1);self.Syy=[0.0]*(n+1)
  for i in range(n):
   ti=t[i];yi=y[i]
   self.S1[i+1]=self.S1[i]+1;self.St[i+1]=self.St[i]+ti;self.Stt[i+1]=self.Stt[i]+ti*ti
   self.Sttt[i+1]=self.Sttt[i]+ti*ti*ti;self.Stttt[i+1]=self.Stttt[i]+ti*ti*ti*ti
   self.Sy[i+1]=self.Sy[i]+yi;self.Sty[i+1]=self.Sty[i]+ti*yi;self.Stty[i+1]=self.Stty[i]+ti*ti*yi;self.Syy[i+1]=self.Syy[i]+yi*yi
 def const_sse(self,a,b):
  n=self.S1[b]-self.S1[a]
  if n<=0:return 0.0
  sy=self.Sy[b]-self.Sy[a];syy=self.Syy[b]-self.Syy[a]
  return max(0.0,syy-sy*sy/n)
 def hockey_sse(self,a,b,k,tk):
  n1=self.S1[k]-self.S1[a];n2=self.S1[b]-self.S1[k]
  if n1<=0 or n2<2:return (float('inf'),0.0,0.0)
  st2=self.St[b]-self.St[k];stt2=self.Stt[b]-self.Stt[k]
  sy1=self.Sy[k]-self.Sy[a];sy2=self.Sy[b]-self.Sy[k]
  sty2=self.Sty[b]-self.Sty[k];syy2=self.Syy[b]-self.Syy[k]
  su=st2-n2*tk;suu=stt2-2*tk*st2+n2*tk*tk;suy=sty2-tk*sy2
  N=n1+n2;Sy=sy1+sy2;det=N*suu-su*su
  if abs(det)<1e-12:return (float('inf'),0.0,0.0)
  a0=(Sy*suu-su*suy)/det;s=(N*suy-su*Sy)/det
  syy1=self.Syy[k]-self.Syy[a];syy=syy1+syy2
  sse=syy-2*a0*Sy-2*s*suy+a0*a0*N+2*a0*s*su+s*s*suu
  return (max(0.0,sse),a0,s)
 def quad_sse(self,a,b,k,tk):
  n1=self.S1[k]-self.S1[a];n2=self.S1[b]-self.S1[k]
  if n1<=0 or n2<3:return (float('inf'),0.0,0.0)
  st2=self.St[b]-self.St[k];stt2=self.Stt[b]-self.Stt[k]
  sttt2=self.Sttt[b]-self.Sttt[k];stttt2=self.Stttt[b]-self.Stttt[k]
  sy1=self.Sy[k]-self.Sy[a];sy2=self.Sy[b]-self.Sy[k]
  sty2=self.Sty[b]-self.Sty[k];stty2=self.Stty[b]-self.Stty[k]
  syy=self.Syy[b]-self.Syy[a]
  N=n1+n2;Sy=sy1+sy2
  su2=stt2-2*tk*st2+n2*tk*tk
  su4=stttt2-4*tk*sttt2+6*tk*tk*stt2-4*tk*tk*tk*st2+n2*tk*tk*tk*tk
  su2y=stty2-2*tk*sty2+tk*tk*sy2
  det=N*su4-su2*su2
  if abs(det)<1e-12:return (float('inf'),0.0,0.0)
  a0=(Sy*su4-su2*su2y)/det;c=(N*su2y-su2*Sy)/det
  if c<=0:return (float('inf'),0.0,0.0)
  sse=syy-2*a0*Sy-2*c*su2y+a0*a0*N+2*a0*c*su2+c*c*su4
  return (max(0.0,sse),a0,c)
def bic(sse,n,p):
 if sse<=0:sse=1e-12
 return n*math.log(sse/n)+p*math.log(n)
def scan_best(m,sse_fn,min_k=3,max_k=None):
 if max_k is None:max_k=m-2
 if max_k<=min_k:return (float('inf'),None)
 if m<=2000:
  best=(float('inf'),None)
  for k in range(min_k,max_k):
   s=sse_fn(k)
   if s<best[0]:best=(s,k)
  return best
 step=max(1,(max_k-min_k)//1500)
 best=(float('inf'),None)
 for k in range(min_k,max_k,step):
  s=sse_fn(k)
  if s<best[0]:best=(s,k)
 lo=max(min_k,best[1]-step);hi=min(max_k,best[1]+step)
 for k in range(lo,hi):
  s=sse_fn(k)
  if s<best[0]:best=(s,k)
 return best
def smooth(ly,w=2):
 m=len(ly);out=[]
 for i in range(m):
  win=sorted(ly[max(0,i-w):min(m,i+w+1)])
  out.append(win[len(win)//2])
 return out
def rise_onset_e2(lt,ly):
 m=len(lt)
 base=median(ly[:min(15,m)])
 sm=smooth(ly)
 thr=base+math.log10(1.3)
 stay=base+math.log10(1.15)
 for i in range(m):
  if sm[i]>=thr:
   nxt=sm[i+1:i+6]
   if len(nxt)==0 or sum(1 for s in nxt if s>=stay)>=min(4,len(nxt)):
    return lt[i],base
 return None,base
def spike_shape(lt,ly):
 m=len(lt)
 if m<10:return None
 B=median(ly[:max(5,m//5)])
 sm=smooth(ly,w=1)
 thr=B+SPIKE_DETECT
 above=[i for i in range(m) if sm[i]>thr]
 if not above:return None
 runs=[]
 start=prev=above[0]
 for i in above[1:]:
  if i-prev<=3:
   prev=i
  else:
   runs.append((start,prev));start=prev=i
 runs.append((start,prev))
 best=None
 for (r0,r1) in runs:
  k1,k2=r0,r1+1
  if k2-k1<3:continue
  if k2>=m:continue
  if m-k2<3:continue
  espan=lt[k2-1]-lt[k1]
  if espan<2.0 or espan>SPIKE_MAX_DUR:continue
  base=median(ly[:k1]) if k1>=3 else B
  peak=median(ly[k1:k2])
  rec=median(ly[k2:])
  if peak-base<SPIKE_MAG:continue
  if abs(rec-base)>REC_TOL:continue
  sse=0.0
  for (a,b) in ((0,k1),(k1,k2),(k2,m)):
   if b>a:
    mu=median(ly[a:b])
    sse+=sum((v-mu)**2 for v in ly[a:b])
  if best is None or (peak-base)>best[3]['peak']-best[3]['base']:
   best=(k1,k2,sse,{'base':base,'peak':peak,'rec':rec,'espan':espan})
 return best
def plateau_detected(lt,ly,e2,base,rise_slope):
 m=len(lt)
 idx=[i for i in range(m) if e2-12<=lt[i]<=e2-1]
 if len(idx)<5:return False
 win=[ly[i] for i in idx];tw=[lt[i] for i in idx]
 lpre=median(win)
 if lpre<base+math.log10(1.15):return False
 if tw[-1]<=tw[0]:return False
 mt=sum(tw)/len(tw);my=sum(win)/len(win)
 den=sum((x-mt)**2 for x in tw)
 slope=sum((x-mt)*(yy-my) for x,yy in zip(tw,win))/den if den>0 else 0.0
 return abs(slope)<0.4*max(rise_slope,1e-6)
def plateau_step_detected(lt,ly,e2):
 idx=[i for i in range(len(lt)) if lt[i]<=e2]
 if len(idx)<10:return False
 seg_t=[lt[i] for i in idx];seg_y=[ly[i] for i in idx]
 P=PS(seg_t,seg_y)
 m=len(seg_t)
 best=scan_best(m,lambda k:P.const_sse(0,k)+P.const_sse(k,m))
 if best[1] is None:return False
 k=best[1]
 mag=median(seg_y[k:])-median(seg_y[:k])
 if mag<0.08:return False
 if seg_t[k]>e2-3:return False
 pre=median(seg_y[max(0,k-3):k])
 post=median(seg_y[k:min(m,k+3)])
 return (post-pre)>=0.6*mag
def rise_slope_after(lt,ly,e2,hockey_slope):
 m=len(lt)
 idx=[i for i in range(m) if e2<=lt[i]<=e2+15]
 if len(idx)<3:return hockey_slope
 xs=[lt[i] for i in idx];ys=[ly[i] for i in idx]
 mx=sum(xs)/len(xs);my=sum(ys)/len(ys)
 den=sum((x-mx)**2 for x in xs)
 s=sum((x-mx)*(yy-my) for x,yy in zip(xs,ys))/den if den>0 else 0.0
 return s if s>0 else hockey_slope
def post_slopes(lt,ly,k):
 m=len(lt)
 if m-k<6:return 0.0,0.0
 mid=k+(m-k)//2
 def slope(a,b):
  if b-a<2:return 0.0
  xs=lt[a:b];ys=ly[a:b]
  mx=sum(xs)/len(xs);my=sum(ys)/len(ys)
  den=sum((x-mx)**2 for x in xs)
  return sum((x-mx)*(yy-my) for x,yy in zip(xs,ys))/den if den>0 else 0.0
 return slope(k,mid),slope(mid,m)
def rise_onset(lt,ly,k_hockey,hockey_slope=0.0):
 hk=lt[k_hockey]
 e2,base=rise_onset_e2(lt,ly)
 if e2 is not None and e2>hk and (e2-hk)<=20.0:
  rs=rise_slope_after(lt,ly,e2,hockey_slope)
  if plateau_detected(lt,ly,e2,base,rs) or plateau_step_detected(lt,ly,e2):
   return e2
 if e2 is None or e2<=hk:
  return hk
 s1,s2=post_slopes(lt,ly,k_hockey)
 if s1>0:
  ratio=s2/s1
  if ratio>1.3:
   return hk
  if ratio<0.85:
   w=0.55-0.2*ratio
   return hk+w*(e2-hk)
 return hk
def normalized_active(t,y,hard,levelex):
 act=[j for j in range(len(t)) if j not in hard]
 if not act:
  return [],[],[]
 low=[j for j in act if j in levelex]
 high=[j for j in act if j not in levelex]
 off=0.0
 if low and high:
  off=median([y[j] for j in high])-median([y[j] for j in low])
 nt=[t[j] for j in act]
 ny=[y[j]+(off if j in levelex else 0.0) for j in act]
 return nt,ny,act
def _clean_series(ts_list,ys_list,orig):
 keep=glitch_clean_level(ts_list,ys_list)
 keep_set=set(keep)
 glitches={orig[j] for j in range(len(orig)) if j not in keep_set}
 return [ts_list[j] for j in keep],[ys_list[j] for j in keep],glitches
def rule_c_applies(nt,ny,active,glitches,baseline,fit_mag,onset):
 elev=baseline+max(0.06,0.5*fit_mag)
 tail=[k for k in range(len(nt)) if nt[k]>=onset and ny[k]>=elev and active[k] not in glitches]
 if not tail:
  return False,None
 first_e=tail[0]
 if len(tail)<2:
  return False,nt[first_e]
 pre=[k for k in range(len(nt)) if nt[k]<nt[first_e]]
 if not pre:
  return False,nt[first_e]
 mid=0.5*(nt[pre[-1]]+nt[first_e])
 gap=nt[-1]-mid
 if gap>=7.0:
  return False,nt[first_e]
 after=[k for k in range(len(nt)) if nt[k]>nt[tail[-1]]]
 if len(after)>=2 and median([ny[k] for k in after])<baseline+0.10:
  return False,nt[first_e]
 if len(after)==1 and ny[after[0]]<baseline+0.05:
  return False,nt[first_e]
 tail_level=median([ny[k] for k in tail])
 earlier=[ny[k] for k in range(len(nt)) if nt[k]<nt[first_e] and active[k] not in glitches and ny[k]>=baseline+0.15]
 if len(earlier)>=3 and abs(median(earlier)-tail_level)<=0.10:
  return False,nt[first_e]
 return True,nt[first_e]
def _earlier_confirmed_change(lt,ly,active,t,cutoff):
 idx=[i for i in range(len(lt)) if lt[i]<cutoff]
 if len(idx)<13:
  return None
 st=[lt[i] for i in idx];sy=[ly[i] for i in idx]
 m=len(st)
 P=PS(st,sy)
 bs=scan_best(m,lambda k:P.const_sse(0,k)+P.const_sse(k,m))
 if bs[1] is None:
  return None
 k=bs[1]
 if k<3 or m-k<3:
  return None
 mag=median(sy[k:])-median(sy[:k])
 if mag<0.20:
  return None
 if bic(bs[0],m,3)>=bic(P.const_sse(0,m),m,1):
  return None
 post=sy[k:]
 h=len(post)
 early=median(post[:max(2,h//5)])
 late=median(post[-max(2,h//5):])
 if late-early>0.15:
  return None
 onset=st[k]
 pre=[j for j in active if t[j]<onset]
 pst=[j for j in active if onset<=t[j]<cutoff]
 if len(pre)<6 or (len(pre)>1 and (t[pre[-1]]-t[pre[0]])<10):
  return None
 if len(pst)<7 or (len(pst)>1 and (t[pst[-1]]-t[pst[0]])<14):
  return None
 return 'step_stable',onset
def _unconfirmed(t,active,glitches,nt,ny,lt,ly,baseline,fit_mag,onset):
 if fit_mag<0.20:
  return 'no_change',None
 ok,first_e=rule_c_applies(nt,ny,active,glitches,baseline,fit_mag,onset)
 cutoff=first_e if first_e is not None else onset
 earlier=_earlier_confirmed_change(lt,ly,active,t,cutoff)
 if earlier is not None:
  label,eonset=earlier
  return label,eonset
 if ok:
  return 'insufficient_data',None
 return 'no_change',None
def classify(t,v):
 y=[math.log10(x) for x in v]
 n=len(t)
 hard,levelex=gap_split(y,list(range(n)))
 rest=[j for j in range(n) if j not in hard]
 vlows=valley_lows(y,rest)
 levelex|=vlows
 active=[j for j in range(n) if j not in hard]
 nt,ny,nidx=normalized_active(t,y,hard,levelex)
 lidx=[j for j in rest if j not in levelex]
 lt=[t[j] for j in lidx];ly=[y[j] for j in lidx]
 lt,ly,glitches=_clean_series(lt,ly,lidx)
 m=len(lt)
 if len(active)<15:return 'insufficient_data',None
 if active and (t[active[-1]]-t[active[0]])<14:return 'insufficient_data',None
 if m<8:
  ct,cy,gl2=_clean_series(nt,ny,nidx)
  if len(ct)<8:
   return 'insufficient_data',None
  lt,ly=ct,cy
  glitches|=gl2
  m=len(lt)
 P=PS(lt,ly)
 sp=spike_shape(nt,ny) if len(nt)>=10 else None
 if sp is not None:
  k1,k2,sse,sinfo=sp
  onset=nt[k1]
  pre=[j for j in active if t[j]<onset]
  post=[j for j in active if t[j]>=onset]
  spike_mag=sinfo['peak']-sinfo['base']
  if len(pre)<6 or (len(pre)>1 and (t[pre[-1]]-t[pre[0]])<10):
   return _unconfirmed(t,active,glitches,nt,ny,lt,ly,sinfo['base'],spike_mag,onset)
  if len(post)<7 or (len(post)>1 and (t[post[-1]]-t[post[0]])<14):
   return _unconfirmed(t,active,glitches,nt,ny,lt,ly,sinfo['base'],spike_mag,onset)
  return 'spike_recovery',onset
 bs=scan_best(m,lambda k:P.const_sse(0,k)+P.const_sse(k,m))
 best_step=(bs[0],bs[1])
 br=scan_best(m,lambda k:P.hockey_sse(0,m,k,lt[k])[0])
 best_rise=(br[0],br[1],0.0,0.0)
 if br[1] is not None:
  best_rise=(br[0],br[1],P.hockey_sse(0,m,br[1],lt[br[1]])[1],P.hockey_sse(0,m,br[1],lt[br[1]])[2])
 bq=scan_best(m,lambda k:P.quad_sse(0,m,k,lt[k])[0])
 best_quad=(bq[0],bq[1],0.0,0.0)
 if bq[1] is not None:
  best_quad=(bq[0],bq[1],P.quad_sse(0,m,bq[1],lt[bq[1]])[1],P.quad_sse(0,m,bq[1],lt[bq[1]])[2])
 def med(a,b):return median(ly[a:b]) if b>a else 0.0
 cands=[]
 step_bic=rise_bic=float('inf')
 if best_step[1] is not None:
  k=best_step[1];mag=med(k,m)-med(0,k)
  step_bic=bic(best_step[0],m,3)
  if mag>=MAG_GATE:cands.append(('step_stable',step_bic,k,mag,med(0,k)))
 if best_rise[1] is not None:
  k=best_rise[1]
  end_level=best_rise[2]+best_rise[3]*(lt[-1]-lt[k])
  mag=end_level-best_rise[2]
  rise_bic=bic(best_rise[0],m,3)
  if best_rise[3]>0 and mag>=MAG_GATE:cands.append(('sustained_rise',rise_bic,k,mag,best_rise[2]))
 quad_bic=float('inf')
 if best_quad[1] is not None:
  k=best_quad[1]
  end_level=best_quad[2]+best_quad[3]*(lt[-1]-lt[k])**2
  mag=end_level-best_quad[2]
  quad_bic=bic(best_quad[0],m,3)
  if mag>=MAG_GATE:cands.append(('sustained_rise',quad_bic,k,mag,best_quad[2]))
 if not cands:return 'no_change',None
 cands.sort(key=lambda c:c[1])
 label,_,k,fit_mag,baseline=cands[0]
 if label=='sustained_rise':
  onset=rise_onset(lt,ly,best_rise[1] if best_rise[1] is not None else k,best_rise[3])
 else:
  onset=lt[k]
 if label=='step_stable':
  post_ly=ly[k:];h=len(post_ly)
  if h>=6:
   e=median(post_ly[:max(2,h//5)]);l=median(post_ly[-max(2,h//5):])
   if l-e>0.20 and (rise_bic-step_bic)<15:
    label='sustained_rise'
    kr=best_rise[1]
    onset=rise_onset(lt,ly,kr if kr is not None else k,best_rise[3])
    if best_rise[1] is not None:
     fit_mag=(best_rise[2]+best_rise[3]*(lt[-1]-best_rise[1]))-best_rise[2]
     baseline=best_rise[2]
 pre=[j for j in active if t[j]<onset]
 post=[j for j in active if t[j]>=onset]
 if len(pre)<6 or (len(pre)>1 and (t[pre[-1]]-t[pre[0]])<10):
  return _unconfirmed(t,active,glitches,nt,ny,lt,ly,baseline,fit_mag,onset)
 if len(post)<7 or (len(post)>1 and (t[post[-1]]-t[post[0]])<14):
  return _unconfirmed(t,active,glitches,nt,ny,lt,ly,baseline,fit_mag,onset)
 return label,onset
def _load_case(path):
 with open(path,'r',encoding='utf-8') as fh:
  raw=fh.read().strip()
 if not raw:
  return None
 data=json.loads(raw)
 ts=data.get('timestamps')
 vs=data.get('values')
 if not isinstance(ts,list) or not isinstance(vs,list):
  return None
 if len(ts)!=len(vs) or len(ts)==0:
  return None
 pairs=[]
 for t,v in zip(ts,vs):
  try:
   tf=float(t)
   vf=float(v)
  except (TypeError,ValueError):
   return None
  if not (math.isfinite(tf) and math.isfinite(vf)):
   return None
  if vf<=0.0:
   return None
  pairs.append((tf,vf))
 if len(pairs)<4:
  return None
 pairs.sort(key=lambda p:p[0])
 return [p[0] for p in pairs],[p[1] for p in pairs]
def _classify_safe(ts,vs):
 try:
  label,onset=classify(ts,vs)
 except Exception:
  return 'insufficient_data',None
 if label not in ('sustained_rise','step_stable','spike_recovery','no_change','insufficient_data'):
  return 'insufficient_data',None
 if label in ('sustained_rise','step_stable','spike_recovery'):
  if onset is None or not math.isfinite(onset):
   return 'insufficient_data',None
  onset=min(max(onset,ts[0]),ts[-1])
 else:
  onset=None
 return label,onset
def main():
 in_dir=os.environ.get('MAKEFUN_INPUT_DIR','/input')
 out_dir=os.environ.get('MAKEFUN_OUTPUT_DIR','/output')
 try:
  names=sorted(os.listdir(in_dir))
 except OSError:
  return 0
 stems=[n[:-3] for n in names if n.endswith('.in')]
 if not stems:
  return 0
 try:
  os.makedirs(out_dir,exist_ok=True)
 except OSError:
  pass
 for stem in stems:
  in_path=os.path.join(in_dir,stem+'.in')
  out_path=os.path.join(out_dir,stem+'.out')
  label,onset='insufficient_data',None
  try:
   case=_load_case(in_path)
   if case is not None:
    label,onset=_classify_safe(case[0],case[1])
  except Exception:
   label,onset='insufficient_data',None
  payload=json.dumps({'label':label,'onset_time':onset},separators=(',',':'))+'\n'
  try:
   with open(out_path,'w',encoding='utf-8') as fh:
    fh.write(payload)
   try:
    os.chmod(out_path,0o644)
   except OSError:
    pass
  except OSError:
   pass
 return 0
if __name__=='__main__':
 sys.exit(main())
