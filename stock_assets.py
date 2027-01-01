"""Index and lazily extract local GTA clothing. Never changes game archives."""
from pathlib import Path
import json,re,threading,math,tempfile
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor,TimeoutError
import work_progress
EXTRACT_LOCK=threading.RLock()
_CATALOG=None
_CATALOG_STAMP=None
_MODEL_INDEX={}
_TEXTURE_INDEX={}
_EXPRESSION_STAMP=None
_EXPRESSIONS={}
import native_assets as native

def catalog(refresh=False):
 global _CATALOG,_CATALOG_STAMP,_MODEL_INDEX,_TEXTURE_INDEX
 folder=native.DEFAULTS.parent/'stock';folder.mkdir(parents=True,exist_ok=True);path=folder/'stock-catalog.json'
 with EXTRACT_LOCK:
  stamp=(str(path),path.stat().st_mtime_ns)if path.is_file()else None
  if not refresh and _CATALOG is not None and stamp==_CATALOG_STAMP:return _CATALOG
  data=json.loads(path.read_text('utf-8'))if path.is_file()else{}
  if refresh or data.get('format')!=5:
   game=native.find_game_installation()
   if game is None:raise ValueError('GTA V Legacy was not found')
   native.bridge('stock-catalog',game,folder);data=json.loads(path.read_text('utf-8'))
  _MODEL_INDEX={m['id']:m for m in data['models']};_TEXTURE_INDEX={}
  for entry in data['files']:
   match=re.match(r'(.+_diff_\d+_)',entry['rawName'].lower())
   if match:_TEXTURE_INDEX.setdefault((entry['space'],match[1]),[]).append(entry)
  _CATALOG=data;_CATALOG_STAMP=(str(path),path.stat().st_mtime_ns)
  return data

def startup_catalog():
 folder=native.DEFAULTS.parent/'stock'
 path=folder/'stock-startup-catalog.json'
 with native.cache_lock(path):
  data=json.loads(path.read_text('utf-8')) if path.is_file() else {}
  if data.get('format')!=6:
   game=native.find_game_installation()
   if game is None:raise ValueError('GTA V Legacy was not found')
   folder.mkdir(parents=True,exist_ok=True)
   native.bridge('stock-startup-catalog',game,folder)
   data=json.loads(path.read_text('utf-8'))
  return data

_PICKER_MODELS={}
_PICKER_CATALOGS={}

def picker_catalog(gender,component):
 if gender not in ('male','female') or component not in (*native.BODY_COMPONENTS,*native.BODY_PROPS):
  raise ValueError('Choose a wardrobe category.')
 folder=native.DEFAULTS.parent/'stock'
 full=folder/'stock-catalog.json'
 if full.is_file():
  with full.open('rb') as stream:
   if b'"format":5' in stream.read(48):return catalog()
 game=native.find_game_installation()
 if game is None:raise ValueError('GTA V Legacy was not found')
 folder.mkdir(parents=True,exist_ok=True)
 path=folder/f'picker-v2-{gender}-{component}.json'
 with native.cache_lock(path):
  if not path.is_file():
   with tempfile.TemporaryDirectory(prefix='picker-',dir=folder) as temporary:
    staging=Path(temporary);request=staging/'request.json'
    request.write_text(json.dumps({'game':str(game),'gender':gender,'component':component}),encoding='utf-8')
    with ThreadPoolExecutor(max_workers=1) as pool:
     future=pool.submit(native.bridge,'stock-picker-catalog',request,staging)
     while True:
      try:future.result(timeout=.15);break
      except TimeoutError:
       try:done,total=map(int,(staging/'wardrobe-progress.txt').read_text().split())
       except (OSError,ValueError):continue
       work_progress.update('Checking GTA archives',done,total+1)
    (staging/'stock-picker-catalog.json').replace(path)
  data=json.loads(path.read_text('utf-8'))
  _PICKER_CATALOGS[gender,component]=data
  for model in data['models']:_PICKER_MODELS[model['id']]=data
  return data

