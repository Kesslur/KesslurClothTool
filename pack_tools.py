"""Deterministic clothing classification and local pack checks."""
import re
from collections import Counter, defaultdict

COMPONENTS=['p_head','p_eyes','p_ears','p_lwrist','p_rwrist','head','berd','hair','uppr','lowr','hand','feet','teef','accs','task','decl','jbib']
LABELS=['Hats','Glasses','Earrings','Watches','Bracelets','Heads','Masks','Hair','Torsos / arms','Pants','Bags','Shoes','Neck accessories','Accessories','Vests','Decals','Tops / jackets']

def natural(value):
 return tuple((0,int(p))if p.isdigit()else(1,p.casefold())for p in re.split(r'(\d+)',value))

def classify(record):
 name=record['name'].lower();origin=(name+'/'+(record.get('sourcePath')or'')+'/'+(record.get('resourceName')or'')).lower();short=name.split('^')[-1]
 match=re.match(r'(p_head|p_eyes|p_ears|p_lwrist|p_rwrist|[a-z]+)_(?:diff_)?(\d+)(?:_(.*))?\.(ydd|ytd)$',short)
 gender='female'if'mp_f_freemode'in name else'male'if'mp_m_freemode'in name else'female'if'mp_f_freemode'in origin else'male'if'mp_m_freemode'in origin else'female'if re.search(r'(^|[\/ _-])(female|women)([\/ _.-]|$)',origin)else'male'if re.search(r'(^|[\/ _-])(male|men)([\/ _.-]|$)',origin)else None
 component=match[1]if match and match[1]in COMPONENTS else None
 return {'component':component,'category':LABELS[COMPONENTS.index(component)]if component else'Unclassified','gender':gender,'drawable':int(match[2])if match else None,'collection':name.split('^')[0]if'^'in name else'','kind':match[4]if match else name.rsplit('.',1)[-1]}

def item_order(item):
 component=item.get('component','')
 resource=item.get('sourceResource') or ''
 name=item.get('sourceName') or item['name']
 if resource.startswith('edit:') and item.get('nativeTarget'):
  resource=item.get('targetResource') or ''
  if resource.startswith('edit:'):resource=''
  name=item.get('targetName') or name
 return (item.get('gender') or '',COMPONENTS.index(component) if component in COMPONENTS else 99,
         item.get('order',0),natural(resource),natural(name))

def resource_order(groups,read):
 """Only literal dependencies are interpreted; resource Lua is never executed."""
 dependencies={};external=set()
 for name,records in groups.items():
  manifest=next((a for a in records if a['resourcePath'].lower()in('fxmanifest.lua','__resource.lua')),None)
  text=read(manifest).decode('utf-8','replace')if manifest else''
  text=re.sub(r'--\[\[.*?\]\]|--[^\n]*','',text,flags=re.S)
  found=set(re.findall(r"\bdependency\s*(?:\(?\s*)['\"]([^'\"]+)['\"]",text))
  for block in re.findall(r'\bdependencies\s*\{([^}]+)\}',text,re.S):found.update(re.findall(r"['\"]([^'\"]+)['\"]",block))
  external.update(d for d in found if d not in groups and not d.startswith('/'))
  dependencies[name]={d for d in found if d in groups}
 ordered=[];pending=set(groups)
 while pending:
  ready=sorted((n for n in pending if not dependencies[n]&pending),key=natural)
  if not ready:raise ValueError('Imported resources have a dependency cycle: '+', '.join(sorted(pending)))
  ordered.extend(ready);pending.difference_update(ready)
 return ordered,sorted(external,key=natural)

