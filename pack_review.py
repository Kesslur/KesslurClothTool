"""Plain-language import/export checks. Repairs only make reversible project copies."""
from pathlib import Path
from collections import Counter, defaultdict
import work_progress
import copy,hashlib,json,re,xml.etree.ElementTree as ET
import native_assets as native

COMPONENTS=set('head berd hair uppr lowr hand feet teef accs task decl jbib p_head p_eyes p_ears p_lwrist p_rwrist'.split())

def identity(asset):return (asset['id'],asset['name'],asset.get('resourceName'),asset.get('resourcePath'))

def source_for(item,assets):
 return next((a for a in assets if a['id']==item.get('nativeSource',item.get('model'))and(not item.get('sourceName')or a['name']==item['sourceName'])and a.get('resourceName')==item.get('sourceResource')),None)

def texture_records(item,assets):
 source=source_for(item,assets)
 return [a for a in native.companion_textures(source['name'],[a for a in assets if a.get('resourceName')==source.get('resourceName')],True)if a['id']not in item.get('disabledVariations',[])]if source else[]

def cached_texture_metadata(data, identity):
 target=Path(data)/'texture-metadata'/identity
 # Windows readers and an atomic replacement can briefly block each other.
 with native.cache_lock(target):
  try:return json.loads((target/'info.json').read_text('utf-8'))
  except FileNotFoundError:return None

def inspect_model(project,item,path,data):
 with native.cache_lock("inspect:"+str(item.get("nativeSource"))):return inspect_model_files(project,item,path,data)

def missing_lods(levels):
 return not levels['DrawableModelsMedium']['vertices'] or not levels['DrawableModelsLow']['vertices']

def inspection_current(report,signature,item):
 return report and report.get('externalSignature')==signature and (
  'clothTopology' in report or item.get('clothSource') or not missing_lods(report['levels']))

def inspect_model_files(project,item,path,data):
 source=source_for(item,project['assets'])
 if not source:raise ValueError('The original model is missing; import it again.')
 folder=Path(data)/'inspection-cache'/source['id'];folder.mkdir(parents=True,exist_ok=True)
 external=texture_records(item,project['assets'])
 signature=hashlib.sha256(json.dumps([(a['id'],a['name'])for a in external]).encode()).hexdigest()
 report_file=folder/('report-v2-'+signature+'.json')
 cached=json.loads(report_file.read_text('utf-8'))if report_file.is_file()else None
 if inspection_current(cached,signature,item):return cached
 model_report=folder/'model-v1.json'
 try:
  geometry=json.loads(model_report.read_text('utf-8'))
  if not isinstance(geometry,dict) or not {'levels','issues','embedded','clothTopology'}<=geometry.keys():raise ValueError('Incomplete model inspection')
 except (FileNotFoundError,ValueError):
  xml=folder/'input.ydd.xml'
  if not xml.is_file():
   model=path(source['id']);digest=source['id'] if model.name==source['id'] and re.fullmatch(r'[a-f0-9]{64}',model.name) else None
   xml=native.decoded_model(model,Path(data)/'native-cache',content_digest=digest)/'clothing.ydd.xml'
  import native_tools
  root=ET.parse(xml).getroot();mesh=native_tools.mesh_report(root,False);textures=[]
  for node in root.findall('.//TextureDictionary/Item'):textures.append({'name':node.findtext('Name','Embedded texture'),'width':native.integer(node,'Width'),'height':native.integer(node,'Height'),'mips':native.integer(node,'MipLevels')})
  geometry={'levels':mesh['levels'],'issues':mesh['issues'],'embedded':textures,'clothTopology':mesh['clothTopology']}
  temporary=model_report.with_suffix('.tmp');temporary.write_text(json.dumps(geometry),encoding='utf-8');temporary.replace(model_report)
 external_textures=[]
 if external:
  requests=[]
  for record in external:
   cached_textures=cached_texture_metadata(data,record['id'])
   if cached_textures is not None:external_textures.extend(cached_textures);continue
   requests.append({'id':record['id'],'name':record['name'],'path':str(path(record['id']))})
  if requests:
   request_file=folder/'texture-request.json';request_file.write_text(json.dumps({'files':requests}),encoding='utf-8');native.bridge('texture-info',request_file,folder)
   for info in json.loads((folder/'texture-info.json').read_text('utf-8')):
    target=Path(data)/'texture-metadata'/info['id']
    with native.cache_lock(target):
     target.mkdir(parents=True,exist_ok=True)
     if not (target/'info.json').is_file():
      temporary=target/'info.tmp';temporary.write_text(json.dumps(info['textures']),encoding='utf-8');temporary.replace(target/'info.json')
    external_textures.extend(info['textures'])
 result={**geometry,'external':external_textures,'externalInspected':True,'externalSignature':signature}
 temporary=report_file.with_suffix('.tmp');temporary.write_text(json.dumps(result),encoding='utf-8');temporary.replace(report_file);return result

