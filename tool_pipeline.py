"""Reversible native editing operations shared by the local API."""
from pathlib import Path
from contextlib import closing
import copy,filecmp,hashlib,json,os,re,shutil,tempfile,uuid,xml.etree.ElementTree as ET
import native_assets as native
import work_progress
import native_tools
from PIL import Image
from legacy_texture_variations import recover_legacy_variation_colors

def require_colour_image(image,name):
 with image.open('rb') as stream:header=stream.read(148)
 fourcc=header[84:88]
 bc5=header.startswith(b'DDS ') and (fourcc in (b'ATI2',b'BC5U',b'BC5S') or
      fourcc==b'DX10' and int.from_bytes(header[128:132],'little') in (82,83,84))
 if native.material_map_name(name) or bc5:
  raise ValueError('Use a color texture for this slot. Material map: '+name)

def source_record(project,item):
 return next(a for a in project['assets']if a['id']==item.get('nativeSource')and(not item.get('sourceName')or a['name']==item['sourceName'])and a.get('resourceName')==item.get('sourceResource'))

def place_immutable(source,target):
 # Link on the workspace drive, with a normal copy on filesystems without links.
 # Replace the directory entry so rebuilding never writes through an old link.
 with tempfile.TemporaryDirectory(prefix='input-',dir=target.parent) as work:
  staged=Path(work)/target.name
  try:os.link(source,staged)
  except OSError:shutil.copyfile(source,staged)
  staged.replace(target)

def prepare(project,item,data,path,bake):
 if not item.get('nativeSource'):raise ValueError('These tools require native YDD clothing')
 work_progress.update('Preparing native input',0,3)
 source=source_record(project,item);textures=native.companion_textures(source['name'],[a for a in project['assets']if a.get('resourceName')==source.get('resourceName')],True)
 disabled=set(item.get('disabledVariations',[]));textures=native.ordered_texture_variations(item,[a for a in textures if a['id']not in disabled])
 state={k:v for k,v in item.items()if k not in ('thumbnail','thumbnailKey','thumbnailVersion','thumbnailError','thumbnailView','previewSurface','nativeUndo','toolReport','name')};key=hashlib.sha256(json.dumps([state,[(a['id'],a['name'])for a in textures]],sort_keys=True).encode()).hexdigest();folder=Path(data)/'native-tools'/key;folder.mkdir(parents=True,exist_ok=True)
 with native.cache_lock(folder):
  texture_inputs=[folder/'textures'/str(index)/asset['name'] for index,asset in enumerate(textures)]
  if not(folder/'input.ydd').is_file() or not(folder/'input.ydd.xml').is_file() or any(not target.is_file() for target in texture_inputs):
   model,patched=bake(item,project)
   input_model=folder/'input.ydd'
   if isinstance(model,Path):
    place_immutable(model,input_model)
    digest=source['id']
   else:
    with tempfile.TemporaryDirectory(prefix='input-',dir=folder) as work:
     staged=Path(work)/input_model.name
     staged.write_bytes(model)
     staged.replace(input_model)
    digest=hashlib.sha256(model).hexdigest()
   shared=native.decoded_model(input_model,Path(data)/'native-cache',content_digest=digest)
   for image in shared.glob('*.dds'):place_immutable(image,folder/image.name)
   place_immutable(shared/'clothing.ydd.xml',folder/'input.ydd.xml')
   for asset,target in zip(textures,texture_inputs):
    target.parent.mkdir(parents=True,exist_ok=True)
    key=(asset['id'],asset['name'])
    if key in patched:
     with tempfile.TemporaryDirectory(prefix='input-',dir=target.parent) as scratch:
      staged=Path(scratch)/target.name
      staged.write_bytes(patched[key])
      staged.replace(target)
    else:place_immutable(path(asset['id']),target)
  (folder/'manifest.json').write_text(json.dumps({'source':source,'textures':textures}),encoding='utf-8')
 return folder,source,textures

def embedded_dictionary(root):
 dictionary=ET.Element('TextureDictionary')
 by_name={}
 for node in root.findall('./Item/ShaderGroup/TextureDictionary/Item'):
  name=node.findtext('Name','').casefold()
  filename=node.findtext('FileName')
  if name in by_name:
   if filename!=by_name[name]:
    raise ValueError('Two embedded images use the same name. Rename one before creating a variation.')
   continue
  by_name[name]=filename
  dictionary.append(copy.deepcopy(node))
 return dictionary