def linux_path_checks(groups,read):
 warnings=[]
 targets=defaultdict(set)
 for resource,records in groups.items():
  paths=defaultdict(set)
  for record in records:
   path=record['resourcePath'].replace('\\','/')
   paths[path.casefold()].add(path)
   filename=path.rsplit('/',1)[-1]
   if path.casefold().startswith('stream/') and '^' in filename and filename.lower().endswith(('.ydd','.ytd','.yld')):
    targets[filename.casefold()].add(resource)
  for manifest in ('fxmanifest.lua','__resource.lua'):
   for actual in sorted(paths[manifest]-{manifest}):
    warnings.append(f'{resource}: Linux expects the manifest filename {manifest}, found {actual}.')
  for record in records:
   if record['resourcePath'].casefold() not in ('fxmanifest.lua','__resource.lua'):continue
   source=re.sub(r'--\[\[.*?\]\]|--[^\n]*','',read(record).decode('utf-8','replace'),flags=re.S)
   declared=set(re.findall(r'''\bdata_file\s+['"][^'"]+['"]\s+['"]([^'"]+)['"]''',source))
   for body in re.findall(r'\b(?:files|client_scripts|server_scripts|shared_scripts)\s*\{([^}]+)\}',source,re.S):
    declared.update(re.findall(r'''['"]([^'"]+)['"]''',body))
   declared.update(re.findall(r'''\b(?:client_script|server_script|shared_script|ui_page)\s+['"]([^'"]+)['"]''',source))
   for reference in sorted(declared):
    path=reference.replace('\\','/').removeprefix('./');matches=paths.get(path.casefold(),set())
    if matches and path not in matches:
     warnings.append(f'{resource}: manifest refers to {reference}, but the file is named {", ".join(sorted(matches))}. Match the case for Linux.')
 for filename,resources in sorted(targets.items()):
  if len(resources)>1:warnings.append(f'{filename} is streamed by {", ".join(sorted(resources))}. Verify which resource should supply this slot.')
 return warnings

def wardrobe_budget(project,imported,generated=None):
 def counts(paths):
  result={gender:{'collections':0,'creatureMetadata':0} for gender in ('male','female')}
  for filename in {path.replace('\\','/').lower() for path in paths}:
   name=filename.rsplit('/',1)[-1]
   match=re.fullmatch(r'mp_([mf])_freemode_01_.+\.ymt',name)
   expression=re.fullmatch(r'mp_creaturemetadata_([mf])_.+\.ymt',name)
   if match or expression:result['male' if (match or expression)[1]=='m' else 'female']['collections' if match else 'creatureMetadata']+=1
  return result
 settings=project.get('buildSettings',{})
 return {'imported':counts(imported),'generated':counts(generated) if generated is not None else None,
         'estimatedSlotsPerGender':8 if settings.get('gameBuild')==3258 and settings.get('edition','legacy')=='legacy' else None}

def replacement_name(name,gender):
 info=classify({'name':name})
 if '^' in name:return name
 ped='mp_f_freemode_01' if gender=='female' else 'mp_m_freemode_01'
 return ped+('_p' if (info['component'] or '').startswith('p_') else '')+'^'+name

def replacement_checks(project,stock_names):
 if project.get('buildSettings',{}).get('mode')!='replace-original':return []
 from native_assets import companion_textures
 warnings=[];targets={};assets=defaultdict(list)
 for record in project.get('assets',[]):assets[record.get('resourceName')].append(record)
 stock={name.casefold():name for name in stock_names}
 for item in project.get('items',[]):
  if item.get('isPedBody') or not item.get('nativeSource'):continue
  name=item.get('targetName') or item.get('sourceName') or ''
  scope=item.get('targetResource') if item.get('nativeTarget') else item.get('sourceResource')
  identity=item.get('nativeTarget') or item['nativeSource']
  target=next((a for a in assets[scope] if a['id']==identity and a['name']==name),None)
  info=classify({'name':name});gender=item.get('gender') or project.get('gender','male')
  if not target or not info['component'] or info['kind']!='ydd':
   warnings.append(f"{item['name']}: no original drawable slot could be identified.");continue
  if (item.get('component') and item['component']!=info['component']) or (info['gender'] and gender!=info['gender']):
   warnings.append(f"{item['name']}: replacement changes the original slot’s gender or clothing type.")
  destination=replacement_name(name,gender);key=destination.casefold()
  if key in targets:warnings.append(f"{item['name']} and {targets[key]} target the same replacement slot ({destination}).")
  targets[key]=item['name']
  if key in stock and stock[key]!=destination:
   warnings.append(f'{destination}: match the original filename case on Linux ({stock[key]}).')
  elif key not in stock:
   warnings.append(f'{destination}: verify the drawable index in the target collection’s YMT or in game. The local GTA catalog did not confirm this slot.')
  old=companion_textures(name,assets[scope],True)
  new=companion_textures(item.get('sourceName') or name,assets[item.get('sourceResource')],True)
  if len(new)>len(old):warnings.append(f"{item['name']}: {len(new)} texture variations exceed the {len(old)} available in the original slot’s imported files.")
 return warnings

