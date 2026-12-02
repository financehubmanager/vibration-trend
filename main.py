# Vibration v3: golfed median/bin/threshold classifier (BIC replaced).
import json
from math import*
from statistics import median as m
from os import environ,listdir,makedirs
I=environ.get('MAKEFUN_INPUT_DIR','/input');O=environ.get('MAKEFUN_OUTPUT_DIR','/output')
makedirs(O,exist_ok=1)
def c(t,v):
 y=[log10(x)for x in v];s=sorted(y);h=-1
 for k in range(len(y)-1):
  if s[k+1]-s[k]>.25 and s[k]<-.8:h=max(-1,(s[k]+s[k+1])/2);break
 T,Y=zip(*[(t[i],y[i])for i in range(len(t))if y[i]>h]);n=len(T)
 if n<15 or T[-1]-T[0]<14:return'insufficient_data',None
 b=[m(Y[j*n//8:(j+1)*n//8])for j in range(8)];a=m(Y[:15]);e=m(b[-3:]);g=e-a
 S=[m(Y[max(0,i-2):i+3])for i in range(n)]
 def e2():
  for i in range(n):
   if S[i]>=a+.114 and i+10<n and S[i+10]>=a+.114 and sum(q>=a+.061 for q in S[i+1:i+6])>=4:return T[i]
 J=[b[j+1]-b[j]for j in range(7)];j=J.index(max(J))
 def jo():
  L=a+.75*(b[j+1]-a);k=j*n//8
  for i in range(k,n):
   if Y[i]>=L:return T[i]
  return T[k]
 i=0
 while i<n:
  if S[i]>=a+.12:
   q=i
   while q+1<n and S[q+1]>=a+.12:q+=1
   if q-i+1>=3 and T[q]-T[i]>=2 and n-1-q>=3 and m(Y[q+1:])<=m(S[i:q+1])-.12:return'spike_recovery',T[i]
   i=q+1
  else:i+=1
 if g>=.06:
  o=e2()
  if o is None:o=jo()
  M=[Y[i]for i in range(n)if o<=T[i]<=o+30];W=Y[int(.8*n):]
  return('sustained_rise'if m(W)-m(M)>.05 else'step_stable'),o
 return'no_change',None
# Each .in case -> one .out JSON line {label, onset_time}; onset clamped to [t0, tN].
for f in listdir(I):
 if f.endswith('.in'):
  d=eval(open(I+'/'+f).read());t,v=d['timestamps'],d['values']
  try:L,o=c(t,v)
  except:L,o='insufficient_data',None
  if L not in('sustained_rise','step_stable','spike_recovery'):o=None
  elif o is not None:o=min(max(o,t[0]),t[-1])
  open(O+'/'+f[:-3]+'.out','w').write(json.dumps({'label':L,'onset_time':o})+'\n')