def main_embedded_dictionary(root,component):
 # Rank primary colour samplers by the extent of the geometry they cover.
 candidates=[]
 uses_diffuse=False
 for drawable in root.findall('./Item'):
  shaders=drawable.findall('ShaderGroup/Shaders/Item')
  surface_names=native.surface_sampler_names(shaders)
  nodes={node.findtext('Name','').casefold():node for node in drawable.findall('ShaderGroup/TextureDictionary/Item')}
  models=next((rows for lod in ('High','Medium','Low','VeryLow')
               if (rows:=drawable.findall('DrawableModels'+lod+'/Item'))),[])
  for model in models:
   for geo in model.findall('Geometries/Item'):
    index=native.integer(geo,'ShaderIndex')
    if not 0<=index<len(shaders):continue
    name=shaders[index].findtext("Parameters/Item[@name='DiffuseSampler']/Name",'').casefold()
    if native.is_garment_design(name) or native.is_garment_cuff(name) or native.is_glove_body_skin(name):continue
    uses_diffuse=uses_diffuse or bool(name)
    node=nodes.get(name)
    if node is None or not node.findtext('FileName') or name in surface_names or native.material_map_name(name):continue
    if re.search(r'NORMAL|BUMP|SPECULAR|ROUGHNESS|METALLIC|OCCLUSION',node.findtext('Usage',''),re.I):continue
    low,high=geo.find('BoundingBoxMin'),geo.find('BoundingBoxMax')
    extents=sorted((float(high.get(axis,'0'))-float(low.get(axis,'0')) for axis in 'xyz'),reverse=True) if low is not None and high is not None else [0,0]
    primary=name.startswith(component.casefold()+'_diff_')
    detail=bool(re.search(r'(?:^|[_ .-])(patch|badge|decal|logo|insignia)s?(?:[_ .-]|$)',name))
    score=(not detail,primary,extents[0]*extents[1],native.integer(node,'Width')*native.integer(node,'Height'))
    candidates.append((score,node))
 dictionary=ET.Element('TextureDictionary')
 if candidates:dictionary.append(copy.deepcopy(max(candidates,key=lambda pair:pair[0])[1]))
 return dictionary,uses_diffuse

def matches_original_dictionary(root,decoded,asset,data,path):
 folder,metadata=native.decoded_texture_dictionary(path(asset['id']),Path(data)/'native-cache')
 textures=ET.parse(metadata).getroot().findall('Item')
 originals={node.findtext('Name','').casefold():Path(node.findtext('FileName')).name for node in embedded_dictionary(root)}
 if len(textures)<=1 or len(textures)!=len(originals):return False
 for node in textures:
  original=originals.get(node.findtext('Name','').casefold())
  if not original or not filecmp.cmp(decoded/original,folder/Path(node.findtext('FileName')).name,shallow=False):
   return False
 return True

def seed_texture_slots(project,ids,data,path,store_file):
 by_scope={}
 by_source={}
 for asset in project['assets']:
  scope=asset.get('resourceName')
  by_source.setdefault((asset['id'],scope),[]).append(asset)
  if asset['name'].lower().endswith('.ytd'):by_scope.setdefault(scope,[]).append(asset)
 added=[]
 removed=[]
 missing_colors=[]
 errors=[]
 candidates=[item for item in project['items'] if item['id'] in ids and item.get('nativeSource') and
  not item.get('automaticSlotMainOnly') and not item.get('disabledVariations') and
  (item.get('toolReport') or {}).get('operation')!='remove-variation']
 for index,item in enumerate(candidates):
  work_progress.update('Creating Slot A · '+item['name'],index,len(candidates))
  try:
   sources=by_source.get((item['nativeSource'],item.get('sourceResource')),())
   source=next(asset for asset in sources if not item.get('sourceName') or asset['name']==item['sourceName'])
   scoped=by_scope.setdefault(source.get('resourceName'),[])
   companions=native.companion_textures(source['name'],scoped,True)
   previous=None
   if companions:
    if len(companions)!=1 or not item.get('pskSlotAInitialized'):continue
    previous=companions[0]
    if sum(a['id']==previous['id'] for a in scoped)!=1:continue
   elif item.get('pskSlotAInitialized'):
    continue
   info=native.clothing_info(source['name'])
   stem=Path(source['name']).stem
   canonical=re.match(r'^(p_head|p_eyes|p_ears|p_lwrist|p_rwrist|[a-z]+)_\d{3,4}',stem.split('^')[-1],re.I)
   name=(info['prefix']+info['component']+'_diff_'+info['number']+'_a_uni' if canonical else stem)+'.ytd'
   decoded=native.decoded_model(path(source['id']),Path(data)/'native-cache',content_digest=source['id'])
   root=ET.parse(decoded/'clothing.ydd.xml').getroot()
   if previous and not matches_original_dictionary(root,decoded,previous,data,path):continue
   dictionary,uses_diffuse=main_embedded_dictionary(root,info['component'])
   if not len(dictionary):
    if previous:
     surface_names=native.surface_sampler_names(root.findall('.//ShaderGroup/Shaders/Item'))
     embedded=root.findall('.//ShaderGroup/TextureDictionary/Item')
     if embedded and all(node.findtext('Name','').casefold() in surface_names or
                        native.material_map_name(node.findtext('Name','')) for node in embedded):
      removed.append({'item':item['id'],'variation':previous['id']})
      previous=None
    if uses_diffuse and previous is None and not item.get('texture'):
     missing_colors.append(item['id'])
    continue
   compiled=decoded/'slot-a-v3.ytd'
   with native.cache_lock(compiled):
    if not compiled.is_file():
     with tempfile.TemporaryDirectory(prefix='texture-slot-',dir=data) as scratch:
      work=Path(scratch)
      for texture_index,node in enumerate(dictionary):
       original=decoded/Path(node.findtext('FileName','')).name
       filename=f'texture_{texture_index}.dds'
       place_immutable(original,work/filename)
       node.find('FileName').text=filename
      xml=work/(compiled.name+'.xml')
      ET.ElementTree(dictionary).write(xml,encoding='utf-8',xml_declaration=True)
      native.compile_texture_dictionary(xml,work/'compiled')
      place_immutable(work/'compiled'/compiled.name,compiled)
   record=store_file(name,compiled)
   record['resourceName']=source.get('resourceName')
   if previous:scoped.remove(previous)
   scoped.append(record)
   added.append({'item':item['id'],'asset':record,'replaces':previous['id'] if previous else None})
  except (ValueError,OSError,StopIteration,ET.ParseError) as error:
   errors.append(item['name']+': '+str(error))
 return {'added':added,'removed':removed,'missingColors':missing_colors,'errors':errors}

