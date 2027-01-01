"""Conservative geometry-fit suggestions for imports with no gender in their names."""
from pathlib import Path
import json,math,re
import native_assets as n
from functools import lru_cache

@lru_cache(maxsize=4)
def reference(gender,component,defaults_path):
 data=n.body_character(gender,n.appearance_defaults()[gender]);part={'jbib':'uppr','berd':'head','hair':'head','p_head':'head','p_eyes':'head','p_ears':'head','hand':'uppr','teef':'uppr','accs':'uppr','task':'uppr','decl':'uppr'}.get(component,component)
 points=[]
 for mesh in data['meshes']:
  if mesh['component']==part:
   values=mesh['positions'];step=max(1,len(values)//3//160);points.extend(tuple(values[i:i+3])for i in range(0,len(values)-2,step*3))
 return points

def suggest(body,data,asset_path):
 item=body['item'];gender=body.get('fallback','male');gender=gender if gender in ('male','female')else'male';source=asset_path(item['model']);folder=Path(data)/'gender-fit'/item['model'];folder.mkdir(parents=True,exist_ok=True);cache=folder/'suggestion.json'
 if cache.is_file():return json.loads(cache.read_text('utf-8'))
 result={'gender':gender,'confidence':'low','reason':'No reliable gender marker; using the current character as a fallback.'}
 try:
  if not item.get('nativeSource'):return result
  xml=folder/'model.ydd.xml'
  with n.cache_lock(folder):
   if not xml.is_file():
    model=folder/'model.ydd';model.write_bytes(source.read_bytes());n.bridge('decode',model,folder)
  points=[]
  for geo in n.ET.parse(xml).getroot().findall('.//DrawableModelsHigh/Item/Geometries/Item'):
   layout=[x.tag for x in geo.find('VertexBuffer/Layout')];offset=sum(2 if x.startswith('TexCoord')else n.WIDTHS.get(x,4)for x in layout[:layout.index('Position')]);lines=n.vertex_text(geo).strip().splitlines();step=max(1,len(lines)//64)
   for line in lines[::step]:points.append(tuple(float(x)for x in line.split()[offset:offset+3]))
  if points:
   scores={}
   for candidate in ['male','female']:
    refs=reference(candidate,item.get('component','uppr'),str(n.DEFAULTS))
    if not refs:continue
    errors=[min(sum((a-b)**2 for a,b in zip(p,q))for q in refs)for p in points];scores[candidate]=sum(sorted(errors)[:max(1,int(len(errors)*.8))])/max(1,int(len(errors)*.8))
   if len(scores)==2:
    best=min(scores,key=scores.get);other='female'if best=='male'else'male';margin=(scores[other]-scores[best])/max(scores[other],1e-8)
    result={'gender':best,'confidence':'medium'if margin>.2 else'low','reason':'Suggested from the closest default body geometry. Review the side-by-side fit to confirm.'}
  cache.write_text(json.dumps(result),encoding='utf-8')
 except (OSError,ValueError,IndexError,TypeError):pass
 return result

def suggest_category(source, data, gender):
 """Return a category only when attachment and shape give a clear match."""
 try:
  xml=n.decoded_model(source,Path(data)/'import-category',content_digest=source.name)/'clothing.ydd.xml'
  skeleton=n.read_skeleton(xml)
  skinned=any(n.integer(model,'HasSkin') for model in n.ET.parse(xml).findall('.//DrawableModelsHigh/Item'))
  if not skeleton and skinned:
   skeleton=n.default_rig('female' if gender=='female' else 'male')['skeleton']
  meshes=n.geometry_meshes(xml,skeleton)
  if not meshes:return None
  if any(mesh.get('clothBindings') for mesh in meshes):return None
  from collections import Counter
  influences=Counter()
  points=[]
  for mesh in meshes:
   values=mesh['positions']
   step=max(1,len(values)//3//300)
   for vertex in range(0,len(values)//3,step):
    points.append(tuple(values[3*vertex:3*vertex+3]))
    start=4*vertex
    for joint,weight in zip(mesh['joints'][start:start+4],mesh['weights'][start:start+4]):
     if weight>0 and 0<=joint<len(skeleton):
      influences[skeleton[joint]['name'].lower()]+=weight
  if not points or not all(math.isfinite(v) for point in points for v in point):return None
  axes=list(zip(*points))
  low=[min(axis) for axis in axes];high=[max(axis) for axis in axes]
  width,depth,height=[upper-lower for lower,upper in zip(low,high)]
  total=sum(influences.values())
  if total:
   def share(names):
    return sum(influences[name] for name in names)/total
   feet={prefix+side+suffix for side in ('l','r') for prefix,suffix in
         (('skel_','_foot'),('skel_','_toe0'),('ik_','_foot'),('ph_','_foot'))}
   if share(feet)>.95 and high[2]<-.45 and height<.40:return 'feet'
   for side in ('l','r'):
    wrist={f'skel_{side}_hand',f'rb_{side}_forearmroll',f'ph_{side}_hand'}
    if share(wrist)>.97 and max(width,depth,height)<.14:return f'p_{side}wrist'
   if share({'skel_head'})<.97:return None
  # Deep, head-sized shells in attachment coordinates have a crown above the
  # pivot. Shallow eyewear and other small props need an explicit category.
  if (.24<=width<=.43 and .19<=depth<=.37 and .19<=height<=.36
      and all(lower<0<upper for lower,upper in zip(low,high))
      and high[0]>.14 and (not skinned and not skeleton or total)):
   crown=[point for point in points if point[0]>.10]
   if crown and all(max(axis)-min(axis)>.12 for axis in list(zip(*crown))[1:]):
    return 'p_head'
 except (OSError,ValueError,IndexError,TypeError,AttributeError,n.ET.ParseError):
  pass
 return None

@lru_cache(maxsize=24)
def fit_region(gender, part, head):
 reference_part='uppr' if part in ('p_lwrist','p_rwrist') else part
 option=head if part=='head' and head is not None else n.appearance_defaults()[gender][reference_part]
 data=n.body_character(gender,{reference_part:option})
 points=[]
 wrist=part in ('p_lwrist','p_rwrist')
 mesh_component='uppr' if wrist else part
 bone_names=[bone['name'].lower() for bone in data['skeleton']]
 included=set()
 if wrist:
  side=part[2]
  included={f'skel_{side}_hand',f'rb_{side}_forearmroll'}
 elif part=='uppr':
  included={name for name in bone_names if 'spine' in name or 'clavicle' in name or name=='skel_pelvis'}
 for mesh in data['meshes']:
  if mesh['component']!=mesh_component:continue
  positions=mesh['positions']
  for index,(x,y,z) in enumerate(zip(positions[0::3],positions[1::3],positions[2::3])):
   at=4*index
   if included and sum(weight for joint,weight in zip(mesh['joints'][at:at+4],mesh['weights'][at:at+4])
                       if 0<=joint<len(bone_names) and bone_names[joint] in included)<.6:
    continue
   points.append((x,z+data.get('offset',.97),-y))
 if not points:return None
 bounds=[(min(axis),max(axis)) for axis in zip(*points)]
 return [(lo+hi)/2 for lo,hi in bounds],[hi-lo for lo,hi in bounds]


def opposite_fit(body):
 """Match the reference body's proportions while keeping the copy editable."""
 source,target=body.get('from'),body.get('to')
 if {source,target}!={'male','female'}:return None
 component=body.get('component')
 part={'head':'head','hair':'head','berd':'head','p_head':'head','p_eyes':'head','p_ears':'head',
       'uppr':'uppr','jbib':'uppr','accs':'uppr','teef':'uppr','task':'uppr','decl':'uppr',
       'hand':'uppr','lowr':'lowr','feet':'feet','p_lwrist':'p_lwrist','p_rwrist':'p_rwrist'}.get(component)
 if not part:return None
 try:
  heads=body.get('heads') or {}
  def region(gender):
   head=heads.get(gender)
   return fit_region(gender,part,head if isinstance(head,(str,int)) and head!=-1 else None)
  center,span=region(source)
  target_center,target_span=region(target)
  ratio=[max(.85,min(1.15,b/a)) if a>.01 else 1 for a,b in zip(span,target_span)]
  fit=body.get('fit') or {}
  position=fit.get('position',[0,0,0])
  if component.startswith('p_'):
   # Rigid props already follow the target bone and its attachment pivot.
   ratio=[math.prod(ratio)**(1/3)]*3
   position=[value*factor for value,factor in zip(position,ratio)]
  else:
   position=[b+(value-a)*factor for a,b,value,factor in zip(center,target_center,position,ratio)]
   if component=='feet':
    # Bare-foot references do not describe a boot's shaft. Preserve the
    # original vertical envelope so the shaft does not rise through cuffs.
    ratio[1]=1
    position[1]=fit.get('position',[0,0,0])[1]
  return {'position':position,'rotation':fit.get('rotation',[0,0,0]),
          'scale':[value*factor for value,factor in zip(fit.get('scale',[1,1,1]),ratio)]}
 except (OSError,ValueError,TypeError,AttributeError):
  return None
