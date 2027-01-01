"""Resolve native render expressions through explicit collection metadata links."""
from pathlib import Path
from functools import lru_cache
import math,xml.etree.ElementTree as ET
import native_assets as native

@lru_cache(maxsize=512)
def _document(filename,size,modified):
 # Cache small selectors, not whole shop/outfit XML trees.
 with Path(filename).open('rb')as stream:
  parser=ET.iterparse(stream,events=('start','end'));_,first=next(parser)
  if first.tag=='ShopPedApparel':
   fields={};depth=1;keys=('pedName','fullDlcName','creatureMetaData')
   for event,node in parser:
    if event=='start':depth+=1;continue
    if depth==2 and node.tag in keys:fields[node.tag]=(node.text or'').strip().casefold()
    depth-=1;node.clear()
    if all(key in fields for key in keys):break
   return ('shop',*(fields.get(key,'')for key in keys))
 root=ET.parse(filename).getroot()
 if root.tag=='CPedVariationInfo':
  lifts={}
  for item in root.findall('compInfos/Item'):
   try:
    if int(item.find('pedXml_compIdx').get('value'),0)!=6:continue
    index=int(item.find('pedXml_drawblIdx').get('value'),0);amount=float(item.findtext('pedXml_expressionMods','').split()[4])
    if math.isfinite(amount)and 0<=amount<=5:lifts[index]=amount*.1
   except (AttributeError,IndexError,TypeError,ValueError):continue
  return ('variation',lifts)
 if root.tag!='CCreatureMetaData':return ('other',)
 drawables=set()
 for item in root.findall('pedCompExpressions/Item'):
  try:
   number=lambda key:int(item.find(key).get('value'),0)
   bindings=zip(*[[int(value,0)for value in item.findtext(key,'').split()]for key in ('tracks','ids','types','components')])
   drawable=number('pedCompVarIndex')
   if number('pedCompID')==6 and 0<=drawable<256 and number('pedCompExpressionIndex')==4 and(33,28462,2,1)in bindings:drawables.add(drawable)
  except (AttributeError,TypeError,ValueError):continue
 return ('creature',frozenset(drawables))

def _read(record,asset_path,cache):
 source=Path(asset_path(record['id']))
 limit=2 if record['name'].lower().endswith('.ymt')else 32
 if source.stat().st_size>limit*1024*1024:raise ValueError('Expression metadata is too large')
 if record['name'].lower().endswith('.ymt'):
  folder=Path(cache)/record['id'];target=folder/'metadata.ymt';xml=folder/'metadata.ymt.xml'
  with native.cache_lock(folder):
   if not xml.is_file():
    folder.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes());native.bridge('decode',target,folder)
  source=xml
 stat=source.stat();return _document(str(source),stat.st_size,stat.st_mtime_ns)

def resolve(source_name,gender,resource,records,asset_path,cache):
 """Only apply an expression selected by the model's own ShopPedApparel link."""
 info=native.clothing_info(source_name)
 if info['component']!='feet':return {}
 ped='mp_'+('f'if gender=='female'else'm')+'_freemode_01'
 prefix=info['prefix'].removesuffix('^').casefold()
 candidates=[r for r in records if r.get('resourceName')==resource and r['name'].lower().endswith(('.meta','.ymt'))]
 links=[]
 for record in candidates:
  if not record['name'].lower().endswith('.meta'):continue
  try:profile=_read(record,asset_path,cache)
  except (OSError,ET.ParseError,ValueError):continue
  if profile[0]!='shop'or profile[1]!=ped:continue
  collection=profile[2]
  if not collection:continue
  if not collection.startswith(ped):collection=ped+'_'+collection
  if prefix and prefix!=collection:continue
  creature=profile[3]
  if creature:links.append((collection,creature))
 if not prefix and len({collection for collection,_ in links})!=1:return {}
 names={Path(r['name']).stem.casefold():r for r in candidates if r['name'].lower().endswith('.ymt')}
 for collection,creature in links:
  record=names.get(creature)
  if not record:continue
  try:profile=_read(record,asset_path,cache)
  except (OSError,ET.ParseError,ValueError):continue
  if profile[0]=='creature'and int(info['number'])in profile[1]:
   lift=.1;variation=names.get(collection)
   if variation:
    try:
     values=_read(variation,asset_path,cache)
     if values[0]=='variation':lift=values[1].get(int(info['number']),0)
    except (OSError,ET.ParseError,ValueError):return {}
   return {'heelOffset':lift,'heelExpression':4}
 return {}

def metadata(item,records,asset_path,cache):
 """Retain an explicitly edited setting, otherwise preserve source shoe behavior."""
 result=dict(item.get('metadata')or{})
 if item.get('component')!='feet'or'heelHeight'in result:return result
 lift=item.get('nativeHeelOffset',0)
 if not isinstance(lift,(int,float))or not math.isfinite(lift):lift=0
 if not item.get('stockEntry')or lift<=0:
  profile=resolve(item.get('sourceName',''),item.get('gender','male'),item.get('sourceResource'),records,asset_path,cache)
  lift=profile.get('heelOffset',0)
 if lift>0:result['heelHeight']=round(lift*100,6)
 return result
