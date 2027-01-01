"""CPU-aware resident decode pool; idle workers are reused before spawning more."""
import atexit,json,queue,subprocess,threading,os
class Worker:
 def __init__(self,path):
  self.process=subprocess.Popen([str(path),'worker'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));self.lines=queue.Queue();self.lock=threading.Lock()
  self.close_lock=threading.Lock()
  self.readers=[threading.Thread(target=read,daemon=True) for read in (self.read,self.drain)]
  for reader in self.readers:reader.start()
  try:
   line=self.lines.get(timeout=10)
   protocol=json.loads(line).get('ready') if line else None
   operations={'kct-decode/1':(), 'kct-decode/2':('encode-ytd',),
    'kct-decode/3':('encode-ytd','texture-info'),'kct-decode/4':('encode-ytd','texture-info','encode-ydd'),
    'kct-decode/5':('encode-ytd','texture-info','encode-ydd'),
    'kct-decode/6':('encode-ytd','texture-info','encode-ydd','texture-swatch')}
   if protocol not in operations:raise RuntimeError('Native worker unavailable')
   self.operations=operations[protocol]
  except Exception:self.close();raise
 def read(self):
  for line in self.process.stdout:self.lines.put(line)
  self.lines.put(None)
 def drain(self):
  for line in self.process.stderr:pass
 def decode(self,source,output,preview=None,operation=None,original_model=None,texture_name=None):
  with self.lock:
   if self.process.poll()is not None:raise RuntimeError('Native worker stopped')
   request={'source':str(source),'output':str(output)}
   if preview is not None:request['preview']=preview
   if operation is not None:request['operation']=operation
   if original_model is not None:request['originalModel']=str(original_model)
   if texture_name is not None:request['textureName']=texture_name
   self.process.stdin.write(json.dumps(request)+'\n');self.process.stdin.flush()
   try:line=self.lines.get(timeout=120)
   except queue.Empty:self.close();raise RuntimeError('Native decode timed out')
   if not line:raise RuntimeError('Native worker closed')
   result=json.loads(line)
   if not result.get('ok'):raise ValueError(result.get('error','Native decoding failed'))
   if operation=='texture-swatch':return result.get('swatch')
   return (operation or 'Decoded')+' '+str(source)
 def close(self):
  with self.close_lock:
   try:self.process.stdin.close()
   except OSError:pass
   try:self.process.wait(timeout=1)
   except subprocess.TimeoutExpired:
    self.process.kill();self.process.wait()
   for reader in self.readers:reader.join()
   self.process.stdout.close()
   self.process.stderr.close()
MAX_WORKERS=max(1,min(6,((os.cpu_count()or 4)+2)//3))
_workers=[];_active=set();_guard=threading.Lock();_condition=threading.Condition(_guard);_unsupported=None

def decode(path,source,output,preview=None,*,operation=None,original_model=None,texture_name=None):
 global _unsupported
 stamp=(str(path),path.stat().st_mtime_ns)
 with _condition:
  while True:
   if _unsupported==stamp:return None
   worker=next((w for w in _workers if w not in _active),None)
   if worker is not None:break
   if len(_workers)<MAX_WORKERS:
    try:worker=Worker(path);_workers.append(worker);break
    except Exception:_unsupported=stamp;_condition.notify_all();return None
   _condition.wait()
  _active.add(worker)
 try:
  if operation is not None:
   return worker.decode(source,output,operation=operation,original_model=original_model,texture_name=texture_name) if operation in worker.operations else None
  return worker.decode(source,output) if preview is None else worker.decode(source,output,preview)
 except (OSError,RuntimeError):
  with _condition:
   if worker in _workers:_workers.remove(worker)
  worker.close();raise
 finally:
  with _condition:_active.discard(worker);_condition.notify_all()

def close():
 with _condition:workers=list(_workers);_workers.clear();_active.clear();_condition.notify_all()
 for worker in workers:worker.close()
atexit.register(close)
