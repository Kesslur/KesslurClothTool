import work_progress
"""Generate ordinary freemode addon clothing collections from local native inputs."""
from pathlib import Path
from collections import defaultdict
import copy,hashlib,json,re,tempfile,xml.etree.ElementTree as ET
import native_assets as native
COMPONENTS=['head','berd','hair','uppr','lowr','hand','feet','teef','accs','task','decl','jbib']
PROPS={'p_head':0,'p_eyes':1,'p_ears':2,'p_lwrist':6,'p_rwrist':7}
ANCHORS={0:'ANCHOR_HEAD',1:'ANCHOR_EYES',2:'ANCHOR_EARS',6:'ANCHOR_LEFT_WRIST',7:'ANCHOR_RIGHT_WRIST'}
TEXTURE_RACES={'uni':0,'whi':1,'bla':2,'chi':3,'lat':4,'ara':5,'kor':8,'pak':10}

def value(node,name,content):return ET.SubElement(node,name,{'value':str(content)})
def text(node,name,content=''):
 child=ET.SubElement(node,name);child.text=str(content)if content!=''else None;return child

def metadata(collection,entries):
 root=ET.Element('CPedVariationInfo',{'name':collection})
 for field,state in [('bHasTexVariations','true'),('bHasDrawblVariations','true'),('bHasLowLODs','false'),('bIsSuperLOD','false')]:value(root,field,state)
 groups=defaultdict(list)
 for entry in entries:
  if not entry.get('prop'):groups[entry['component']].append(entry)
 available=[255]*12
 for position,component in enumerate(sorted(groups)):available[component]=position
 text(root,'availComp',' '.join(map(str,available)));components=ET.SubElement(root,'aComponentData3',{'itemType':'CPVComponentData'});infos=ET.Element('compInfos',{'itemType':'CComponentInfo'})
 for component,items in sorted(groups.items()):
  node=ET.SubElement(components,'Item');value(node,'numAvailTex',sum(item['textures']for item in items)%256);drawables=ET.SubElement(node,'aDrawblData3',{'itemType':'CPVDrawblData'})
  for item in items:
   mask=int(item.get('propMask',1))
   if item.get('suffix')in('u','r','m'):mask=(mask&~0x30)|({'u':0,'r':1,'m':2}[item['suffix']]<<4)
   draw=ET.SubElement(drawables,'Item');value(draw,'propMask',mask);value(draw,'numAlternatives',0);textures=ET.SubElement(draw,'aTexData',{'itemType':'CPVTextureData'})
   races=item.get('textureRaces',[])
   for index in range(item['textures']):
    race=races[index]if index<len(races)else'whi'if item.get('suffix')=='r'else'uni'
    tex=ET.SubElement(textures,'Item');value(tex,'texId',TEXTURE_RACES.get(race,1 if item.get('suffix')=='r'else 0));value(tex,'distribution',255)
   cloth=ET.SubElement(draw,'clothData');value(cloth,'ownsCloth','true'if item.get('cloth')else'false')
   meta=dict(item.get('metadata',{}));mods=list(meta.get('expressionMods',[0]*5));mods[4]=float(meta.get('heelHeight',0))*.1 if meta.get('heelHeight')else mods[4];meta['expressionMods']=mods;info=ET.SubElement(infos,'Item');text(info,'pedXml_audioID',meta.get('audio','none'));text(info,'pedXml_audioID2',meta.get('audio2','none'));text(info,'pedXml_expressionMods',' '.join(map(str,meta.get('expressionMods',[0]*5))));value(info,'flags',int(meta.get('flags',0)));text(info,'inclusions',str(meta.get('inclusions',0)));text(info,'exclusions',str(meta.get('exclusions',0)));text(info,'pedXml_vfxComps','PV_COMP_'+COMPONENTS[component].upper());value(info,'pedXml_flags',int(meta.get('behaviorFlags',0)));value(info,'pedXml_compIdx',component);value(info,'pedXml_drawblIdx',item['drawable'])
 ET.SubElement(root,'aSelectionSets',{'itemType':'CPedSelectionSet'});root.append(infos);props=ET.SubElement(root,'propInfo');prop_entries=[e for e in entries if e.get('prop')];value(props,'numAvailProps',len(prop_entries));data=ET.SubElement(props,'aPropMetaData',{'itemType':'CPedPropMetaData'});anchors=ET.SubElement(props,'aAnchors',{'itemType':'CAnchorProps'});counts=defaultdict(list)
 for item in prop_entries:
  meta=dict(item.get('metadata',{}));mods=list(meta.get('expressionMods',[0]*5));mods[0]=-float(meta.get('haircut',0)) if meta.get('haircut')else mods[0];meta['expressionMods']=mods;node=ET.SubElement(data,'Item');text(node,'audioId',meta.get('audio','none'));text(node,'expressionMods',' '.join(map(str,meta.get('expressionMods',[0]*5))));textures=ET.SubElement(node,'texData',{'itemType':'CPedPropTexData'})
  for ti in range(item['textures']):
   tex=ET.SubElement(textures,'Item');text(tex,'inclusions','0');text(tex,'exclusions','0')
   for key,v in [('texId',ti),('inclusionId',0),('exclusionId',0),('distribution',255)]:value(tex,key,v)
  text(node,'renderFlags',str(meta.get('renderFlags',0)))
  for key,v in [('propFlags',meta.get('propFlags',0)),('flags',meta.get('flags',0)),('anchorId',item['component']),('propId',item['drawable']),('stickyness',1)]:value(node,key,v)
  counts[item['component']].append(item['textures'])
 for anchor,values in sorted(counts.items()):node=ET.SubElement(anchors,'Item');text(node,'props',' '.join(map(str,values)));text(node,'anchor',ANCHORS[anchor])
 text(root,'dlcName',collection);return root

