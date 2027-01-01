"""Bounded, request-scoped counts of completed work, available to local UI polling."""
import threading,time
from contextlib import contextmanager
_local=threading.local();_lock=threading.Lock();_jobs={}
def begin(identity):
 _local.range=None
 _local.identity=identity if isinstance(identity,str) and len(identity)==36 else None
 update('Preparing request',0,1)
def update(label,done,total,*,indeterminate=False):
 identity=getattr(_local,'identity',None)
 if not identity:return
 bounds=getattr(_local,'range',None)
 if bounds:
  label=str(label)+' ('+str(done)+' / '+str(total)+')'
  done=round((bounds[0]+(bounds[1]-bounds[0])*min(1,max(0,done/max(1,total))))*100);total=10000
 with _lock:
  _jobs[identity]={'label':str(label),'done':int(done),'total':max(1,int(total)),'updated':time.monotonic()}
  if indeterminate:_jobs[identity]['indeterminate']=True
  if len(_jobs)>256:
   for key in sorted(_jobs,key=lambda k:_jobs[k]['updated'])[:len(_jobs)-192]:_jobs.pop(key,None)
def finish():
 identity=getattr(_local,'identity',None)
 if identity:
  with _lock:
   if identity in _jobs:_jobs[identity]['done']=_jobs[identity]['total']
def get(identity):
 with _lock:return dict(_jobs.get(identity,{'label':'Preparing request','done':0,'total':1}))


@contextmanager
def phase(start,end):
 previous=getattr(_local,'range',None)
 if previous:
  low,high=previous;span=high-low
  _local.range=(low+span*start/100,low+span*end/100)
 else:_local.range=(start,end)
 try:yield
 finally:_local.range=previous
