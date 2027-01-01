"""Compile viewer-decoded mesh data into an editable native GTA drawable."""
from pathlib import Path
import copy,json,math,xml.etree.ElementTree as ET
from tempfile import TemporaryDirectory
from PIL import Image
import native_assets as n
import model_tools
import tool_pipeline
import work_progress

def tint_diffuse(image,colour):
 if all(factor==255 for factor in colour[:3]):return image
 def linear(value):
  value=value/255
  return value/12.92 if value<=.04045 else ((value+.055)/1.055)**2.4
 def srgb(value):
  return round(255*(12.92*value if value<=.0031308 else 1.055*value**(1/2.4)-.055))
 table=[srgb(linear(value)*linear(factor)) for factor in colour[:3] for value in range(256)]
 return image.point(table+list(range(256)))


def convert(project,item,body,data,path,store_file):
 staging=Path(data)/'mesh-imports'
 staging.mkdir(parents=True,exist_ok=True)
 with TemporaryDirectory(prefix=item['id']+'-',dir=staging) as directory:
  return _convert(project,item,body,data,path,store_file,Path(directory))


def _convert(project,item,body,data,path,store_file,folder):
 meshes=body.get('meshes',[])
 if not meshes or len(meshes)>64:raise ValueError('Import between 1 and 64 mesh parts')
 component=body.get('component') or item.get('component') or 'jbib'
 if component not in (*n.BODY_COMPONENTS,*n.BODY_PROPS):raise ValueError('Choose a GTA clothing category')
 rig=body.get('rig','auto')
 if rig not in ('auto','armor','manual'):raise ValueError('Choose a supported mesh rigging method')
 glove_replacement=body.get('gloveReplacement') is True
 if glove_replacement and (rig!='auto' or component!='uppr' or project.get('ped') or project.get('customPed')):
  raise ValueError('Fitting gloves with the stock arms requires a GTA freemode character.')
 glove_body_style=body.get('gloveBodyStyle')
 if glove_body_style is not None and not glove_replacement:
  raise ValueError('Choose a GTA arms and torso style for the fitted gloves.')
 glove_skin_sections={i for i,mesh in enumerate(meshes) if glove_replacement and mesh.get('gloveSkin') is True}
 fitted_helmet=rig=='auto' and component=='p_head' and body.get('fittedHelmet') is True
 rigid_head_mask=rig=='auto' and component=='berd' and body.get('rigidHeadMask') is True
 fitted_footwear=rig=='auto' and component=='feet' and body.get('fittedFootwear') is True
 integrated_footwear=rig=='auto' and component=='lowr' and body.get('integratedFootwear') is True
 gender=project.get('gender','male')
 if gender not in ('male','female'):raise ValueError('Choose a supported character before rigging.')
 original_item=item
 item={**item,'component':component,'gender':gender,'genderConfirmed':True,'slot':{'jbib':'tops','uppr':'tops','lowr':'legs','feet':'feet'}.get(component,'accessories')}
 work_progress.update('Loading the GTA drawable template',3,100)
 templates=n.DEFAULTS/gender
 template=next(templates.glob('jbib_000_*.ydd.xml'),None)
 if template is None:
  n.ensure_defaults(gender)
  template=next(templates.glob('jbib_000_*.ydd.xml'),None)
 if template is None:raise ValueError('The default character clothing template is unavailable.')
 tree=ET.parse(template);drawable=tree.getroot().find('Item');source_model=drawable.find('DrawableModelsHigh/Item');prototype=copy.deepcopy(source_model.find('Geometries/Item'));shader=copy.deepcopy(drawable.find('ShaderGroup/Shaders/Item'));is_prop=component.startswith('p_')
 for child in list(drawable):
  if child.tag.startswith('DrawableModels'):drawable.remove(child)
 high=ET.SubElement(drawable,'DrawableModelsHigh');model=copy.deepcopy(source_model);high.append(model);model.find('HasSkin').set('value','0'if is_prop else'1');geometries=model.find('Geometries');geometries.clear();group=drawable.find('ShaderGroup');shaders=group.find('Shaders');shaders.clear();dictionary=group.find('TextureDictionary');dictionary.clear()
 armor=None
 if rig=='armor':
  source=next((asset for asset in project['assets'] if asset['id']==(body.get('sourcePsk') or item['model']) and asset['name'].lower().endswith('.psk')),None)
  if not source or component!='task' or project.get('customPed'):
   raise ValueError('Rigid PSK armor requires a PSK vest on a stock freemode ped.')
  from psk_armor import fit,fitted_normals,material_maps,tangents
  skeleton,armor=fit(path(source['id']),meshes,gender)
  old_skeleton=drawable.find('Skeleton')
  if old_skeleton is not None:drawable.remove(old_skeleton)
  drawable.append(skeleton)
  palette=', '.join(map(str,range(len(skeleton.findall('Bones/Item')))))
  meshes=[{**mesh,'positions':positions,
           'normals':fitted_normals(mesh['positions'],positions,mesh.get('normals',[]),mesh['indices'])}
          for mesh,(positions,_) in zip(meshes,armor)]
 for mesh in meshes:
  positions=mesh['positions'];indices=mesh['indices'];count=len(positions)//3
  if len(positions)%3 or count>65535 or len(indices)%3 or not indices:raise ValueError('Each mesh part needs triangles and at most 65,535 vertices; split large parts first')
  if any(not isinstance(v,(int,float))or not math.isfinite(v)for v in positions):raise ValueError('Invalid vertex coordinates')
  if any(type(i)is not int or not 0<=i<count for i in indices):raise ValueError('Invalid triangle indices')
 fitted_top=False
 if rig=='auto' and component in ('jbib','uppr') and body.get('fitImportedTop') is True and not project.get('ped'):
  work_progress.update('Fitting the layers over the character’s torso',8,100)
  parts=model_tools.visible_reference_parts(project.get('bodyParts',{}).get(gender,{}),component)
  character=n.body_character(gender,parts)
  fitted=model_tools.imported_top_clearance(meshes,[mesh for mesh in character['meshes'] if mesh['component']=='uppr'])
  if fitted is not None:
   from psk_armor import fitted_normals
   meshes=[{**mesh,'positions':positions,'normals':fitted_normals(mesh['positions'],positions,mesh.get('normals',[]),mesh['indices'])}
           for mesh,positions in zip(meshes,fitted)]
   fitted_top=True
 for mi,mesh in enumerate(meshes):
  work_progress.update(f'Preparing material section {mi+1} of {len(meshes)}',10+25*mi//len(meshes),100)
  positions=mesh['positions'];normals=mesh.get('normals',[]);uvs=mesh.get('uvs',[]);indices=mesh['indices'];count=len(positions)//3
  visor=(component=='p_head' or rigid_head_mask) and mesh.get('visor') is True
  shader_name='ped_alpha' if visor else 'ped_default'
  material=copy.deepcopy(shader);material.find('Name').text=shader_name;material.find('FileName').text=shader_name+'.sps'
  texture_name=('cr_glove_body_skin_input_' if mi in glove_skin_sections else 'cr_import_diffuse_')+str(mi)
  if visor:material.find('RenderBucket').set('value','1')
  maps=material_maps(mesh.get('pskDiffuse'),project['assets'],path) if armor else {}
  if mesh.get('normalImage') and 'BumpSampler' not in maps:
   with Image.open(path(mesh['normalImage'])) as normal_map:
    if max(normal_map.size)>4096:raise ValueError('Normal maps may be at most 4096 pixels per side.')
    maps['BumpSampler']=('NORMAL',normal_map.convert('RGB'),'ATI2')
  sampler_names={}
  from studio_native import put_image
  for sampler_name,(usage,mapped_image,pixel_format) in maps.items():
   name=f'cr_import_{usage.lower()}_{mi}'
   sampler_names[sampler_name]=name
   node=ET.SubElement(dictionary,'Item')
   ET.SubElement(node,'Name').text=name;ET.SubElement(node,'Usage').text=usage
   ET.SubElement(node,'Unk32',{'value':'128'});ET.SubElement(node,'ExtraFlags',{'value':'0'})
   put_image(node,mapped_image,folder/(name+'.dds'),pixel_format)
  for sampler in material.findall("Parameters/Item[@type='Texture']"):
   name=sampler.get('name')
   if name=='DiffuseSampler':sampler.find('Name').text=texture_name
   elif name in sampler_names:sampler.find('Name').text=sampler_names[name]
   elif maps and name=='VolumeSampler':continue
   else:
    child=sampler.find('Name')
    if child is not None:sampler.remove(child)
  if 'BumpSampler' in maps:material.find("Parameters/Item[@name='bumpiness']").set('x','.82')
  shaders.append(material);texture=ET.SubElement(dictionary,'Item')
  for tag,value in [('Name',texture_name),('Usage','DIFFUSE'),('Format','D3DFMT_DXT5'),('FileName',texture_name+'.dds')]:ET.SubElement(texture,tag).text=value
  for tag,value in [('Unk32',128),('ExtraFlags',0)]:ET.SubElement(texture,tag,{'value':str(value)})
  colour=mesh.get('colour',[255,255,255,255])
  if not isinstance(colour,(list,tuple)) or len(colour)!=4 or any(type(channel) is not int or not 0<=channel<=255 for channel in colour):
   raise ValueError('Invalid mesh material colour.')
  if mesh.get('image'):
   with Image.open(path(mesh['image'])) as source_image:
    image=source_image.convert('RGBA')
   # Stored DDS overrides bypass the browser canvas's usual 4096-pixel fit.
   image.thumbnail((4096,4096),Image.Resampling.LANCZOS)
   image=tint_diffuse(image,colour)
   if visor and colour[3]!=255:image.putalpha(image.getchannel('A').point([round(alpha*colour[3]/255) for alpha in range(256)]))
  else:image=Image.new('RGBA',(32,32),tuple(colour))
  put_image(texture,image,folder/(texture_name+'.dds'))
  geo=copy.deepcopy(prototype);geometries.append(geo);geo.find('ShaderIndex').set('value',str(mi));layout=geo.find('VertexBuffer/Layout');layout.clear();layout.set('type','GTAV1');labels=['Position']+([]if is_prop else['BlendWeights','BlendIndices'])+['Normal','Colour0']
  labels+=['Colour1','TexCoord0','TexCoord1','Tangent'] if maps else ['TexCoord0','Tangent']
  for label in labels:ET.SubElement(layout,label)
  if maps:
   from psk_armor import tangents
  tangent_rows=tangents(positions,normals,uvs,indices) if maps and len(normals)==count*3 and len(uvs)==count*2 else None
  rows=[]
  for i in range(count):
   normal=normals[i*3:i*3+3]if len(normals)==count*3 else[0,0,1];uv=uvs[i*2:i*2+2]if len(uvs)==count*2 else[0,0]
   binding=armor[mi][1][i] if armor else [255,0,0,0,0,0,0,0]
   channels=[255]*8+uv+uv if maps else [255]*4+uv
   tangent=tangent_rows[i] if tangent_rows else [1,0,0,1]
   rows.append(positions[i*3:i*3+3]+([]if is_prop else binding)+normal+channels+tangent)
  model_tools.rewrite_rows(geo,rows);geo.find('IndexBuffer/Data').text=' '.join(map(str,indices));node=geo.find('BoneIDs')
  if node is not None:node.text=''if is_prop else palette if armor else ' '.join(map(str,range(128)))
  for name,fn in [('BoundingBoxMin',min),('BoundingBoxMax',max)]:
   node=geo.find(name)
   if node is not None:
    for j,axis in enumerate('xyz'):node.set(axis,str(fn(positions[j::3])))
 points=[mesh['positions']for mesh in meshes];flat=[v for values in points for v in values];lo=[min(flat[i::3])for i in range(3)];hi=[max(flat[i::3])for i in range(3)];center=[(a+b)/2 for a,b in zip(lo,hi)]
 for key,values in [('BoundingBoxMin',lo),('BoundingBoxMax',hi),('BoundingSphereCenter',center)]:
  node=drawable.find(key)
  if node is not None:
   for axis,value_ in zip('xyz',values):node.set(axis,str(value_))
 drawable.find('BoundingSphereRadius').set('value',str(math.sqrt(sum((hi[i]-center[i])**2 for i in range(3)))))
 for key in ('FlagsMed','FlagsLow','FlagsVlow'):
  node=drawable.find(key)
  if node is not None:node.set('value','0')
 output=folder/'import.ydd.xml';tree.write(output,encoding='utf-8',xml_declaration=True)
 report={}
 if not is_prop and armor is None:
  work_progress.update('Transferring weights to the character skeleton' if rig=='auto' else 'Preparing starting weights',42,100)
  ped_data=None;skeleton_xml=None
  if project.get('ped'):
   ped_file=path(project['ped'])
   if ped_file.read_bytes()[:1]==b'{':ped_data=json.loads(ped_file.read_text('utf-8'))
   if project.get('customPed',{}).get('sourceYft'):
    original=Path(data)/'ped-previews'/project['customPed']['sourceYft']/'character.yft.xml'
    if original.is_file():skeleton_xml=ET.parse(original).getroot().find('Drawable/Skeleton')
  plan={'action':'seed-rig','bone':body.get('bone')} if rig=='manual' else {'action':'auto-rig','protectLoosePanels':True}
  if rigid_head_mask:plan={'action':'seed-rig','bone':'SKEL_Head'}
  if rig=='auto' and any(mesh.get('sourceSkin') for mesh in meshes):
   plan['authoredSkin']=[mesh.get('sourceSkin') for mesh in meshes]
  if rig=='auto' and component in ('jbib','uppr') and any(mesh.get('armSupport') for mesh in meshes):
   plan['authoredArmSupport']=[mesh.get('armSupport') for mesh in meshes]
  if integrated_footwear:plan['integratedFootwear']=True
  report=model_tools.rig_or_fit(output,folder/'rigged.ydd.xml',plan,item,project,ped_data,skeleton_xml);output=folder/'rigged.ydd.xml'
 if glove_replacement:
  if report.get('authoredVertices')!=sum(len(mesh['positions'])//3 for mesh in meshes):
   raise ValueError('The glove source weights could not be mapped to both GTA hands.')
  from glove_body import compose_glove_body
  work_progress.update('Joining the gloves to the GTA arms',72,100)
  composite=folder/'gloves.ydd.xml'
  report.update(compose_glove_body(output,composite,project,gender,folder,skin_sections=glove_skin_sections,
                                  stock_style=glove_body_style),gloveReplacement=True)
  output=composite
 if fitted_top:report['fittedTorsoClearance']=True
 if fitted_helmet:report['fittedHelmet']=True
 if rigid_head_mask:report['rigidHeadMask']=True
 if fitted_footwear:
  if report.get('footwearVertices')!=sum(len(mesh['positions'])//3 for mesh in meshes):
   raise ValueError('The fitted shoes could not be weighted to both GTA feet.')
  report['fittedFootwear']=True
  # The feet-only distance check marks the fitted boot shafts above
  # the ankle as outliers because it excludes the stock calf surface.
  report.pop('fitDistance',None)
 work_progress.update('Compiling the GTA drawable',79,100)
 n.bridge('encode',output,folder/'compiled');source={'id':item['model'],'name':component+'_000'+(''if is_prop else'_u')+'.ydd'};compiled=folder/'compiled'/output.name.removesuffix('.xml')
 slots=[]
 is_new_psk=not item.get('nativeSource') and any(
  asset['id']==item['model'] and asset['name'].lower().endswith(('.psk','.pskx')) for asset in project['assets'])
 main_texture=tool_pipeline.main_embedded_dictionary(tree.getroot(),component)[0] if is_new_psk or glove_replacement or fitted_helmet or fitted_footwear else None
 if main_texture is not None and len(main_texture):
  name=component+'_diff_000_a_uni.ytd'
  variation=folder/(name+'.xml')
  ET.ElementTree(main_texture).write(variation,encoding='utf-8',xml_declaration=True)
  n.bridge('encode',variation,folder/'compiled')
  slots.append({'name':name,'path':folder/'compiled'/name})
 work_progress.update('Saving the rigged mesh',94,100)
 result=tool_pipeline.finish(project,item|{'nativeSource':item.get('nativeSource')or item['model']},source,compiled,slots,store_file,{**report,'operation':'mesh-import','parts':len(meshes),'experimental':True},True);result['item']['rigImported']=True;result['item']['rigSettings']={'method':rig,'bone':body.get('bone')};result['item'].pop('boneAttachment',None);result['item']['bound']=not is_prop;result['item']['component']=item.get('component')or'jbib';result['item']['gender']=gender
 if integrated_footwear:result['item']['integratedFootwear']=True
 else:result['item'].pop('integratedFootwear',None)
 if glove_body_style is not None:
  result['item']['rigSettings'].update(gloveBodyStyle=glove_body_style,gloveBodyStyleLabel=report['gloveBodyStyleLabel'])
 if not original_item.get('nativeSource'):
  result['item']['nativeUndo']=copy.deepcopy(original_item)
  result['item']['nativeUndo'].pop('nativeUndo',None)
 if slots:
  result['item']['pskSlotAInitialized']=True
  result['item']['automaticSlotMainOnly']=True
  result['item']['nativeTextureSource']=result['assets'][1]['id']
  result['item']['nativeTextureSlot']=0
 if armor:result['item']['rigProfile']='psk-armor'
 else:result['item'].pop('rigProfile',None)
 return result