def analyse(project,read,*,stock_names=(),generated=None):
 assets=project.get('assets',[]);items=sorted(project.get('items',[]),key=item_order);warnings=[];errors=[];groups=defaultdict(list);categories=Counter();identities=defaultdict(list);paths=Counter()
 model_index={};texture_index=defaultdict(list);info_index={}
 for a in assets:
  info=classify(a);info_index[id(a)]=info;model_index.setdefault((a['id'],a['name'],a.get('resourceName')),a);model_index.setdefault((a['id'],None,a.get('resourceName')),a)
  if info['kind']=='ytd':texture_index[(a.get('resourceName'),info['collection'],info['component'],info['drawable'])].append(a)
  if info['kind']=='ydd':categories[info['category']]+=1
  identities[a['id']].append(a.get('sourcePath')or a['name'])
  if a.get('resourcePath'):groups[a.get('resourceName')or project['name']].append(a);paths[(a.get('resourceName'),a['resourcePath'].casefold())]+=1
 for (resource,path),count in paths.items():
  if count>1:errors.append(f'Duplicate path in {resource}: {path}')
 for name,records in groups.items():
  if not any(a['resourcePath'].lower()in('fxmanifest.lua','__resource.lua')for a in records):errors.append('Missing manifest in '+name)
 clothing_by_model=defaultdict(list)
 for item in items:
  identity=item.get('nativeSource') or item.get('model')
  if identity:
   gender=item.get('gender')
   clothing_by_model[identity].append({'name':item['name'],'gender':gender if gender in ('male','female') else None})
  if not item.get('nativeSource'):continue
  a=model_index.get((item['nativeSource'],item.get('sourceName')or None,item.get('sourceResource')))
  if not a:errors.append('Missing source model: '+item['name']);continue
  info=info_index[id(a)]
  if not info['component']:warnings.append('Choose a supported clothing component for '+item['name'])
  if not info['gender']:warnings.append(item['name']+': gender inferred from the selected character; confirm it before building')
  textures=texture_index.get((a.get('resourceName'),info['collection'],info['component'],info['drawable']),[])
  if not textures:warnings.append(item['name']+': no companion YTD found; an embedded diffuse is required')
  if len(textures)>26:errors.append(item['name']+': more than 26 texture variations')
 try:order,external=resource_order(groups,read)
 except ValueError as error:errors.append(str(error));order=[];external=[]
 warnings.extend('Requires external resource: '+name for name in external)
 warnings.extend(linux_path_checks(groups,read))
 warnings.extend(replacement_checks(project,stock_names))
 budget=wardrobe_budget(project,(name+'/'+a['resourcePath'] for name,records in groups.items() for a in records),generated)
 if budget['estimatedSlotsPerGender'] is not None:
  for gender,imported in budget['imported'].items():
   produced=budget['generated'][gender] if budget['generated'] is not None else {}
   count=sum(imported.values())+sum(produced.values())
   if count>budget['estimatedSlotsPerGender']:
    warnings.append(f'{gender.title()}: {count} packaged YMT files exceed the estimated build 3258 allowance of 8. Check the full server load order.')
 return {'errors':errors,'warnings':warnings,'wardrobeBudget':budget,'categories':dict(categories),'resources':order,'externalDependencies':external,'duplicates':[{'paths':sorted(set(paths)),'copies':len(paths)}for paths in identities.values()if len(set(paths))>1], 'duplicateClothing':[pieces for pieces in clothing_by_model.values() if len(pieces)>1], 'drawables':[{'name':i['name'],'gender':i.get('gender'),'component':i.get('component'),'source':i.get('sourceName'),'resource':i.get('sourceResource')}for i in items], 'files':len(assets),'bytes':sum(a.get('size',0)for a in {a['id']:a for a in assets}.values())}

def loose_scope(path):
 parts=path.replace('\\','/').split('/')[:-1]
 while parts and re.fullmatch(r'models?|textures?|stream|ydd|ytd',parts[-1],re.I):parts.pop()
 return 'loose:'+('/'.join(parts)or'files')