def build_replacements(project,items,asset_path,bake,cache):
 """Replace existing source slots without inventing new registration metadata."""
 from pack_tools import classify,replacement_name
 cache=Path(cache);cache.mkdir(parents=True,exist_ok=True);resource='clothroom_replacements';files={};report=[];dependencies=set();assets=project['assets']
 targets=set()
 for item in items:
  if item.get('splitFrom'):
   raise ValueError('Split garments use new slots. Build '+item['name']+' as addon clothing.')
  identity=item.get('nativeTarget')or item['nativeSource'];name=item.get('targetName')or item['sourceName'];scope=item.get('targetResource')if item.get('nativeTarget')else item.get('sourceResource');target=next((a for a in assets if a['id']==identity and a['name']==name and a.get('resourceName')==scope),None)
  if not target or not name.lower().endswith('.ydd'):raise ValueError('This mesh has no native source slot to replace: '+item['name']+'. Build it as addon clothing.')
  info=native.clothing_info(name)
  if item.get('component')and item['component']!=info['component']:raise ValueError('A recategorised garment needs addon registration: '+item['name'])
  meta=item.get('metadata',{})
  if any(meta.get(k)for k in ('heelHeight','haircut','behaviorFlags','flags','propFlags')):raise ValueError('Changed game behavior needs addon metadata: '+item['name'])
  source=next(a for a in assets if a['id']==item['nativeSource']and a['name']==item['sourceName']and a.get('resourceName')==item.get('sourceResource'));old=native.companion_textures(name,[a for a in assets if a.get('resourceName')==scope],True);new=native.companion_textures(source['name'],[a for a in assets if a.get('resourceName')==source.get('resourceName')],True)
  new=native.ordered_texture_variations(item,new)
  if len(new)>len(old):raise ValueError('The new colour count exceeds its original slot. Build '+item['name']+' as addon clothing.')
  gender=item.get('gender')or project.get('gender','male');original_gender=classify({'name':name})['gender']
  if original_gender and gender!=original_gender:raise ValueError('A replacement must use the original slot’s gender: '+item['name'])
  filename=replacement_name(name,gender);prefix=filename.rsplit('^',1)[0]+'^';key=resource+'/stream/'+filename
  if key.casefold() in targets:raise ValueError('Two garments replace the same slot: '+filename)
  targets.add(key.casefold());model,textures=bake(item,project)
  files[key]=model
  for index,new_texture in enumerate(new):
   original=old[index];output=prefix+original['name'].split('^')[-1];files[resource+'/stream/'+output]=textures.get((new_texture['id'],new_texture['name']))or asset_path(new_texture['id']).read_bytes()
  if item.get('clothSource'):files[resource+'/stream/'+filename.removesuffix('.ydd')+'.yld']=asset_path(item['clothSource']).read_bytes()
  if target.get('resourcePath'):dependencies.add(re.sub(r'[^a-zA-Z0-9_. ^-]','_',str(scope)).replace(' ','_'))
  report.append({'item':item['name'],'target':filename,'colours':len(new),'note':'The target collection and drawable must already exist on the intended client/server.'})
 files[resource+'/fxmanifest.lua']=("fx_version 'cerulean'\ngame 'gta5'\n"+''.join("dependency '"+name+"'\n"for name in sorted(dependencies))).encode();files[resource+'/replacement-plan.json']=json.dumps(report,indent=2).encode();return files,[resource]