def body_selection_catalog(gender,parts,base):
 catalogs=[base]
 for component,value in parts.items():
  if value==-1:continue
  identity=value.removeprefix('stock:') if isinstance(value,str) else None
  def matches(model):
   return model['gender']==gender and model['component']==component and (
    model['id']==identity if identity else model['baseGame'] and model['drawable']==value)
  if any(matches(model) for data in catalogs for model in data['models']):continue
  data=(_PICKER_MODELS.get(identity) if identity else _PICKER_CATALOGS.get((gender,component))) or picker_catalog(gender,component)
  if not any(data is row for row in catalogs):catalogs.append(data)
 if len(catalogs)==1:return base
 return {**base,'models':list({model['id']:model for data in catalogs for model in data['models']}.values()),
         'files':list({(asset['space'],asset['rawName']):asset for data in catalogs for asset in data['files']}.values())}


def heritage_face_visible(gender, drawable):
 if gender=='male':return 0<=drawable<=20 or 42<=drawable<=44
 return 21<=drawable<=41 or drawable==45

def listing(refresh=False):
 data=catalog(refresh)
 return [{k:v for k,v in model.items()if k!='asset'}|{'name':model['asset']['rawName'],'pack':model['asset']['pack']}for model in data['models'] if model.get('lod') and model.get('texturesUsable',True) and (model['component']!='head' or not model['baseGame'] or heritage_face_visible(model['gender'],model['drawable']))]

def render_expression(identity,gender,model=None):
 """Read the game's female shoe-expression selector; never infer from the mesh."""
 global _EXPRESSION_STAMP,_EXPRESSIONS
 if gender!='female':return {}
 if model is None:
  catalog();model=_MODEL_INDEX.get(identity)
 entry=model
 if not entry or entry['component']!='feet':return {}
 with EXTRACT_LOCK:
  folder=native.DEFAULTS.parent/'stock-expressions-v2';folder.mkdir(parents=True,exist_ok=True)
  game=native.find_game_installation()
  if game is None:return {}
  source=Path(game)/'GTA5.exe';stamp=[str(source),source.stat().st_mtime_ns if source.is_file() else None]
  if stamp!=_EXPRESSION_STAMP:
   path=folder/'expressions.json'
   try:data=json.loads(path.read_text('utf-8'))
   except (OSError,ValueError):data={}
   if data.get('stamp')!=stamp:
    native.bridge('stock-expressions',game,folder);data=json.loads(path.read_text('utf-8'));data['stamp']=stamp;path.write_text(json.dumps(data),encoding='utf-8')
   _EXPRESSIONS=data.get('collections',{});_EXPRESSION_STAMP=stamp
  profile=_EXPRESSIONS.get(entry['asset']['space'].lower(),{})
  if entry['drawable']not in profile.get('drawables',[]):return {}
  lift=profile.get('lifts',{}).get(str(entry['drawable']),profile.get('lift'));expression=profile.get('expression')
  if not isinstance(lift,(int,float))or not math.isfinite(lift)or not 0<=lift<=.5 or expression!=4:return {}
  return {'heelOffset':float(lift),'heelExpression':expression}

def extract(identity,store,preview=False,subset=None):
 with native.cache_lock("stock:"+identity):return extract_files(identity,store,preview,subset)

def outfit_files(model,subset,preview):
 pattern=model['component']+'_diff_'+str(model['drawable']).zfill(3)+'_'
 matches=(a for a in subset['files'] if a['space']==model['asset']['space'] and a['rawName'].lower().startswith(pattern)) if subset is not None else _TEXTURE_INDEX.get((model['asset']['space'],pattern),[])
 textures=sorted(matches,key=lambda a:a['rawName'])
 if preview:textures=textures[:1]
 return [model['asset']]+textures


def prefetch_preview(identities,subset):
 models={model['id']:model for model in subset['models']}
 cache=native.DEFAULTS.parent/'stock-cache'
 with ExitStack() as locks:
  missing={}
  for identity in sorted(set(identities)):
   locks.enter_context(native.cache_lock('stock:'+identity))
   folder=cache/identity
   for source in outfit_files(models[identity],subset,True):
    target=folder/source['name']
    if not target.is_file():missing[source['name']]=(source,target)
  if not missing:return
  cache.mkdir(parents=True,exist_ok=True)
  with tempfile.TemporaryDirectory(prefix='outfit-',dir=cache) as directory:
   staging=Path(directory)
   request=staging/'request.json'
   request.write_text(json.dumps({'game':subset['game'],'files':[source for source,_ in missing.values()]}),encoding='utf-8')
   native.bridge('stock-extract',request,staging)
   for name,(_,target) in missing.items():
    target.parent.mkdir(parents=True,exist_ok=True)
    (staging/name).replace(target)