def review(project,path,data):
 import pack_tools
 from texture_tools import RECOMMENDED_MAX_SIZE,is_palette_texture
 assets=project.get('assets',[]);issues=[];checked=0;pending=[];cloth_lod_models=0;palette_textures=0
 def add(code,message,item=None,severity='warning',fix=None,**details):issues.append({'code':code,'message':message,'item':item.get('id')if item else None,'severity':severity,'fix':fix,**details})
 items=project.get('items',[])
 total=len(assets)+len(items)+1
 def progress(label,done):
  if done % 32 == 0 or done in (len(assets),len(assets)+len(items),total):
   work_progress.update(label,done,total)
 sources=defaultdict(list)
 companions=defaultdict(list)
 known_ids=set()
 def texture_key(resource,name):
  info=native.clothing_info(name)
  return resource,info['prefix'].casefold(),info['component'],info['number']
 def find_source(item):
  return source_for(item,sources[item.get('nativeSource')])
 seen=set();duplicate_count=0
 work_progress.update('Checking local files',0,total)
 for index,asset in enumerate(assets):
  progress('Checking local files',index)
  identity_id=asset['id']
  sources[identity_id].append(asset)
  if asset['name'].lower().endswith('.ytd'):
   companions[texture_key(asset.get('resourceName'),asset['name'])].append(asset)
  exists=identity_id in known_ids or path(identity_id).is_file()
  if exists:known_ids.add(identity_id)
  key=identity(asset)
  if key in seen:duplicate_count+=1
  seen.add(key)
  if not exists:add('missing-file','A local file is missing: '+asset['name'],severity='error')
 if duplicate_count:add('duplicate-records',f'{duplicate_count} duplicate file references can be merged safely.',fix='dedupe')
 for index,item in enumerate(items):
  progress('Checking clothing assignments and textures',len(assets)+index)
  if not item.get('nativeSource'):
   add('preview-model',item['name']+': preview-format model needs conversion to YDD before FiveM export.',item,'error');continue
  source=find_source(item)
  if not source:add('missing-model',item['name']+': original model is missing. Import its YDD again.',item,'error');continue
  if item.get('gender')not in ('male','female'):add('gender',item['name']+': choose Male or Female in the clothing settings.',item,'error')
  if item.get('component')not in COMPONENTS:add('category',item['name']+': choose a clothing category.',item,'error')
  disabled=set(item.get('disabledVariations',[]))
  textures=sorted((a for a in companions[texture_key(source.get('resourceName'),source['name'])] if a['id'] not in disabled),key=lambda a:a['name'].casefold())
  if len(textures)>26:add('variations',f"{item['name']} has {len(textures)} / 26 texture variations. Remove {len(textures)-26} before exporting.",item,'error')
  signature=hashlib.sha256(json.dumps([(a['id'],a['name'])for a in textures]).encode()).hexdigest()
  cached=Path(data)/'inspection-cache'/source['id']/('report-v2-'+signature+'.json')
  inspected=json.loads(cached.read_text('utf-8'))if cached.is_file()else None
  if inspection_current(inspected,signature,item):
   checked+=1;levels=inspected['levels'];high=levels['DrawableModelsHigh'];medium=levels['DrawableModelsMedium'];low=levels['DrawableModelsLow']
   if high['triangles']>10000:add('geometry',f"{item['name']}: {high['triangles']:,} high-detail triangles. Consider a lighter copy; 10,000 is this app's inspection target, not a universal FiveM limit.",item,fix='optimize',actual=high['triangles'],target=10000,unit='triangles')
   if missing_lods(levels) and (item.get('clothSource') or inspected.get('clothTopology')):cloth_lod_models+=1
   elif missing_lods(levels):add('lods',item['name']+': Missing '+('medium and low'if not medium['vertices']and not low['vertices']else 'medium'if not medium['vertices']else 'low')+' detail. These are smaller models used when players are farther away.',item,fix='optimize')
   if low['vertices']>=500:add('low-lod',item['name']+f": Low-detail model needs reducing: {low['vertices']:,} vertices; target 499 or fewer.",item,fix='optimize',actual=low['vertices'],target=499,unit='vertices')
   for message in inspected['issues']:
    if 'LOD is missing'in message or 'Low LOD exceeds'in message:continue
    metric=None
    if message.startswith('High LOD exceeds'):metric=(high['vertices'],10000)
    elif message.startswith('Medium LOD exceeds'):
     # A two-triangle quad needs four vertices to keep its shape.
     if high['triangles']==2 and high['vertices']==4 and medium['vertices']<=4:continue
     metric=(medium['vertices'],int(high['vertices']*.5))
    if metric:add('mesh',item['name']+': '+message+f' ({metric[0]:,} vertices; target {metric[1]:,} or fewer).',item,actual=metric[0],target=metric[1],unit='vertices')
    else:add('mesh',item['name']+': '+message,item)
   if not textures and not inspected['embedded']:add('missing-texture',item['name']+': no companion or embedded texture was found. Import its YTD.',item,'error')
   external_names={t.get('name','').lower()for t in inspected.get('external',[])}
   active_embedded=[t for t in inspected['embedded']if not t.get('name')or t['name'].lower()not in external_names]
   for texture in active_embedded+inspected.get('external',[]):
    width,height=texture['width'],texture['height'];expected=max(width,height).bit_length();reasons=[]
    if max(width,height)>RECOMMENDED_MAX_SIZE:reasons.append(f'{width:,} × {height:,} pixels is larger than the {RECOMMENDED_MAX_SIZE:,}-pixel target; reducing it saves texture memory')
    if texture['mips']<expected and is_palette_texture(texture.get('name')):
     palette_textures+=1
    elif texture['mips']<expected:reasons.append(f"{texture['mips']} of {expected} distance sizes (mipmaps) are present; missing sizes can cause shimmer when zooming out")
    if reasons:add('texture-size',item['name']+': '+texture.get('name',texture.get('Name','Texture'))+': '+'. '.join(reasons)+'.',item,fix='textures',textureName=texture.get('name'),missingMipmaps=texture['mips']<expected)
  else:
   pending.append(item['id'])
   if not textures:add('check-embedded',item['name']+': no companion YTD. Run model inspection to check for embedded textures.',item)
  for asset_id in {item.get('texture'),*(v.get('texture')for v in item.get('textureVariations',{}).values())}-{None}:
   if asset_id not in sources:continue
   try:
    from PIL import Image
    with Image.open(path(asset_id))as image:
     if max(image.size)>RECOMMENDED_MAX_SIZE:add('texture-size',item['name']+f': replacement texture exceeds {RECOMMENDED_MAX_SIZE:,} pixels. Optimize its texture copy.',item,fix='textures')
   except (OSError,ValueError):pass
 # Keep the established dependency and resource-path checks in the same review.
 progress('Checking resource dependencies',len(assets)+len(items))
 legacy=pack_tools.analyse(project,lambda a:path(a['id']).read_bytes()if path(a['id']).is_file()else b'')
 manifests=dict(missing_manifests(project))
 for error in legacy['errors']:
  resource=error.removeprefix('Missing manifest in ')
  if error.startswith('Missing manifest in ') and resource in manifests:
   add('missing-manifest',error,severity='error',fix='manifest',resource=resource);continue
  if not error.startswith(('Missing source model:','Duplicate path'))and'more than 26'not in error:add('resource',error,severity='error')
 paths={}
 for a in assets:
  if a.get('resourcePath'):
   key=(a.get('resourceName'),a['resourcePath'].casefold())
   if key in paths and paths[key]!=a['id']:add('conflict','Two different files use the same resource path: '+str(key),severity='error')
   paths[key]=a['id']
 for dependency in legacy['externalDependencies']:add('dependency','Install required server resource: '+dependency)
 # An explicit index is conflicting only within the same original resource domain.
 slots={}
 for item in project.get('items',[]):
  if not item.get('isResourceItem')or item.get('forceNew')or item.get('sourceDrawable')is None:continue
  source=find_source(item)
  if not source:continue
  domain=(item.get('sourceResource'),item.get('gender'),item.get('component'),source['name'].split('^')[0]if'^'in source['name']else'',item['sourceDrawable'])
  previous=slots.get(domain)
  if previous and previous.get('model')!=item.get('model'):add('duplicate-index',item['name']+': another model uses the same drawable index in this resource.',item,'error')
  slots.setdefault(domain,item)
 groups={'assignments':0,'files':0,'conflicts':0,'budgets':0,'other':0}
 for issue in issues:
  issue['group']='assignments'if issue['code']in ('gender','category','preview-model')else'files'if issue['code']in ('missing-file','missing-model','missing-texture','check-embedded')else'conflicts'if issue['code']in ('conflict','duplicate-records','duplicate-index','resource','missing-manifest')else'budgets'if issue.get('fix')in ('optimize','textures')or issue['code']in ('variations','model-inspection')else'other'
  groups[issue['group']]+=1
 progress('Pack review complete',total)
 return {'groups':groups,'clothLodModels':cloth_lod_models,'paletteTextures':palette_textures,'uninspectedModels':sum(bool(i.get('nativeSource'))for i in project.get('items',[]))-checked,'issues':issues,'errors':sum(i['severity']=='error'for i in issues),'warnings':sum(i['severity']=='warning'for i in issues),'checkedModels':checked,'pendingModelIds':pending,'safeFixes':duplicate_count}