def decode_variants(folder,textures):
 variants=[]
 for index,a in enumerate(textures):
  work_progress.update('Decoding texture variations',index,len(textures))
  target=folder/'textures'/str(index);xml=target/(a['name']+'.xml')
  with native.cache_lock(target):
   if not xml.is_file():native.bridge('decode',target/a['name'],target)
  variants.append({'id':a['id'],'name':a['name'],'folder':target,'xml':xml,'path':target/a['name']})
 if not variants:
  # Fully embedded models get a first external variation from their dictionary.
  root=ET.parse(folder/'input.ydd.xml').getroot();dictionary=root.find('.//ShaderGroup/TextureDictionary')
  if dictionary is None or not len(dictionary):raise ValueError('Import a diffuse YTD before using texture tools')
  variants=[{'id':None,'name':'embedded.ytd','folder':folder,'xml':None,'path':None}]
 return variants

def repair_variants(folder,textures,data,max_size,path,store_file,findings_only=False,force=False,texture_targets=None):
 from pack_review import cached_texture_metadata
 from texture_tools import dimension_problem,needs_review_repair
 for index,asset in enumerate(textures):
  work_progress.update(f'Preparing texture variation {index+1}/{len(textures)}',index,len(textures))
  source=folder/'textures'/str(index)/asset['name']
  with source.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
  variant={'id':asset['id'],'name':asset['name'],'path':source}
  records=cached_texture_metadata(data,digest)
  if records:
   reasons=[dimension_problem(row['width'],row['height'],max_size) if not force and min(row['width'],row['height'])>0 else None for row in records]
   eligible=[(row,reason) for row,reason in zip(records,reasons) if not findings_only or needs_review_repair(row['width'],row['height'],row['mips'],max_size)]
   if all(reason for _,reason in eligible):
    yield {**variant,'repaired':{'record':None,'processed':0,'preserved':[{'name':row['name'],'reason':reason}for row,reason in eligible]}}
    continue
  cache=Path(data)/'native-cache'/'texture-repairs-v2'/f"{digest}-{max_size}{'-review' if findings_only else ''}{'-force-v5' if force else ''}.json"
  if texture_targets is not None:
   scope=hashlib.sha256(json.dumps(texture_targets,sort_keys=True).encode()).hexdigest()
   cache=cache.with_name(cache.stem+'-'+scope+cache.suffix)
  with native.cache_lock(cache):
   cached=json.loads(cache.read_text('utf-8')) if cache.is_file() else None
   if cached:
    record=cached['record']
    try:available=record is None or path(record['id']).is_file()
    except (OSError,ValueError):available=False
    if available:
     work_progress.update(f'Reusing repaired variation {index+1}/{len(textures)}',index,len(textures))
     yield {**variant,'repaired':cached}
     continue
   def save_repair(output,processed,preserved):
    record=store_file(asset['name'],output) if processed else None
    result={'record':record,'processed':processed,'preserved':preserved}
    cache.parent.mkdir(parents=True,exist_ok=True)
    temporary=cache.with_suffix('.tmp')
    temporary.write_text(json.dumps(result),encoding='utf-8')
    temporary.replace(cache)
    return record
   # A single worker decodes and compresses each distinct dictionary.
   with tempfile.TemporaryDirectory(prefix='decode-',dir=folder) as scratch:
    decoded=Path(scratch)
    try:native.bridge('decode',source,decoded)
    except ValueError as error:
     if not force:raise
     yield {**variant,'preserved':[{'name':asset['name'],'reason':str(error)}]}
     continue
    yield {**variant,'folder':decoded,'xml':decoded/(source.name+'.xml'),'saveRepair':save_repair}

def finish(project,item,source,model,textures,store_file,report,force_new=False):
 scope='edit:'+uuid.uuid4().hex;records=[]
 record={**model,'name':source['name']} if isinstance(model,dict) else store_file(source['name'],Path(model))
 record['resourceName']=scope;records.append(record)
 mapping={}
 for texture in textures:
  cached=texture.get('record')
  a={**cached,'name':texture['name']} if cached else store_file(texture['name'],Path(texture['path']))
  a['resourceName']=scope;records.append(a);mapping[texture.get('oldId',texture.get('id'))]=a['id']
 original_textures=native.companion_textures(source['name'],[a for a in project['assets']if a.get('resourceName')==source.get('resourceName')],True)
 report['changed']=record['id']!=source['id']or sorted(a['id']for a in records[1:])!=sorted(a['id']for a in original_textures if a['id']not in item.get('disabledVariations',[]))
 result=copy.deepcopy(item);undo=copy.deepcopy(item);undo.pop('nativeUndo',None)
 result.update(nativeUndo=undo,model=record['id'],nativeSource=record['id'],sourceName=record['name'],sourceResource=scope,isResourceItem=False,nativeRevision=uuid.uuid4().hex,
  nativeTarget=item.get('nativeTarget')or item['nativeSource'],targetName=item.get('targetName')or item.get('sourceName')or source['name'],targetResource=item.get('targetResource',item.get('sourceResource')),targetIsResource=item.get('targetIsResource',item.get('isResourceItem',False)),
  fit={'position':[0,0,0],'rotation':[0,0,0],'scale':[1,1,1]},meshEdits=None,texture=None,colour='#ffffff',textureVariations={},forceNew=force_new or item.get('forceNew',False),toolReport=report)
 if report.get('operation')=='remove-variation':
  result['pskSlotAInitialized']=True
 if item.get('textureSlotOrder') and report.get('operation') in ('add-variation','remove-variation','replace-variation'):
  result['textureSlotOrder']=[a['name'] for a in records[1:]]
 result['nativeTextureSource']=mapping.get(item.get('nativeTextureSource'))or(next((a['id']for a in records[1:]),None))
 for key in ('thumbnail','thumbnailKey','disabledVariations'):result.pop(key,None)
 return {'item':result,'assets':records,'report':report}