def extract_files(identity,store,preview=False,subset=None):
 subset=subset if subset is not None else _PICKER_MODELS.get(identity)
 data=subset if subset is not None else catalog()
 model=next((entry for entry in data["models"] if entry["id"]==identity),None) if subset is not None else _MODEL_INDEX.get(identity)
 if not model:raise ValueError('That GTA clothing item is not in the current catalog')
 folder=native.DEFAULTS.parent/'stock-cache'/identity;folder.mkdir(parents=True,exist_ok=True)
 files=outfit_files(model,subset,preview)
 if not all((folder/a['name']).is_file()for a in files):
  request=folder/'request.json';request.write_text(json.dumps({'game':data['game'],'files':files}),encoding='utf-8');native.bridge('stock-extract',request,folder)
 records=[]
 for source in files:
  record=store(source['name'],folder/source['name']);record['resourceName']='builtin:'+source['space'];record['sourcePath']='GTA/'+source['pack']+'/'+source['name'];records.append(record)
 xml=folder/(files[0]['name']+'.xml')
 if not xml.is_file():native.bridge('decode',folder/files[0]['name'],folder)
 import native_tools
 summary=({'triangles':sum(len(g.findtext('IndexBuffer/Data','').split())//3 for g in native.ET.parse(xml).getroot().findall('.//DrawableModelsHigh/Item/Geometries/Item'))}if preview else native_tools.mesh_report(xml,False)['levels']['DrawableModelsHigh'])
 return {'model':records[0],'textures':records[1:],'assets':records,'entry':{k:v for k,v in model.items()if k!='asset'},'geometry':summary,'placeholder':not model.get('lod'),'renderExpressions':render_expression(identity,model['gender'],model)}


def thumbnail_source(identity,store):
 with native.cache_lock('stock:'+identity):
  result=extract_files(identity,store,True)
  folder=native.DEFAULTS.parent/'stock-cache'/identity
  for texture in result['textures']:
   if not(folder/(texture['name']+'.xml')).is_file():native.bridge('decode',folder/texture['name'],folder)
  rig=native.default_rig(result['entry']['gender'])
  meshes=native.model_meshes(folder/(result['model']['name']+'.xml'),folder,rig['skeleton'],result['model']['name'],result['entry'].get('lod') or 'High',256)
  result['preview']={'format':'clothroom-native/1','name':'Clothing','gender':result['entry']['gender'],**rig,'meshes':meshes,'animations':[]}
  return result


def fitting_references(gender, component):
 """Read several base-game cuts without decoding textures or adding project assets."""
 import numpy as np

 data=picker_catalog(gender,component)
 skeleton=native.default_rig(gender)['skeleton']
 references=[]
 for model in data['models']:
  if (model['gender']!=gender or model['component']!=component or not model['baseGame']
      or model['drawable']>19 or not model.get('lod') or not model.get('texturesUsable',True)):
   continue
  identity=model['id']
  source=model['asset']
  folder=native.DEFAULTS.parent/'stock-cache'/identity
  try:
   with native.cache_lock('stock:'+identity):
    folder.mkdir(parents=True,exist_ok=True)
    xml=folder/(source['name']+'.xml')
    if not xml.is_file():
     request=folder/'fit-request.json'
     request.write_text(json.dumps({'game':data['game'],'files':[source]}),encoding='utf-8')
     native.bridge('stock-extract',request,folder)
     native.bridge('decode',folder/source['name'],folder)
    meshes=native.geometry_meshes(xml,skeleton,source['name'],model['lod'])
   if not meshes:continue
   points=np.concatenate([np.asarray(mesh['positions']).reshape(-1,3) for mesh in meshes])
   width,depth,height=np.ptp(points,axis=0)
   if width>.24 and depth>.12 and height>(.18 if component=='lowr' else .22):
    references.append(meshes)
  except (OSError,ValueError,native.ET.ParseError):
   continue
 return references