def collection_slots(project,items,*,allow_unassigned=False):
 assets=project['assets'];byid={a['id']:a for a in assets};staged=defaultdict(list)
 sources={}
 for asset in assets:
  key=(asset['id'],asset.get('resourceName'))
  sources.setdefault((*key,None),asset)
  sources.setdefault((*key,asset['name']),asset)
 from pack_tools import item_order
 for item in sorted(items,key=item_order):
  source=sources.get((item['nativeSource'],item.get('sourceResource'),item.get('sourceName') or None)) or byid[item['nativeSource']];short=source['name'].split('^')[-1];match=re.match(r'([a-z]+)_(\d{3,4})_([urm])',short,re.I)
  component=item.get('component') or native.clothing_info(source['name'])['component']
  if component not in COMPONENTS and component not in PROPS:
   if allow_unassigned:continue
   raise ValueError('Choose a GTA category for '+item['name']+' before exporting.')
  if project.get('customPed')and item.get('gender')and item['gender']!=project['customPed'].get('gender','male'):raise ValueError('A custom ped project can only build clothing assigned to its fitting gender')
  gender=item.get('gender')or('female'if'mp_f_freemode'in source['name']else'male'if'mp_m_freemode'in source['name']else project.get('gender','male'));ci=PROPS[component]+100 if component in PROPS else COMPONENTS.index(component)
  staged[gender].append((ci,component,item,source,match.group(3).lower()if match else'u'))
 safe=re.sub('[^a-z0-9_]','_',project.get('name','clothing').lower())[:20].strip('_')or'clothing';base='clothroom_'+safe
 existing={str(a.get('resourceName','')).lower()for a in assets}
 from pack_footwear import RUNTIME, integrated_pants
 if base==RUNTIME and any(integrated_pants(item) for item in items):existing.add(RUNTIME)
 # Plan component and prop limits independently for each gender.
 batches=defaultdict(list)
 settings=project.get('buildSettings',{})
 cap=max(1,min(255,int(settings.get('drawablesPerType',128))))
 component_cap=cap if settings.get('liftedDrawableSync') and settings.get('edition','legacy')=='legacy' else min(cap,128)
 for gender,entries in staged.items():
  current=defaultdict(int);counts=defaultdict(int);prop_totals=defaultdict(int)
  for entry in sorted(entries,key=lambda row:row[2].get('order',0)):
   kind=entry[0];batch=current[kind]
   limit=min(cap,128) if kind>=100 else component_cap
   while counts[batch,kind]>=limit or (kind>=100 and prop_totals[batch]>=255):
    batch+=1
   current[kind]=batch;counts[batch,kind]+=1
   if kind>=100:prop_totals[batch]+=1
   batches[batch].append((gender,entry))
 suffixes={batch:'_'+str(batch+1)if batch else'' for batch in batches}
 while any(base+suffix in existing for suffix in suffixes.values()):
  base+='_new'
 for batch,entries in sorted(batches.items()):
  collection=base+suffixes[batch]
  indices=defaultdict(int)
  slots=[]
  for gender,(ci,component,item,source,suffix) in entries:
   index=indices[(gender,ci)];indices[(gender,ci)]+=1
   slots.append((gender,ci,component,item,source,suffix,index))
  yield collection,slots


