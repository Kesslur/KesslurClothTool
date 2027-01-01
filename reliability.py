"""Workspace health, confirmed import choices and bounded rebuildable caches."""
from pathlib import Path
import json,os,re,shutil,stat,time

CACHES=('native-cache','cloth-cache','stock-preview-packets','preview-images-v1',
        'native-tools','preview-packets','expression-cache')
NATIVE_CACHE_BUCKETS={'decoded-textures-v1','decoded-models-v1','direct-model-v1','texture-repairs-v2','geometry-repairs-v1'}
COMPONENTS={'head','berd','hair','uppr','lowr','hand','feet','teef','accs','task','decl','jbib','p_head','p_eyes','p_ears','p_lwrist','p_rwrist'}

def read(path,default=None):
 try:
  value=json.loads(Path(path).read_text('utf-8'))
  return value if isinstance(value,dict) else ({} if default is None else default)
 except (OSError,ValueError):return {} if default is None else default

def settings(data):
 return {'cacheLimitMB':2048,'automaticCacheCleanup':True,**read(Path(data)/'efficiency-settings.json')}

def update_settings(data,body):
 if not isinstance(body,dict):raise ValueError('Invalid app settings')
 value=settings(data)
 if 'exportProfile' in body:
  import export_profiles
  if body['exportProfile'] not in {p['id'] for p in export_profiles.catalog()}:raise ValueError('Unknown FiveM game version')
  value['exportProfile']=body['exportProfile']
 if 'automaticCacheCleanup' in body:
  if not isinstance(body['automaticCacheCleanup'],bool):raise ValueError('Invalid cleanup setting')
  value['automaticCacheCleanup']=body['automaticCacheCleanup']
 if 'cacheLimitMB' in body:
  if body['cacheLimitMB'] not in (512,1024,2048,4096,8192):raise ValueError('Choose a supported cache size')
  value['cacheLimitMB']=body['cacheLimitMB']
 return value

def decision(data,body):
 identity=body.get('id','')
 if not re.fullmatch('[a-f0-9]{64}',identity):raise ValueError('Invalid model identity')
 gender=body.get('gender');component=body.get('component')
 if gender not in ('male','female','both',None) or component not in COMPONENTS|{None}:raise ValueError('Invalid clothing assignment')
 entries=read(Path(data)/'import-decisions.json')
 entries.pop(identity,None);entries[identity]={'gender':gender,'component':component}
 return dict(list(entries.items())[-5000:])

def cache_files(data):
 root=Path(data).resolve()
 for name in CACHES:
  folder=root/name
  if folder.is_symlink() or folder.is_junction() or not folder.resolve().is_relative_to(root):continue
  pending=[folder]
  while pending:
   try:
    with os.scandir(pending.pop())as entries:
     for entry in entries:
      try:info=entry.stat(follow_symlinks=False)
      except OSError:continue
      if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:continue
      if stat.S_ISDIR(info.st_mode):pending.append(entry.path)
      elif stat.S_ISREG(info.st_mode):yield Path(entry.path),info
   except OSError:continue

def cache_status(data):
 rows=list(cache_files(data));config=settings(data)
 return {'bytes':sum(stat.st_size for _,stat in rows),'files':len(rows),'limitMB':config['cacheLimitMB'],'automatic':config['automaticCacheCleanup'],'cleanOnNextLaunch':bool(config.get('cleanOnNextLaunch'))}

def cleanup_cache(data,now=None):
 # Call before serving requests. Keep recent files and every project/source asset.
 now=time.time() if now is None else now;config=settings(data)
 if workspace_active(data):return {'removed':0,'bytes':0,'reason':'Another app is using this workspace.'}
 if not config['automaticCacheCleanup'] and not config.get('cleanOnNextLaunch'):return {'removed':0,'bytes':0}
 root=Path(data).resolve();groups={}
 for file,stat in cache_files(data):
  parts=file.relative_to(root).parts
  depth=3 if parts[0]=='preview-images-v1' or (parts[0]=='native-cache' and parts[1] in NATIVE_CACHE_BUCKETS) else 2
  groups.setdefault(parts[:depth],[]).append((file,stat))
 rows=sorted(groups.values(),key=lambda group:max(stat.st_mtime for _,stat in group));total=sum(stat.st_size for group in rows for _,stat in group);limit=config['cacheLimitMB']*1024**2;removed=freed=0
 for group in rows:
  age=now-max(stat.st_mtime for _,stat in group)
  if age<24*3600:continue
  if not config.get('cleanOnNextLaunch') and age<14*86400 and total<=limit:continue
  # Remove an entire cold model cache together; retain a hot packet's images.
  for file,stat in group:
   try:
    folder=root/file.relative_to(root).parts[0]
    if folder.resolve()!=folder or not file.resolve().is_relative_to(folder):continue
    file.unlink()
    removed+=1;freed+=stat.st_size;total-=stat.st_size
   except OSError:continue
 return {'removed':removed,'bytes':freed}

def workspace_active(data):
 pid=read(Path(data)/'runtime.json').get('pid')
 if not isinstance(pid,int) or pid<=0 or pid==os.getpid():return False
 if os.name=='nt':
  import ctypes
  from ctypes import wintypes
  kernel=ctypes.WinDLL('kernel32',use_last_error=True);kernel.OpenProcess.restype=wintypes.HANDLE
  kernel.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)];kernel.CloseHandle.argtypes=[wintypes.HANDLE]
  handle=kernel.OpenProcess(0x1000,False,pid)
  if not handle:return ctypes.get_last_error()==5
  try:
   code=wintypes.DWORD();return bool(kernel.GetExitCodeProcess(handle,ctypes.byref(code))) and code.value==259
  finally:kernel.CloseHandle(handle)
 try:os.kill(pid,0);return True
 except ProcessLookupError:return False
 except PermissionError:return True

def health(data):
 import native_assets
 game=native_assets.find_game_installation();disk=shutil.disk_usage(data)
 warnings=[]
 if game is None:warnings.append({'code':'game','message':'GTA V Legacy was not found. Choose its installation folder to load the original characters.','action':'Choose GTA folder'})
 if disk.free<2*1024**3:warnings.append({'code':'space','message':'Less than 2 GB is free on the workspace drive. Large imports or exports may run out of room.','action':'Open workspace folder'})
 return {'game':str(game) if game else None,'freeBytes':disk.free,'workspace':str(Path(data).resolve()),'warnings':warnings,'cache':cache_status(data)}

def recovery(data,identity):
 if not re.fullmatch('[a-zA-Z0-9_-]{1,80}',identity):raise ValueError('Invalid project identity')
 return Path(data)/'recovery'/(identity+'.json')