def atlas_report(layout):
 report_keys = ('size', 'width', 'height', 'padding', 'coverage', 'texelScale', 'referencedIslands', 'sharedIslands', 'sourceSizes')
 cell_keys = ('rect', 'bounds', 'maps', 'sourcePixels')
 report = {key: layout[key] for key in report_keys if key in layout}
 report['cells'] = [{key: cell[key] for key in cell_keys if key in cell} for cell in layout['cells']]
 return report

def remap_atlas(project, item, source, textures, folder, body, store_file):
 variants = decode_variants(folder, textures)
 active = item.get('nativeTextureSource')
 slot = item.get('nativeTextureSlot')
 if type(slot) is not int or not 0 <= slot < len(variants) or variants[slot]['id'] != active:
  slot = next((i for i, variant in enumerate(variants) if variant['id'] == active), 0)
 layout = native_tools.atlas_layout(folder/'input.ydd.xml', body.get('size', 2048), body.get('padding', 8), variants)
 if variants[0]['name'] == 'embedded.ytd':
  info = native.clothing_info(source['name'])
  variants[0]['name'] = f"{info['prefix']}{info['component']}_diff_{info['number']}_a_uni.ytd"
 input_model = folder/'input.ydd'
 input_bytes = input_model.stat().st_size + sum(variant['path'].stat().st_size for variant in variants if variant['path'])
 with tempfile.TemporaryDirectory(prefix='atlas-', dir=folder) as scratch:
  work = Path(scratch)
  output = work/'result.ydd.xml'
  transformed = native_tools.atlas(folder/'input.ydd.xml', output, layout, variants, work, preview_index=slot)
  compiled = work/'compiled'
  work_progress.update('Compiling remapped model', 0, 1)
  # The native encoder restores any unchanged embedded textures from the input YDD.
  native.bridge('encode', output, compiled, original_model=input_model)
  model = compiled/'result.ydd'
  output_bytes = model.stat().st_size + sum(texture['path'].stat().st_size for texture in transformed)
  preview = store_file('atlas-preview.png', work/'atlas-preview.png')
  report = {'operation': 'atlas', 'layout': atlas_report(layout), 'variants': len(transformed),
            'preview': preview['id'], 'previewSlot': slot, 'inputBytes': input_bytes, 'outputBytes': output_bytes}
  result = finish(project, item, source, model, transformed, store_file, report)
 result['item'].update(nativeTextureSlot=slot, nativeTextureSource=result['assets'][slot+1]['id'])
 result['assets'].append(preview)
 return result

def optimize_geometry(folder,body,data,path,store_file,name):
 input_model=folder/'input.ydd'
 with input_model.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
 generate=bool(body.get('generateLods'))
 force=body.get('force') is True
 key=hashlib.sha256(json.dumps([digest,generate,force,body['plans']],sort_keys=True,separators=(',',':')).encode()).hexdigest()
 cache=Path(data)/'native-cache'/'geometry-repairs-v3'/(key+'.json')
 with native.cache_lock(cache):
  try:
   saved=json.loads(cache.read_text('utf-8'))
   if {'before','after','model'}<=saved.keys() and path(saved['model']['id']).is_file():
    work_progress.update('Reusing optimized model',2,3)
    return saved
  except (OSError,ValueError,KeyError,TypeError,AttributeError):pass
  with tempfile.TemporaryDirectory(prefix='geometry-',dir=folder) as scratch:
   work=Path(scratch);output=work/'result.ydd.xml'
   work_progress.update('Building optimized geometry',1,3)
   before,after=native_tools.optimize(folder/'input.ydd.xml',output,body['plans'],generate,report=True,force=force)
   for image in folder.glob('*.dds'):place_immutable(image,work/image.name)
   work_progress.update('Compiling optimized model',2,3)
   compiled=work/'compiled';native.bridge('encode',output,compiled,original_model=input_model)
   saved={'model':store_file(name,compiled/'result.ydd'),'before':before,'after':after}
  cache.parent.mkdir(parents=True,exist_ok=True)
  temporary=cache.with_suffix('.tmp');temporary.write_text(json.dumps(saved),encoding='utf-8');temporary.replace(cache)
  return saved

