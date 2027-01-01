"""Native material, embedded map and model maintenance tools.

All edits operate on disposable XML, compile and reload before returning a new
asset. Unknown shader parameters and vertex columns are retained.
"""
from pathlib import Path
import copy,math,re,shutil,xml.etree.ElementTree as ET
from PIL import Image,ImageFilter,ImageOps
import native_assets as n
import native_tools as meshes

CHANNELS={'diffuse':'DiffuseSampler','normal':'BumpSampler','specular':'SpecSampler'}

def safe_texture(value):
 if not re.fullmatch(r'[A-Za-z0-9_. -]{1,150}',value)or value in ('.','..'):raise ValueError('Use a texture name without folders or special characters')
 return value

def inspection(xml,folder,store,visible=None):
 tree=ET.parse(xml);materials=[];textures=[]
 for di,drawable in enumerate(tree.getroot().findall('Item')):
  for si,shader in enumerate(drawable.findall('ShaderGroup/Shaders/Item')):
   params=[]
   for parameter in shader.findall('Parameters/Item'):
    params.append({'name':parameter.get('name'),'type':parameter.get('type'),'texture':parameter.findtext('Name'),'values':{k:float(v)for k,v in parameter.attrib.items()if k in 'xyzw'}})
   materials.append({'drawable':di,'index':si,'shader':n.shader_name(shader.findtext('Name')),'file':n.shader_name(shader.findtext('FileName')),'parameters':params})
  for ti,texture in enumerate(drawable.findall('ShaderGroup/TextureDictionary/Item')):
   if visible is not None and (di,ti) not in visible:continue
   file=Path(folder)/Path(texture.findtext('FileName','')).name
   image=None
   if file.is_file():
    preview=file.with_suffix('.preview.png')
    small=n.load_rgba_image(file);small.thumbnail((192,192));small.save(preview)
    image=store(texture.findtext('Name')+'.png',preview)
   textures.append({'drawable':di,'index':ti,'name':texture.findtext('Name'),'usage':texture.findtext('Usage'),'width':n.integer(texture,'Width'),'height':n.integer(texture,'Height'),'mips':n.integer(texture,'MipLevels'),'size':file.stat().st_size if file.is_file() else None,'preview':image})
 return {'materials':materials,'embedded':textures}

def visible_embedded_colours(xml,folder,source_name,variation_xml=None,lod='High'):
 root=ET.parse(xml).getroot()
 external=set()
 if variation_xml:
  external={node.findtext('Name','').casefold() for node in ET.parse(variation_xml).getroot().findall('Item')}
 component=n.clothing_info(source_name)['component']
 external_diffuse=[name for name in external if re.fullmatch(re.escape(component)+r'_diff_\d{3,4}_[a-z](?:_.*)?',name,re.I)]
 used=[]
 for drawable in root.findall('Item'):
  models=next((rows for level in dict.fromkeys((lod,'High','Medium','Low','VeryLow'))
               if (rows:=drawable.findall('DrawableModels'+level+'/Item'))),[])
  shaders=drawable.findall('ShaderGroup/Shaders/Item')
  indices={n.integer(geo,'ShaderIndex') for model in models for geo in model.findall('Geometries/Item')}
  primary=set()
  secondary=set()
  for index in indices:
   if not 0<=index<len(shaders):continue
   for channel,names in (('DiffuseSampler',primary),('DiffuseSampler2',secondary)):
    name=shaders[index].findtext("Parameters/Item[@name='"+channel+"']/Name")
    if name:names.add(name.casefold())
  used.append((drawable,primary,secondary))
 unique_primary=len({name for _,primary,_ in used for name in primary
                     if not n.is_garment_design(name) and not n.is_garment_cuff(name)
                     and not n.is_glove_body_skin(name)})==1
 visible=set()
 designs=set()
 for di,(drawable,primary,secondary) in enumerate(used):
  for ti,node in enumerate(drawable.findall('ShaderGroup/TextureDictionary/Item')):
   name=node.findtext('Name','').casefold()
   usage=node.findtext('Usage','')
   if not name or not (name in primary or name in secondary):continue
   if n.is_glove_body_skin(name):
    visible.add((di,ti))
    continue
   if n.is_garment_cuff(name):
    if not n.is_patterned_cuff(name) or name not in external:visible.add((di,ti))
    continue
   if n.is_garment_design(name):
    if name not in designs:
     visible.add((di,ti));designs.add(name)
    continue
   if name in external:continue
   if n.material_map_name(name) or re.match(r'normal|bump|spec|rough|metal|occlusion',usage,re.I):continue
   if name in primary and name not in secondary and len(external_diffuse)==1:
    if unique_primary:continue
    if name=='black':
     path=Path(folder)/Path(node.findtext('FileName','')).name
     if path.is_file():
      with n.load_rgba_image(path) as image:
       if max(image.size)<=4 and image.convert('RGB').getextrema()==((0,0),(0,0),(0,0)):continue
   visible.add((di,ti))
 return visible