def missing_manifests(project):
 groups={}
 for asset in project.get('assets',[]):
  if asset.get('resourcePath'):
   groups.setdefault(asset.get('resourceName') or project['name'],[]).append(asset)
 for resource,records in groups.items():
  paths=[a['resourcePath'] for a in records]
  if any(path.lower() in ('fxmanifest.lua','__resource.lua') for path in paths):continue
  metadata={}
  has_clothing=False
  for path in paths:
   if not re.fullmatch(r"[A-Za-z0-9_./ ^-]+",path) or any(part in ('','.','..') for part in path.split('/')):break
   name=Path(path).name.lower()
   if path.lower().startswith('stream/') and Path(name).suffix in ('.ydd','.ytd','.ymt','.yld'):
    has_clothing|=name.endswith('.ydd')
   elif name.endswith('_shop.meta'):metadata[path]='SHOP_PED_APPAREL_META_FILE'
   elif name=='pedalternatevariations.meta':metadata[path]='ALTERNATE_VARIATIONS_FILE'
   elif name=='first_person_alternates.meta':metadata[path]='PED_FIRST_PERSON_ALTERNATE_DATA'
   elif name!='clothes_dump.json':break
  else:
   if not has_clothing:continue
   entries=''.join(f"  '{path}',\n" for path in sorted(metadata))
   data_files=''.join(f"data_file '{metadata[path]}' '{path}'\n" for path in sorted(metadata))
   yield resource,"fx_version 'cerulean'\ngame 'gta5'\n"+("files {\n"+entries+"}\n"+data_files if entries else '')