def garment_design_tool(project,item,body,data,path,store_file):
 import garment_design
 action=body['action']
 if not item.get('nativeSource'):raise ValueError('Embedded designs require native YDD clothing.')
 source=source_record(project,item)
 model=path(source['id'])
 decoded=native.decoded_model(model,Path(data)/'native-cache',content_digest=source['id'])
 tree=ET.parse(decoded/'clothing.ydd.xml')
 if action=='design-texture-source':
  return garment_design.describe(tree.getroot(),source,body)
 layer=garment_design.embedded_layer(tree.getroot(),body) if action in ('embedded-delete','embedded-replace') else None
 if action!='embed-design-texture' and layer is None:return None
 work_progress.update('Preparing embedded design',0,2)
 with tempfile.TemporaryDirectory(prefix='garment-design-',dir=data) as scratch:
  work=Path(scratch)
  if action=='embed-design-texture':
   report,edits=garment_design.add(tree,source,item,body,work,path)
  else:
   report={'operation':action,'textureName':layer[2].findtext('Name')}
   edits=garment_design.edit_layer(tree.getroot(),layer,item,action,body,work,path)
  output=work/'result.ydd.xml';tree.write(output,encoding='utf-8',xml_declaration=True)
  all_textures=native.companion_textures(source['name'],[a for a in project['assets'] if a.get('resourceName')==source.get('resourceName')],True)
  all_textures=native.ordered_texture_variations(item,all_textures)
  outputs=[{'name':a['name'],'record':{'id':a['id'],'size':path(a['id']).stat().st_size},'oldId':a['id']}for a in all_textures]
  work_progress.update('Compiling embedded design',1,2)
  compiled=work/'compiled';native.bridge('encode',output,compiled,original_model=model)
  result=finish(project,item,source,compiled/'result.ydd',outputs,store_file,report)
 result['report']['changed']=result['item']['nativeSource']!=source['id']
 for key in ('fit','texture','colour','textureVariations','nativeTextureSource','nativeTextureSlot','textureSlotOrder','disabledVariations'):
  if key in item:result['item'][key]=copy.deepcopy(item[key])
  else:result['item'].pop(key,None)
 result['item']['meshEdits']=edits
 return result