def put_image(node,image,path,pixel_format='DXT5'):
 image=image.convert('RGBA')
 if max(image.size)>4096:raise ValueError('Images may be at most 4096 pixels per side')
 raw,mips=n.dds_with_mips(image,pixel_format);Path(path).write_bytes(raw)
 for key,value in [('Width',image.width),('Height',image.height),('MipLevels',mips)]:
  child=node.find(key)
  if child is None:child=ET.SubElement(node,key)
  child.set('value',str(value))
 for key,value in [('Format','D3DFMT_'+pixel_format),('FileName',Path(path).name)]:
  child=node.find(key)
  if child is None:child=ET.SubElement(node,key)
  child.text=value

def map_image(image,channel,strength=2):
 gray=ImageOps.grayscale(image)
 if channel=='specular':return ImageOps.autocontrast(gray).point(lambda v:round(24+v*.3)).convert('RGBA')
 # Wrapped central differences prevent artificial seams at the image edge.
 import numpy as np
 height=np.asarray(gray,dtype=np.float32)/255
 dx=(np.roll(height,-1,1)-np.roll(height,1,1))*strength
 dy=(np.roll(height,-1,0)-np.roll(height,1,0))*strength
 norm=np.sqrt(dx*dx+dy*dy+1)
 rgb=np.stack(((-dx/norm+1)*127.5,(dy/norm+1)*127.5,(1/norm+1)*127.5),axis=-1).clip(0,255).astype('uint8')
 return Image.fromarray(rgb).convert('RGBA')