def build_collections(project,items,asset_path,bake,cache):
 from merge_metadata import MergeMetadata
 cache=Path(cache);cache.mkdir(parents=True,exist_ok=True)
 files={};catalog=[];resource_names=[];built=0
 assets=project['assets']
 texture_assets=defaultdict(list)
 for asset in assets:
  if asset['name'].lower().endswith('.ytd'):
   texture_assets[asset.get('resourceName')].append(asset)
 planned=list(collection_slots(project,items))
 imported=MergeMetadata(project,planned,asset_path,cache)
 for collection,slots in planned:
  resource=collection;resource_names.append(resource);metadata_entries=defaultdict(list);shops=[];labels={}
  for gender,ci,component,item,source,suffix,index in slots:
   work_progress.update('Compiling '+item['name'],5+90*built/max(1,len(items)),100);built+=1
   if item.get('reserveDrawable'):
    metadata_entries[gender].append({'component':ci-100 if ci>=100 else ci,'prop':ci>=100,'drawable':index,'textures':0,'metadata':{},'suffix':suffix})
    continue
   ped=project.get('customPed',{}).get('name')or'mp_'+('f'if gender=='female'else'm')+'_freemode_01';full=ped+('_p_'if ci>=100 else'_')+collection;short=f'{component}_{index:03d}'+(''if ci>=100 else'_'+suffix);folder=cache/item['id'];folder.mkdir(parents=True,exist_ok=True)
   model,patched=bake(item,project);model_path=folder/'source.ydd';model_path.write_bytes(model);native.bridge('decode',model_path,folder);tree=ET.parse(folder/'source.ydd.xml')
   for drawable in tree.getroot().findall('Item'):drawable.find('Name').text=short
   tree.write(folder/'source.ydd.xml',encoding='utf-8',xml_declaration=True);native.bridge('encode',folder/'source.ydd.xml',folder/'renamed');files[f'{resource}/stream/{full}^{short}.ydd']=(folder/'renamed'/'source.ydd').read_bytes()
   cloth_id=item.get('clothSource')
   if cloth_id:
    physics=folder/'linked.yld';physics.write_bytes(asset_path(cloth_id).read_bytes());native.bridge('decode',physics,folder);cloth=ET.parse(folder/'linked.yld.xml');entries_=cloth.getroot().findall('Item');old_short=Path(source['name']).stem.split('^')[-1];expected='hash_'+format(native.joaat(old_short),'08X');chosen=next((e for e in entries_ if e.findtext('Name')in(old_short,expected)),entries_[0]if len(entries_)==1 else None)
    if chosen is None:raise ValueError('No matching cloth entry in the linked YLD for '+item['name'])
    for other_ in list(cloth.getroot()):
     if other_ is not chosen:cloth.getroot().remove(other_)
    chosen.find('Name').text=short;cloth.write(folder/'linked.yld.xml',encoding='utf-8',xml_declaration=True);native.bridge('encode',folder/'linked.yld.xml',folder/'physics');files[f'{resource}/stream/{full}^{short}.yld']=(folder/'physics/linked.yld').read_bytes()
   pattern=source['name'].split('^')[-1];old_number=native.clothing_info(source['name'])['number'];prefix=source['name'].split('^')[0]+'^'if'^'in source['name']else''
   disabled=set(item.get('disabledVariations',[]))
   textures=sorted((a for a in texture_assets[source.get('resourceName')] if a['id'] not in disabled and a['name'].casefold().startswith((prefix+component+'_diff_'+old_number+'_').casefold())and a['name'].lower().endswith('.ytd')),key=lambda a:a['name'])
   if not textures:
    textures=[a for a in native.companion_textures(source['name'],texture_assets[source.get('resourceName')],True) if a['id'] not in disabled]
   textures=native.ordered_texture_variations(item,textures)
   if len(textures)>26:raise ValueError('A drawable supports at most 26 texture variations: '+item['name'])
   if not textures:
    diffuse=next((node.text for node in tree.getroot().findall(".//ShaderGroup/Shaders/Item/Parameters/Item[@name='DiffuseSampler']/Name")
                  if node.text and not native.is_garment_design(node.text) and not native.is_garment_cuff(node.text)),None)
    embedded=next((node for node in tree.getroot().findall('.//ShaderGroup/TextureDictionary/Item')if node.findtext('Name')==diffuse),None)
    if embedded is None:raise ValueError('No texture variation was found for '+item['name']+'. Import its YTD files too.')
    # Empty variation dictionaries are valid only for a fully embedded diffuse.
    dictionary=ET.Element('TextureDictionary');ET.ElementTree(dictionary).write(folder/'empty.ytd.xml',encoding='utf-8',xml_declaration=True);native.bridge('encode',folder/'empty.ytd.xml',folder/'empty');textures=[{'id':None,'name':'empty.ytd','data':(folder/'empty'/'empty.ytd').read_bytes()}]
   texture_races=[]
   for ti,texture in enumerate(textures):
    tail=texture['name'].split('^')[-1];race=tail.rsplit('_',1)[-1].lower().removesuffix('.ytd');race=race if race in TEXTURE_RACES else'whi'if suffix=='r'else'uni';texture_races.append(race);newname=f'{component}_diff_{index:03d}_{chr(97+ti)}_{race}.ytd';data=patched.get((texture['id'],texture['name']))or texture.get('data')or asset_path(texture['id']).read_bytes();files[f'{resource}/stream/{full}^{newname}']=data
   import render_expressions
   item_meta=render_expressions.metadata(item|{'component':component,'gender':gender,'sourceName':source['name'],'sourceResource':source.get('resourceName')},assets,asset_path,cache/'expressions')
   metadata_entries[gender].append({'component':ci-100 if ci>=100 else ci,'prop':ci>=100,'drawable':index,'textures':len(textures),'metadata':item_meta,'suffix':suffix,'textureRaces':texture_races,'name':item['name'],'cloth':bool(item.get('clothSource'))});catalog.append({'id':item['id'],'name':item['name'],'gender':gender,'collection':collection,'component':ci-100 if ci>=100 else ci,'prop':ci>=100,'drawable':index,'textures':len(textures),'resource':resource,'metadata':item_meta})
  for gender,records in metadata_entries.items():
   ped=project.get('customPed',{}).get('name')or'mp_'+('f'if gender=='female'else'm')+'_freemode_01';full=ped+'_'+collection;folder=cache/(collection+'_'+gender);folder.mkdir(exist_ok=True);xml=folder/(full+'.ymt.xml');ET.ElementTree(metadata(collection,records)).write(xml,encoding='utf-8',xml_declaration=True);native.bridge('encode',xml,folder/'compiled');files[f'{resource}/stream/{full}.ymt']=(folder/'compiled'/(full+'.ymt')).read_bytes()
   creature_name='mp_creaturemetadata_'+gender[0]+'_'+collection;creature=ET.Element('CCreatureMetaData');comp=ET.SubElement(creature,'pedCompExpressions');prop=ET.SubElement(creature,'pedPropExpressions')
   for entry in records:
    meta=entry.get('metadata',{});is_hat=entry.get('prop')and entry['component']==0 and meta.get('haircut');is_heel=not entry.get('prop')and entry['component']==6 and meta.get('heelHeight')
    if not(is_hat or is_heel):continue
    target=prop if is_hat else comp;kind='pedProp'if is_hat else'pedComp'
    if is_hat and not len(prop):
     wildcard=ET.SubElement(prop,'Item')
     for key,value_ in [('pedPropID','0x0'),('pedPropVarIndex','0xFFFFFFFF'),('pedPropExpressionIndex','0xFFFFFFFF')]:value(wildcard,key,value_)
     for key,typ,value_ in [('tracks','char_array',33),('ids','short_array',13201),('types','char_array',2),('components','char_array',1)]:text(wildcard,key,value_).set('content',typ)
    expression=ET.SubElement(target,'Item')
    for key,value_ in [(kind+'ID',hex(entry['component'])),(kind+'VarIndex',hex(entry['drawable'])),(kind+'ExpressionIndex','0x0'if is_hat else'0x4')]:value(expression,key,value_)
    for key,typ,value_ in [('tracks','char_array',33),('ids','short_array',13201 if is_hat else 28462),('types','char_array',2),('components','char_array',1)]:text(expression,key,value_).set('content',typ)
   imported.merge_expressions(collection,gender,creature)
   if len(comp)or len(prop):
    creature_xml=folder/(creature_name+'.ymt.xml');ET.ElementTree(creature).write(creature_xml,encoding='utf-8',xml_declaration=True);native.bridge('encode-rbf',creature_xml,folder/'creature');files[f'{resource}/stream/{creature_name}.ymt']=(folder/'creature'/(creature_name+'.ymt')).read_bytes()
   else:creature_name=''
   shop=ET.Element('ShopPedApparel');text(shop,'pedName',ped);text(shop,'dlcName',collection);text(shop,'fullDlcName',full);text(shop,'eCharacter','SCR_CHAR_MULTIPLAYER_F'if gender=='female'else'SCR_CHAR_MULTIPLAYER');text(shop,'creatureMetaData',creature_name);ET.SubElement(shop,'pedOutfits');shop_components=ET.SubElement(shop,'pedComponents');shop_props=ET.SubElement(shop,'pedProps')
   for entry in records:
    for ti in range(entry['textures']):
     node=ET.SubElement(shop_props if entry.get('prop')else shop_components,'Item');meta=entry.get('metadata',{});identity=f"{collection}:{gender}:{entry.get('prop',False)}:{entry['component']}:{entry['drawable']}:{ti}";label='CR_'+hashlib.sha256(identity.encode()).hexdigest()[:12].upper();labels[label]=str(meta.get('label')or entry['name'])+(' · '+str(ti+1)if entry['textures']>1 else'');text(node,'lockHash');value(node,'cost',int(meta.get('price',0)));text(node,'textLabel',label);text(node,'uniqueNameHash',label);text(node,'eShopEnum','CLO_SHOP_NONE');value(node,'locate',-99);value(node,'scriptSaveData',0)
     for key in ('restrictionTags','forcedComponents','forcedProps','variantComponents','variantProps'):ET.SubElement(node,key)
     if entry.get('prop'):value(node,'propIndex',0);value(node,'localPropIndex',entry['drawable']);text(node,'eAnchorPoint',ANCHORS[entry['component']])
     else:value(node,'drawableIndex',0);value(node,'localDrawableIndex',entry['drawable']);text(node,'eCompType','PV_COMP_'+COMPONENTS[entry['component']].upper())
     value(node,'textureIndex',ti);value(node,'isInOutfit','false')
   shop_name=full+'_shop.meta';files[resource+'/'+shop_name]=ET.tostring(shop,encoding='utf-8',xml_declaration=True);shops.append(shop_name)
  files[resource+'/labels.json']=json.dumps(labels,ensure_ascii=False).encode('utf-8');files[resource+'/labels.lua']=b"local labels = json.decode(LoadResourceFile(GetCurrentResourceName(), 'labels.json') or '{}')\nfor key, label in pairs(labels) do AddTextEntry(key, label) end\n"
  manifest="fx_version 'cerulean'\ngame 'gta5'\nauthor 'Clothroom local build'\nclient_script 'labels.lua'\nfiles {\n  'labels.json',\n"+''.join("  '"+name+"',\n"for name in shops)+"}\n"+''.join("data_file 'SHOP_PED_APPAREL_META_FILE' '"+name+"'\n"for name in shops);files[resource+'/fxmanifest.lua']=manifest.encode()
 if resource_names:imported.write(files,resource_names[-1])
 files['clothing-catalog.json']=json.dumps(catalog,indent=2).encode();return files,resource_names