def run(project,item,body,data,path,store,store_file,bake):
 action=body['action']
 if action=='fix-pant-cuffs':
  import garment_split_pipeline
  garment_split_pipeline.validate_cuff_repair(project,item)
  folder,source,textures=prepare(project,item,data,path,bake)
  return garment_split_pipeline.repair_cuffs(project,item,source,textures,folder,data,path,store_file)
 if action=='split-garment':
  import garment_split_pipeline
  garment_split_pipeline.split_kind(project,item)
  folder,source,textures=prepare(project,item,data,path,bake)
  return garment_split_pipeline.split(project,item,source,textures,folder,store_file)
 if action in ('design-texture-source','embed-design-texture','embedded-delete','embedded-replace'):
  result=garment_design_tool(project,item,body,data,path,store_file)
  if result is not None:return result
 if action in ('remove-variation','replace-variation'):
  source=source_record(project,item)
  disabled=set(item.get('disabledVariations',[]))
  textures=[a for a in native.companion_textures(source['name'],[a for a in project['assets']if a.get('resourceName')==source.get('resourceName')],True)if a['id']not in disabled]
  textures=native.ordered_texture_variations(item,textures)
  requested=body['variation'];name=body.get('variationName')
  index=next((i for i,a in enumerate(textures)if a['id']==requested and(name is None or a['name']==name)),None)
  if index is None:raise ValueError('This texture variation is no longer available')
  replacing=action=='replace-variation'
  selected=item.get('nativeTextureSlot')
  if not isinstance(selected,int)or not 0<=selected<len(textures)or textures[selected]['id']!=item.get('nativeTextureSource'):
   selected=next((i for i,a in enumerate(textures)if a['id']==item.get('nativeTextureSource')),0)
  remaining=[(i,a)for i,a in enumerate(textures)if replacing or i!=index]
  outputs=[{'name':a['name'],'path':path(a['id']),'oldId':a['id']}for _,a in remaining]
  report={'operation':action,'count':len(outputs)}
  if replacing:
   target=textures[index]
   image=path(body['image'])
   require_colour_image(image,body.get('imageName') or image.name)
   with tempfile.TemporaryDirectory(prefix='replace-variation-',dir=data)as temp:
    local=Path(temp)
    _,patched=native.bake_model(path(source['id']),source['name'],local,item.get('gender')or project.get('gender','male'),
     [{**target,'path':str(path(requested))}],None,{},image)
    replaced=local/'replacement.ytd';replaced.write_bytes(patched[requested])
    outputs[index]['path']=replaced
    result=finish(project,item,source,path(source['id']),outputs,store_file,report)
  else:
   result=finish(project,item,source,path(source['id']),outputs,store_file,report,True)
  slot=(selected if replacing else min(selected-(selected>index),len(remaining)-1)) if remaining else None
  updated=result['item'];active=result['assets'][slot+1] if slot is not None else None
  if not replacing and not any(a['name']==textures[index]['name'] for _,a in remaining):
   updated.get('textureVariationNames',{}).pop(textures[index]['name'],None)
  edits=copy.deepcopy(item.get('textureVariations',{}))
  edits.pop(textures[index]['name'],None)
  if not any(a['id']==requested and i!=index for i,a in remaining):edits.pop(requested,None)
  saved=edits.get(active['name'],edits.get(active['id'],{})) if active else {}
  for key in ('fit','meshEdits'):
   if key in item:updated[key]=copy.deepcopy(item[key])
  updated.update(nativeTextureSlot=slot,nativeTextureSource=active['id'] if active else None,textureVariations=edits,
   texture=item.get('texture')if selected!=index else None if replacing else saved.get('texture'),
   colour=item.get('colour','#ffffff')if selected!=index or replacing else saved.get('colour','#ffffff'))
  return result
 if action=='inspect-visible-embedded':
  import studio_native
  source=source_record(project,item)
  folder=native.decoded_model(path(source['id']),Path(data)/'native-cache',content_digest=source['id'])
  xml=folder/'clothing.ydd.xml'
  variation=body.get('variation')
  metadata=None
  if variation and any(a['id']==variation and a['name'].lower().endswith('.ytd') for a in project['assets']):
   _,metadata=native.decoded_texture_dictionary(path(variation),Path(data)/'native-cache')
  visible=studio_native.visible_embedded_colours(xml,folder,source['name'],metadata,lod=item.get('previewLod') or 'High')
  return studio_native.inspection(xml,folder,store_file,visible)
 folder,source,textures=prepare(project,item,data,path,bake)
 if action=='inspect-textures':
  import texture_tools
  return texture_tools.inventory(folder/'input.ydd.xml',decode_variants(folder,textures))
 if action=='inspect-materials':
  import studio_native
  return studio_native.inspection(folder/'input.ydd.xml',folder,store_file)
 if action=='inspect':
  report=native_tools.mesh_report(folder/'input.ydd.xml',regenerate_lods=body.get('regenerateLods') is True,force=body.get('force') is True);report['signature']=folder.name
  if body.get('includeAtlas',True):
   try:report['atlas']=atlas_report(native_tools.atlas_layout(folder/'input.ydd.xml',body.get('size',2048),body.get('padding',8),decode_variants(folder,textures)))
   except ValueError as error:report['atlasError']=str(error)
  report['textures']=[{'id':a['id'],'name':a['name']}for a in textures];return report
 if body.get('signature')and body['signature']!=folder.name:raise ValueError('The item changed; refresh the tool preview before applying')
 if action=='texture-optimize':
  import texture_tools
  max_size=int(body.get('maxSize',texture_tools.RECOMMENDED_MAX_SIZE))
  findings_only=body.get('findingsOnly') is True
  texture_targets=body.get('textureTargets')
  force=body.get('force') is True
  with tempfile.TemporaryDirectory(prefix='repair-',dir=folder) as scratch:
   work=Path(scratch);output=work/'result.ydd.xml'
   variants=repair_variants(folder,textures,data,max_size,path,store_file,findings_only,force,texture_targets)
   with closing(variants):
    transformed,report=texture_tools.optimize(folder/'input.ydd.xml',output,variants,work,max_size,bool(body.get('removeUnused',False)),variation_count=len(textures),findings_only=findings_only,write_unchanged_model=False,force=force,texture_targets=texture_targets)
   model=folder/'input.ydd'
   if report['embeddedChanged']:
    work_progress.update('Compiling repaired model',0,1);native.bridge('encode',output,work/'compiled',original_model=model)
    model=work/'compiled/result.ydd'
   return finish(project,item,source,model,transformed,store_file,report)
 if action=='optimize':
  if item.get('clothSource'):raise ValueError('This item has linked cloth physics. Keep its original geometry and optimize textures separately.')
  optimized=optimize_geometry(folder,body,data,path,store_file,source['name'])
  return finish(project,item,source,optimized['model'],[{'name':a['name'],'path':folder/'textures'/str(i)/a['name'],'oldId':a['id']}for i,a in enumerate(textures)],store_file,{'operation':'optimize','before':optimized['before'],'after':optimized['after'],'errors':body.get('errors',[])})
 if action=='atlas':
  return remap_atlas(project,item,source,textures,folder,body,store_file)
 work=folder/uuid.uuid4().hex;work.mkdir();output=work/'result.ydd.xml';variants=None
 if action in ('auto-rig','paint-weights','fit-body'):
  import model_tools
  for image in folder.glob('*.dds'):shutil.copy2(image,work/image.name)
  ped_data=None;skeleton_xml=None
  if project.get('ped'):
   ped_file=path(project['ped'])
   if ped_file.read_bytes()[:1]==b'{':ped_data=json.loads(ped_file.read_text('utf-8'))
   if project.get('customPed',{}).get('sourceYft'):
    original=Path(data)/'ped-previews'/project['customPed']['sourceYft']/'character.yft.xml'
    if original.is_file():skeleton_xml=ET.parse(original).getroot().find('Drawable/Skeleton')
  report=model_tools.rig_or_fit(folder/'input.ydd.xml',output,body,item,project,ped_data,skeleton_xml);native.bridge('encode',output,work/'compiled')
  return finish(project,item,source,work/'compiled/result.ydd',[{'name':a['name'],'path':folder/'textures'/str(i)/a['name'],'oldId':a['id']}for i,a in enumerate(textures)],store_file,report)
 if action=='merge-models':
  other=next(i for i in project['items']if i['id']==body['other'])
  if other['id']==item['id']or other.get('gender')!=item.get('gender')or other.get('component')!=item.get('component'):raise ValueError('Choose a different garment of the same gender and category')
  second,_,second_textures=prepare(project,other,data,path,bake);combined=ET.Element('DrawableDictionary')
  for part,(origin,texs,piece)in enumerate([(folder,textures,item),(second,second_textures,other)]):
   decoded=decode_variants(origin,texs);chosen=next((v for v in decoded if v['id']==piece.get('nativeTextureSource')),decoded[0]);root=ET.parse(origin/'input.ydd.xml').getroot()
   for di,drawable in enumerate(root.findall('Item')):
    group=drawable.find('ShaderGroup');dictionary=group.find('TextureDictionary')
    if dictionary is None:dictionary=ET.SubElement(group,'TextureDictionary')
    if chosen.get('xml'):
     entries=ET.parse(chosen['xml']).getroot().findall('Item');diffuse=entries[0]if entries else None
     if diffuse is not None:
      for shader in group.findall('Shaders/Item'):
       sampler=shader.find("Parameters/Item[@name='DiffuseSampler']/Name")
       if sampler is None:continue
       embedded=copy.deepcopy(diffuse);embedded.find('Name').text=sampler.text;embedded.find('FileName').text=str(Path(chosen['folder'])/Path(diffuse.findtext('FileName')).name);dictionary.append(embedded)
    names={}
    for ti,texture in enumerate(dictionary.findall('Item')):
     old=texture.findtext('Name');new='cr_merge_'+str(part)+'_'+str(di)+'_'+str(ti);names[old]=new;texture.find('Name').text=new;image=Path(texture.findtext('FileName'))
     if not image.is_absolute():image=origin/image.name
     shutil.copy2(image,work/(new+'.dds'));texture.find('FileName').text=new+'.dds'
    for name in group.findall("Shaders/Item/Parameters/Item[@type='Texture']/Name"):
     if name.text in names:name.text=names[name.text]
    drawable.find('Name').text='cr_merged_'+str(part)+'_'+str(di);combined.append(drawable)
  ET.ElementTree(combined).write(output,encoding='utf-8',xml_declaration=True);native.bridge('encode',output,work/'compiled');result=finish(project,item,source,work/'compiled/result.ydd',[],store_file,{'operation':'merge-models','parts':[item['name'],other['name']],'note':'The selected colours are baked into embedded materials. Originals remain in the library.'},True);result['item']['name']=item['name']+' + '+other['name'];return result
 if action in ('materials','embedded-replace','embedded-rename','embedded-delete','embedded-export','generate-maps','clean-model'):
  import studio_native
  for image in folder.glob('*.dds'):shutil.copy2(image,work/image.name)
  if action=='generate-maps':
   decoded=decode_variants(folder,textures)
   chosen=next((v for v in decoded if v['id']==item.get('nativeTextureSource')),decoded[0])
   for image in Path(chosen['folder']).glob('*.dds'):shutil.copy2(image,work/image.name)
   if chosen.get('xml'):
    nodes=ET.parse(chosen['xml']).getroot().findall('Item');diffuse=next((t for t in nodes if t.findtext('Usage')=='DIFFUSE'),nodes[0]if nodes else None)
    if diffuse is not None:
     actual=Path(chosen['folder'])/Path(diffuse.findtext('FileName')).name
     for sampler in ET.parse(folder/'input.ydd.xml').getroot().findall(".//Shaders/Item/Parameters/Item[@name='DiffuseSampler']/Name"):
      expected=work/(sampler.text+'.dds')
      if not expected.exists():shutil.copy2(actual,expected)
  report=studio_native.edit(folder/'input.ydd.xml',output,body,work,path)
  if 'export'in report:return {'export':store_file(report['export'].name,report['export'])}
  native.bridge('encode',output,work/'compiled')
  outputs=[{'name':a['name'],'path':folder/'textures'/str(i)/a['name'],'oldId':a['id']}for i,a in enumerate(textures)]
  if action=='embedded-replace' and textures:
   # The active slot can override the embedded image by sampler name.
   # Update it and any exact copies, preserving custom images in other slots.
   query='./Item['+str(int(body['drawable'])+1)+']/ShaderGroup/TextureDictionary/Item'
   at=int(body['index'])
   previous=ET.parse(folder/'input.ydd.xml').getroot().findall(query)[at]
   replacement=ET.parse(output).getroot().findall(query)[at]
   previous_file=folder/Path(previous.findtext('FileName')).name
   replacement_file=work/Path(replacement.findtext('FileName')).name
   active=item.get('nativeTextureSlot')
   if not isinstance(active,int) or not 0<=active<len(textures) or textures[active]['id']!=item.get('nativeTextureSource'):
    active=next((i for i,a in enumerate(textures) if a['id']==item.get('nativeTextureSource')),0)
   for index,(variant,record) in enumerate(zip(decode_variants(folder,textures),outputs)):
    dictionary=ET.parse(variant['xml'])
    changed=False
    for node in dictionary.getroot().findall('Item'):
     if node.findtext('Name','').casefold()!=previous.findtext('Name','').casefold():
      continue
     original=variant['folder']/Path(node.findtext('FileName','')).name
     if index!=active and (not original.is_file() or not filecmp.cmp(original,previous_file,shallow=False)):
      continue
     for tag in ('Width','Height','MipLevels','Format'):
      node.remove(node.find(tag))
      node.append(copy.deepcopy(replacement.find(tag)))
     node.find('FileName').text=replacement_file.name
     changed=True
    if not changed:
     continue
    target=work/'embedded-variation'/str(index)
    target.mkdir(parents=True)
    for dds in variant['folder'].glob('*.dds'):
     place_immutable(dds,target/dds.name)
    place_immutable(replacement_file,target/replacement_file.name)
    xml=target/(record['name']+'.xml')
    dictionary.write(xml,encoding='utf-8',xml_declaration=True)
    native.compile_texture_dictionary(xml,target/'compiled')
    record['path']=target/'compiled'/record['name']
  return finish(project,item,source,work/'compiled/result.ydd',outputs,store_file,report)
 if action=='add-variation':
  image=path(body['image'])if body.get('image')else None
  if image:require_colour_image(image,body.get('imageName') or image.name)
  first_external=False
  if image and not textures:
   root=ET.parse(folder/'input.ydd.xml').getroot()
   embedded_names={node.findtext('Name','').casefold()
                   for node in root.findall('.//ShaderGroup/TextureDictionary/Item')}
   names=dict.fromkeys(node.text for node in root.findall(".//Parameters/Item[@name='DiffuseSampler']/Name")
                       if node.text and node.text.casefold() not in embedded_names
                       and not native.is_garment_design(node.text) and not native.is_garment_cuff(node.text)
                       and not native.is_glove_body_skin(node.text)
                       and not native.material_map_name(node.text))
   if names:
    dictionary=ET.Element('TextureDictionary')
    for texture_name in names:
     node=ET.SubElement(dictionary,'Item')
     ET.SubElement(node,'Name').text=texture_name
     ET.SubElement(node,'Usage').text='DIFFUSE'
     ET.SubElement(node,'UsageFlags')
     for tag in ('Width','Height','MipLevels'):ET.SubElement(node,tag,value='1')
     ET.SubElement(node,'Format')
     ET.SubElement(node,'FileName')
    template={'folder':folder}
    first_external=True
  copy_embedded=not image and not textures
  if copy_embedded:
   dictionary,_=main_embedded_dictionary(ET.parse(folder/'input.ydd.xml').getroot(),native.clothing_info(source['name'])['component'])
   if not len(dictionary):raise ValueError('Add a color texture to create the first variation slot.')
   template={'folder':folder,'name':'embedded.ytd'}
  elif not first_external:
   variants=decode_variants(folder,textures)
   template=next((v for v in variants if v['id']==body.get('template')),variants[0])
   if template['xml']is None:
    dictionary=copy.deepcopy(ET.parse(folder/'input.ydd.xml').getroot().find('.//ShaderGroup/TextureDictionary'));dictionary.tag='TextureDictionary'
   else:dictionary=ET.parse(template['xml']).getroot()
  info=native.clothing_info(source['name'])
  stem=info['prefix']+info['component']+'_diff_'+info['number']+'_'
  names={asset['name'].casefold() for asset in textures}
  last_name=max(names,default='')
  letters={native.clothing_info(asset['name']).get('letter') for asset in textures}
  letter=next((c for c in 'abcdefghijklmnopqrstuvwxyz'
               if c not in letters and (stem+c+'_uni.ytd').casefold()>last_name),None)
  if letter is None:
   # Draft slots also append after Z, even when a previous draft was deleted.
   letter='z'
   draft_pattern=re.compile(re.escape(stem)+r'zz(\d{6,})_uni\.ytd',re.I)
   index=1+max((int(match[1]) for name in names if (match:=draft_pattern.fullmatch(name))),default=0)
   name=stem+f'zz{index:06d}_uni.ytd'
  else:
   name=stem+letter+'_uni.ytd'
  nodes=dictionary.findall('Item')
  if first_external:
   diffuse=nodes
  else:
   preferred=(Path(template['name']).stem.split('^')[-1],)
   colour=native.colour_texture_node(nodes,preferred)
   diffuse=[] if colour is None else [colour]
  if not diffuse and not copy_embedded:
   raise ValueError('This model has no color sampler for the uploaded image' if image else 'No diffuse texture is available to duplicate')
  for index,node in enumerate(dictionary.findall('Item')):
   filename=node.findtext('FileName','');origin=Path(template['folder'])/Path(filename).name
   if not origin.is_file():origin=folder/Path(filename).name
   destination=work/('texture_'+str(index)+'.dds')
   if node in diffuse and not copy_embedded:
    opened=Image.open(image or origin);rgba=opened.convert('RGBA');opened.close()
    if max(rgba.size)>4096:raise ValueError('Textures must be at most 4096 pixels per side')
    raw,mips=native.dds_with_mips(rgba);destination.write_bytes(raw)
    for tag,value in [('Width',rgba.width),('Height',rgba.height),('MipLevels',mips)]:node.find(tag).set('value',str(value))
    node.find('Format').text='D3DFMT_DXT5';old=node.findtext('Name','diffuse');new=re.sub(r'(_diff_\d{3,4}_)[a-z]',lambda m:m[1]+letter,old)
    if new==old:new=re.sub(r'_crv_[a-z]$','',old)+'_crv_'+letter
    if not first_external:node.find('Name').text=new
   else:shutil.copy2(origin,destination)
   node.find('FileName').text=destination.name
  xml=work/(name+'.xml');ET.ElementTree(dictionary).write(xml,encoding='utf-8',xml_declaration=True);native.bridge('encode',xml,work/'compiled')
  outputs=[{'name':a['name'],'path':folder/'textures'/str(i)/a['name'],'oldId':a['id']}for i,a in enumerate(textures)]+[{'name':name,'path':work/'compiled'/name,'oldId':'new'}]
  result=finish(project,item,source,folder/'input.ydd',outputs,store_file,{'operation':'add-variation','count':len(outputs),'letter':letter},True);result['item']['nativeTextureSource']=result['assets'][-1]['id'];result['item']['nativeTextureSlot']=len(outputs)-1;return result
 raise ValueError('Unknown native tool')