def edit(xml,output,body,folder,path):
 tree=ET.parse(xml);root=tree.getroot();action=body['action'];report={'operation':action}
 if action=='materials':
  for change in body.get('materials',[]):
   shader=root.findall('Item')[int(change['drawable'])].findall('ShaderGroup/Shaders/Item')[int(change['index'])]
   if 'shader'in change:
    name=change['shader']
    if not re.fullmatch(r'(?:[a-zA-Z0-9_]+|hash_[A-Fa-f0-9]{8})',name):raise ValueError('Invalid shader name')
    shader.find('Name').text=name;shader.find('FileName').text=change.get('file',name+'.sps')
   for value in change.get('parameters',[]):
    param=next((p for p in shader.findall('Parameters/Item')if p.get('name')==value['name']),None)
    if param is None:raise ValueError('That shader parameter no longer exists')
    if param.get('type')=='Texture':
     name=value.get('texture','');child=param.find('Name')
     if not name:
      if child is not None:param.remove(child)
     else:
      safe_texture(name)
      if child is None:child=ET.SubElement(param,'Name')
      child.text=name
    else:
     for axis,number in value.get('values',{}).items():
      if axis not in 'xyzw'or not isinstance(number,(int,float))or not math.isfinite(number):raise ValueError('Invalid material parameter')
      param.set(axis,str(number))
 elif action in ('embedded-replace','embedded-rename','embedded-delete','embedded-export'):
  drawable=root.findall('Item')[int(body['drawable'])];dictionary=drawable.find('ShaderGroup/TextureDictionary');node=dictionary.findall('Item')[int(body['index'])];old=node.findtext('Name');linked=[p for p in drawable.findall("ShaderGroup/Shaders/Item/Parameters/Item[@type='Texture']/Name")if p.text==old]
  if action=='embedded-delete':
   if linked and body.get('unlink') is not True:raise ValueError('This texture is used by a material. Change its texture slot before deleting it.')
   for sampler in drawable.findall("ShaderGroup/Shaders/Item/Parameters/Item[@type='Texture']"):
    reference=sampler.find('Name')
    if reference in linked:sampler.remove(reference)
   dictionary.remove(node)
  elif action=='embedded-rename':
   name=safe_texture(body['name'])
   if any(t is not node and t.findtext('Name')==name for t in dictionary):raise ValueError('That embedded texture name is already used')
   node.find('Name').text=name
   for p in linked:p.text=name
  elif action=='embedded-replace':
   with Image.open(path(body['image']))as image:put_image(node,image,Path(folder)/('replacement_'+str(body['index'])+'.dds'))
  else:
   source=Path(xml).parent/Path(node.findtext('FileName')).name;target=Path(folder)/(safe_texture(old)+('.dds'if body.get('format')=='dds'else'.png'))
   if target.suffix=='.dds':shutil.copy2(source,target)
   else:
    n.load_rgba_image(source).save(target)
   return {'export':target}
 elif action=='generate-maps':
  channel=body.get('channel','normal')
  if channel not in ('normal','specular'):raise ValueError('Choose normal or specular')
  for di,drawable in enumerate(root.findall('Item')):
   group=drawable.find('ShaderGroup');dictionary=group.find('TextureDictionary')
   if dictionary is None:dictionary=ET.SubElement(group,'TextureDictionary')
   for si,shader in enumerate(group.findall('Shaders/Item')):
    param=shader.find("Parameters/Item[@name='"+CHANNELS[channel]+"']")
    if param is None:continue # changing to a shader with that channel must be explicit
    diffuse=shader.findtext("Parameters/Item[@name='DiffuseSampler']/Name");image_path=next((p for p in Path(folder).rglob('*.dds')if p.stem==diffuse),None)
    if image_path is None:image_path=Path(path(body['image']))if body.get('image')else None
    if image_path is None:raise ValueError('Select a diffuse image to generate the map from')
    name='cr_'+channel+'_'+str(di)+'_'+str(si);texture=next((t for t in dictionary if t.findtext('Name')==name),None)
    if texture is None:
     texture=ET.SubElement(dictionary,'Item');ET.SubElement(texture,'Name').text=name;ET.SubElement(texture,'Usage').text='NORMAL'if channel=='normal'else'SPECULAR';ET.SubElement(texture,'Unk32',{'value':'128'});ET.SubElement(texture,'ExtraFlags',{'value':'0'})
    with Image.open(image_path)as image:put_image(texture,map_image(image,channel,float(body.get('strength',2))),Path(folder)/(name+'.dds'))
    child=param.find('Name')
    if child is None:child=ET.SubElement(param,'Name')
    child.text=name
 elif action=='clean-model':
  removed=0
  for _,geo in meshes.geometries(tree):
   rows,offsets=meshes.geometry_rows(geo);indices=[int(i)for i in geo.findtext('IndexBuffer/Data','').split()];valid=[];sums=[[0.,0.,0.]for _ in rows];at=offsets['Position']
   for i in range(0,len(indices),3):
    a,b,c=indices[i:i+3];p,q,r=[rows[v][at:at+3]for v in (a,b,c)];u=[q[j]-p[j]for j in range(3)];v=[r[j]-p[j]for j in range(3)];normal=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
    if len({a,b,c})<3 or sum(x*x for x in normal)<1e-18:removed+=1;continue
    valid.extend((a,b,c))
    for index in (a,b,c):sums[index]=[sums[index][j]+normal[j]for j in range(3)]
   if 'Normal'in offsets:
    for row,normal in zip(rows,sums):
     length=math.sqrt(sum(v*v for v in normal))
     if length:row[offsets['Normal']:offsets['Normal']+3]=[v/length for v in normal]
   if 'BlendWeights'in offsets:
    for row in rows:
     at=offsets['BlendWeights'];weights=[max(0,x)for x in row[at:at+4]];total=sum(weights);scale=255 if max(weights,default=0)>1 else 1;row[at:at+4]=[x/total*scale for x in weights]if total else[scale,0,0,0]
   geo.find('IndexBuffer/Data').text=' '.join(map(str,valid));n.vertex_data(geo).text='\n'+'\n'.join(' '.join(format(v,'.9g')for v in row)for row in rows)+'\n'
  report['removedTriangles']=removed
 else:raise ValueError('Unknown studio operation')
 tree.write(output,encoding='utf-8',xml_declaration=True);return report
