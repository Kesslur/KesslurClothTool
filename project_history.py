"""Immutable local restore points. Asset bytes remain content-addressed on disk."""
from pathlib import Path
import datetime,hashlib,json,uuid
from functools import lru_cache

def signature(project):
 clean={**project,'assets':[a for a in project.get('assets',[])if not a['name'].endswith('-thumbnail.png')]}
 if 'items' in project:clean['items']=[{key:value for key,value in item.items()if key not in ('thumbnail','thumbnailKey')}for item in project['items']]
 return hashlib.sha256(json.dumps(clean,sort_keys=True).encode()).hexdigest()

def record(data,project,label='Saved changes',stamp=None):
 folder=Path(data)/'history'/project['id'];folder.mkdir(parents=True,exist_ok=True);entries=listing(data,project['id']);stamp=stamp or signature(project)
 if entries and entries[0].get('signature')==stamp:return
 identity=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:8]
 value={'id':identity,'time':datetime.datetime.now(datetime.timezone.utc).isoformat(),'label':str(label)[:120],'signature':stamp,'project':project}
 temporary=folder/(identity+'.tmp');temporary.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8');temporary.replace(folder/(identity+'.json'))
 for old in entries[99:]:
  file=folder/(old['id']+'.json')
  if file.resolve().parent==folder.resolve():file.unlink(missing_ok=True)

@lru_cache(maxsize=256)
def _entry_metadata(file,stamp,size):
 value=json.loads(file.read_text('utf-8'))
 if not isinstance(value,dict)or not all(key in value for key in ('id','signature','project')):return None
 return {key:value for key,value in value.items()if key!='project'}

def listing(data,identity):
 folder=Path(data)/'history'/identity;output=[]
 for file in sorted(folder.glob('*.json'),reverse=True):
  try:
   info=file.stat()
   metadata=_entry_metadata(file,info.st_mtime_ns,info.st_size)
  except (OSError,ValueError):continue
  if metadata:output.append(metadata.copy())
 return output

def texture_versions(project,item):
 from native_assets import companion_textures,ordered_texture_variations
 records=[asset for asset in project.get('assets',[]) if asset.get('resourceName')==item.get('sourceResource')]
 source=next((asset for asset in records if asset['id']==item.get('nativeSource')
              and (not item.get('sourceName') or asset['name']==item['sourceName'])),None)
 if source is None:return [],None
 disabled=set(item.get('disabledVariations',[]))
 variants=ordered_texture_variations(item,[asset for asset in companion_textures(source['name'],records,True)
                                          if asset['id'] not in disabled])
 slot=item.get('nativeTextureSlot')
 active=item.get('nativeTextureSource')
 if type(slot) is int and 0<=slot<len(variants) and variants[slot]['id']==active:
  return variants,variants[slot]
 return variants,next((asset for asset in variants if asset['id']==active),variants[0] if variants else None)

def restore(data,project,identity,item_id=None,variation=None):
 if not isinstance(identity,str)or not all(c.isalnum()or c=='_'for c in identity):raise ValueError('Invalid restore point')
 value=json.loads((Path(data)/'history'/project['id']/(identity+'.json')).read_text('utf-8'))['project']
 if not item_id:return value
 old=next((i for i in value['items']if i['id']==item_id),None)
 if not old:raise ValueError('That item did not exist at this restore point')
 current=next((i for i in project['items']if i['id']==item_id),None)
 if variation:
  if current is None:raise ValueError('Restore the item before restoring one of its colours')
  variants,active=texture_versions(project,current)
  target=active if active and active['id']==variation else next((asset for asset in variants if asset['id']==variation),None)
  versions,previous_active=texture_versions(value,old)
  old_target=next((asset for asset in versions if target and asset['name']==target['name']),None)
  key=target['name'] if target else variation
  identity=old_target['id'] if old_target else variation
  appearances=old.get('textureVariations',{})
  previous=appearances.get(key,appearances.get(identity))
  if (old_target and old_target is previous_active) or (not target and old.get('nativeTextureSource')==variation):
   previous={'texture':old.get('texture'),'colour':old.get('colour','#ffffff')}
  elif old_target and previous is None:
   previous={'texture':None,'colour':'#ffffff'}
  if previous is None:raise ValueError('That variation is not in this restore point')
  previous={'texture':previous.get('texture'),'colour':previous.get('colour','#ffffff')}
  current.setdefault('textureVariations',{})[key]=previous
  if (target and target is active) or (not target and current.get('nativeTextureSource')==variation):current.update(previous)
 else:
  if current:project['items'][project['items'].index(current)]=old
  else:project['items'].append(old)
 existing={json.dumps(asset,sort_keys=True) for asset in project['assets']}
 for asset in value.get('assets',[]):
  key=json.dumps(asset,sort_keys=True)
  if key not in existing:
   project['assets'].append(asset)
   existing.add(key)
 return project
