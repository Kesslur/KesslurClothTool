"""Resolve local garment references to the collection IDs written by this build."""
import copy,json
from collections import defaultdict
import native_assets as n
from pack_builder import COMPONENTS,PROPS

def create(project,generated,moved_slots=None):
 catalog=json.loads(generated.get('clothing-catalog.json',b'[]'));known={i['id']for i in catalog if i.get('id')}
 items=project.get('items',[]);items_by_id={item['id']:item for item in items}
 def texture_key(name,resource):
  info=n.clothing_info(name)
  return resource,info['prefix'].casefold(),info['component'],info['number']
 texture_index=defaultdict(list)
 for asset in project.get('assets',[]):
  if asset['name'].lower().endswith('.ytd'):
   texture_index[texture_key(asset['name'],asset.get('resourceName'))].append(asset)
 for variants in texture_index.values():variants.sort(key=lambda asset:asset['name'].casefold())
 for item in items:
  if item['id']in known or item.get('isPedBody')or not item.get('nativeSource') or (item.get('reserveDrawable') and project.get('buildSettings',{}).get('mode')!='replace-original'):continue
  name=item.get('targetName')or item.get('sourceName','');info=n.clothing_info(name);component=info['component'];gender=item.get('gender')or project.get('gender','male');ped='mp_'+('f'if gender=='female'else'm')+'_freemode_01';prefix=info['prefix'].rstrip('^');collection=prefix.removeprefix(ped+'_p_').removeprefix(ped+'_')if prefix not in(ped,ped+'_p')else''
  if component not in COMPONENTS and component not in PROPS:continue
  textures=texture_index[texture_key(item.get('sourceName',name),item.get('sourceResource'))]
  catalog.append({'id':item['id'],'name':item['name'],'gender':gender,'collection':collection,'component':PROPS.get(component,COMPONENTS.index(component)if component in COMPONENTS else 0),'prop':component in PROPS,'drawable':int(info['number']),'textures':max(1,len(textures)),'metadata':item.get('metadata',{})})
 for entry in catalog:
  if moved_slots and entry['id'] in moved_slots:entry['drawable']=moved_slots[entry['id']]
 byid={i['id']:i for i in catalog if i.get('id')};outfits=[]
 for entry in catalog:
  for key in ('requiredItems','variantItems'):
   for identity in entry.get('metadata',{}).get(key,[]):
    if identity not in byid:raise ValueError(entry['name']+' links to a garment that is missing from this build. Update its Wear together settings.')
    if byid[identity]['gender']!=entry['gender']:raise ValueError('Linked clothing must use the same character gender')
 for outfit in project.get('outfits',[]):
  outfit_items=[]
  for choice in outfit['items']:
   if (items_by_id.get(choice['id']) or {}).get('reserveDrawable') and project.get('buildSettings',{}).get('mode')!='replace-original':continue
   if choice['id']not in byid:raise ValueError('Outfit '+outfit['name']+' refers to clothing that is not in this native build')
   entry=copy.deepcopy(byid[choice['id']]);item=items_by_id[choice['id']];variants=n.ordered_texture_variations(item,texture_index[texture_key(item['sourceName'],item.get('sourceResource'))]);entry['texture']=next((i for i,a in enumerate(variants)if a['id']==choice.get('variation')),0);outfit_items.append(entry)
  outfits.append({'name':outfit['name'],'gender':outfit['gender'],'items':outfit_items})
 return catalog,outfits