def safe_fixes(project):
 result=copy.deepcopy(project);seen=set();records=[]
 for asset in result.get('assets',[]):
  key=identity(asset)
  if key not in seen:seen.add(key);records.append(asset)
 result['assets']=records
 return result

def swatch(record,path,data,store):
 with native.cache_lock("swatch:"+record['id']):return swatch_file(record,path,data,store)

def swatch_file(record,path,data,store):
 from PIL import Image
 name_key=hashlib.sha256(record['name'].casefold().encode()).hexdigest()[:16]
 source=path(record['id']);folder=Path(data)/'swatch-cache'/record['id']/name_key;folder.mkdir(parents=True,exist_ok=True);target=folder/'colour-128.png'
 metadata=folder/'dimensions.json'
 if not target.is_file() or not metadata.is_file():
  dimensions=None
  def render(source):
   if isinstance(source,Path) and source.suffix.casefold()=='.dds':
    image=native.load_rgba_image(source)
   else:
    with Image.open(source)as original:image=original.convert('RGBA')
   dimensions={'width':image.width,'height':image.height}
   if not target.is_file():
    image.thumbnail((128,128),Image.Resampling.LANCZOS)
    temporary=target.with_suffix('.tmp')
    image.save(temporary,format='PNG',compress_level=1)
    temporary.replace(target)
   return dimensions
  if record['name'].lower().endswith('.ytd'):
   import base64,io,native_worker
   name=Path(record['name']).stem.split('^')[-1]
   shared=Path(data)/'native-cache'/'decoded-textures-v1'/source.name/'texture.ytd.xml'
   if not shared.is_file():
    try:
     swatch=native_worker.decode(native.BRIDGE,source,folder,operation='texture-swatch',texture_name=name)
     if swatch:
      render(io.BytesIO(base64.b64decode(swatch['dds'])))
      dimensions={'width':swatch['width'],'height':swatch['height']}
    except (ValueError,OSError,RuntimeError):
     pass
   if dimensions is None:
    decoded,xml=native.decoded_texture_dictionary(source,Path(data)/'native-cache')
    textures=ET.parse(xml).getroot().findall('Item')
    chosen=native.colour_texture_node(textures,(name,))
    if chosen is None:raise ValueError('No color texture was found in this dictionary')
    dimensions=render(decoded/Path(chosen.findtext('FileName')).name)
  else:dimensions=render(source)
  temporary=metadata.with_suffix('.tmp');temporary.write_text(json.dumps(dimensions),encoding='utf-8');temporary.replace(metadata)
 else:dimensions=json.loads(metadata.read_text('utf-8'))
 return {**store('texture-colour.png',target),**dimensions}
