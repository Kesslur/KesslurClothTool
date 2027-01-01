"""Local native asset conversion. Never modifies source game archives."""
from pathlib import Path
import work_progress
from collections import OrderedDict
import base64, hashlib, io, json, os, re, struct, subprocess, sys, threading, time, xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
if not getattr(sys,'frozen',False):sys.path.insert(0,str(ROOT/'vendor'/'python'))
from PIL import Image, ImageOps
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
BRIDGE=ROOT/'tools/runtime/Native.exe' if getattr(sys,'frozen',False) else ROOT/'tools/native/bin/Native.exe'
APP_HOME=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else ROOT
DEFAULTS=APP_HOME/'workspace'/'defaults'

_CACHE_LOCKS={}
_CACHE_GUARD=threading.Lock()
def cache_lock(folder):
 with _CACHE_GUARD:return _CACHE_LOCKS.setdefault(str(folder),threading.RLock())

def bridge(command,source,output,*,original_model=None):
 operation='encode-ydd' if command=='encode' and str(source).lower().endswith('.ydd.xml') else None
 if command in ('decode','texture-info') or operation:
  import native_worker
  result=native_worker.decode(BRIDGE,source,output,operation='texture-info' if command=='texture-info' else operation,original_model=original_model)
  if result is not None:return result
 arguments=[str(BRIDGE),command,str(source),str(output)]
 if original_model is not None:arguments.append(str(original_model))
 try:result=subprocess.run(arguments,capture_output=True,text=True,timeout=300 if command in ('stock-catalog','animation-catalog')else 120,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 except subprocess.TimeoutExpired as error:raise ValueError('Processing '+Path(source).name+' took too long. The original file was kept; retry it separately or import a smaller group.')from error
 if result.returncode:raise ValueError('Native asset conversion failed: '+(result.stderr or result.stdout)[-1600:])
 return result.stdout

def compile_texture_dictionary(source,output):
 import native_worker
 compiled=native_worker.decode(BRIDGE,source,output,operation='encode-ytd')
 return compiled if compiled is not None else bridge('encode',source,output)


def vertex_data(geo):
 """CodeWalker may expose the active stream as Data or Data2."""
 nodes=[geo.find('VertexBuffer/'+name)for name in ('Data','Data2')]
 return next((node for node in nodes if node is not None and(node.text or '').strip()),next((node for node in nodes if node is not None),None))

def vertex_text(geo):
 node=vertex_data(geo);return (node.text or '')if node is not None else ''

def numbers(text):return list(map(float,(text or '').replace(',',' ').split()))
def integer(node,name,default=0):
 child=node.find(name)
 return int(child.get('value',str(default))) if child is not None else default

def vector(node,name,keys='xyz',default=None):
 child=node.find(name)
 if child is None:return default or [0.0]*len(keys)
 return [float(child.get(k,'1' if k=='w' else '0')) for k in keys]

def read_skeleton(xml):
 root=ET.parse(xml).getroot();bones=root.findall('.//Skeleton/Bones/Item')
 return [{'name':b.findtext('Name'),'tag':integer(b,'Tag'),'index':integer(b,'Index'),'parent':integer(b,'ParentIndex',-1),'position':vector(b,'Translation'),'rotation':vector(b,'Rotation','xyzw'),'scale':vector(b,'Scale',default=[1,1,1])}for b in bones]

def image_uri(path,roughness=False,limit=2048):
 path=Path(path)
 if not path.is_file():return None
 try:
  stat=path.stat();return converted_image(path,stat.st_mtime_ns,stat.st_size,roughness,limit,str(DEFAULTS.parent))
 except (OSError,ValueError):return None

_IMAGE_URIS=OrderedDict();_IMAGE_URI_BYTES=0;_IMAGE_GUARD=threading.Lock();_ALPHA_MODES=OrderedDict();_ALPHA_LOCKS=[threading.Lock()for _ in range(32)]
IMAGE_URI_LIMIT=64*1024*1024
# A shared pool bounds conversion across simultaneous previews as well as
# within one garment. Pillow releases the GIL while resizing/encoding pixels.
_IMAGE_CONVERTERS=ThreadPoolExecutor(max_workers=4,thread_name_prefix='preview-image')

@lru_cache(maxsize=1024)
def converted_target(path,mtime,size,roughness,limit,workspace):
 digest=hashlib.sha256(path.read_bytes()).hexdigest();key=hashlib.sha256(json.dumps([1,digest,roughness,limit]).encode()).hexdigest()
 return Path(workspace)/'preview-images-v1'/key[:2]/(key+'.png')

def cached_image_uri(target,encoded=None):
 global _IMAGE_URI_BYTES
 stat=target.stat();key=(str(target),stat.st_mtime_ns,stat.st_size)
 with _IMAGE_GUARD:
  if key in _IMAGE_URIS:
   value,size=_IMAGE_URIS.pop(key);_IMAGE_URIS[key]=(value,size);return value
 content=encoded
 if content is None:
  content=target.read_bytes()
  with Image.open(io.BytesIO(content))as cached:cached.verify()
 value='data:image/png;base64,'+base64.b64encode(content).decode();size=len(value)*2
 with _IMAGE_GUARD:
  if size<=IMAGE_URI_LIMIT:
   previous=_IMAGE_URIS.pop(key,None)
   if previous:_IMAGE_URI_BYTES-=previous[1]
   _IMAGE_URIS[key]=(value,size);_IMAGE_URI_BYTES+=size
   while _IMAGE_URI_BYTES>IMAGE_URI_LIMIT or len(_IMAGE_URIS)>256:
    _,(_,old_size)=_IMAGE_URIS.popitem(last=False);_IMAGE_URI_BYTES-=old_size
 return value

def load_rgba_image(source,*,alpha_as_luminance=False):
 # CodeWalker's packed BGRA DDS can use Pillow's native raw decoder.
 # Other layouts still go through the general DDS decoder.
 with source.open('rb') as stream:
  header=stream.read(128)
  if len(header)==128 and header[:4]==b'DDS ':
   size,flags,height,width,pitch=struct.unpack_from('<5I',header,4)
   pixel_format=struct.unpack_from('<8I',header,76)
   if size==124 and pixel_format==(32,2,0,8,0,0,0,255):
    if not(0<width<=8192 and 0<height<=8192):raise ValueError('Invalid A8 DDS dimensions')
    stride=pitch if flags&8 and width<=pitch<=8192 else width
    pixels=stream.read(stride*height)
    if len(pixels)!=stride*height:raise ValueError('Truncated A8 DDS texture')
    alpha=Image.frombytes('L',(width,height),pixels,'raw','L',stride)
    if alpha_as_luminance:return alpha.convert('RGBA')
    image=Image.new('RGBA',(width,height))
    image.putalpha(alpha)
    return image
   if (size==124 and flags&8 and 0<width<=8192 and 0<height<=8192 and pitch==width*4
       and pixel_format==(32,65,0,32,0xFF0000,0xFF00,0xFF,0xFF000000)):
    length=pitch*height
    pixels=stream.read(length)
    if len(pixels)==length:return Image.frombytes('RGBA',(width,height),pixels,'raw','BGRA')
 with Image.open(source) as opened:return opened.convert('RGBA')

def converted_image(path,mtime,size,roughness,limit,workspace):
 """Share exactly the same converted bytes across dictionaries and genders."""
 import preview_packet
 target=converted_target(path,mtime,size,roughness,limit,workspace)
 with cache_lock(target):
  try:return cached_image_uri(target)
  except (OSError,ValueError,SyntaxError):
   image=load_rgba_image(path,alpha_as_luminance=roughness)
   if roughness:image=ImageOps.grayscale(image).point(lambda x:round(240-x*.28)).convert('RGB')
   out=io.BytesIO()
   if limit:image.thumbnail((limit,limit),Image.Resampling.LANCZOS)
   image.save(out,format='PNG',compress_level=2)
   encoded=out.getvalue()
   preview_packet.atomic_bytes(target,encoded)
   return cached_image_uri(target,encoded)

def classify_alpha(alpha):
 hist=alpha.histogram();transparent=sum(hist[:250]);middle=sum(hist[16:240])
 return 'blend' if middle>alpha.width*alpha.height*.08 else 'cutout' if transparent else 'opaque'


def remember_alpha(key,mode):
 with _IMAGE_GUARD:
  _ALPHA_MODES[key]=mode
  if len(_ALPHA_MODES)>512:_ALPHA_MODES.popitem(last=False)


def image_alpha_mode(image):
 """Cache only a small content signature and alpha classification, not pixels."""
 key=hashlib.sha256(image.encode('ascii')).digest()
 with _ALPHA_LOCKS[key[0]%len(_ALPHA_LOCKS)]:
  with _IMAGE_GUARD:
   if key in _ALPHA_MODES:
    mode=_ALPHA_MODES.pop(key);_ALPHA_MODES[key]=mode;return mode
  with Image.open(io.BytesIO(base64.b64decode(image.split(',')[1])))as opened:
   mode=classify_alpha(opened.convert('RGBA').getchannel('A'))
  remember_alpha(key,mode)
 return mode


def hair_preview_image(image):
 import preview_packet
 key=hashlib.sha256(('hair-v1:'+image).encode('ascii')).hexdigest()
 target=DEFAULTS.parent/'preview-images-v1'/key[:2]/(key+'.png')
 with cache_lock(target):
  try:return cached_image_uri(target)
  except (OSError,ValueError,SyntaxError):
   with Image.open(io.BytesIO(base64.b64decode(image.split(',')[1])))as packed:
    packed=packed.convert('RGBA')
    shade=packed.getchannel('R').point(lambda value:round(110+145*(value/255)**.5))
    alpha=packed.getchannel('A')
    preview=Image.merge('RGBA',(shade,shade,shade,alpha))
    stream=io.BytesIO();preview.save(stream,format='PNG');encoded=stream.getvalue()
   preview_packet.atomic_bytes(target,encoded)
   uri=cached_image_uri(target,encoded)
   remember_alpha(hashlib.sha256(uri.encode('ascii')).digest(),classify_alpha(alpha))
   return uri


WIDTHS={'Position':3,'Normal':3,'Tangent':4,'BlendWeights':4,'BlendIndices':4,'Colour0':4,'Colour1':4}

@lru_cache(maxsize=1)
def shader_names():
 file=BRIDGE.parent/'ShadersGen9Conversion.xml';mapping={}
 if file.is_file():
  for node in ET.parse(file).getroot().findall('Item'):
   for key in ('Name','FileName'):
    name=node.findtext(key)
    if name:mapping['hash_'+format(joaat(name),'08X')]=name
 return mapping

def shader_name(value):
 key='hash_'+value[5:].upper() if isinstance(value,str) and value.lower().startswith('hash_') else value
 return shader_names().get(key,value)

def texture_path(folder,name):
 # Native sampler names may include a hashed dictionary prefix.
 base=str(name).replace('\\','/').split('/')[-1]
 return Path(folder)/(base+'.dds')
def geometry_meshes(xml,skeleton,source_name=None,lod='High'):
 root=ET.parse(xml).getroot();drawables=[root] if root.tag=='Drawable' else root.findall('Item');meshes=[]
 component=clothing_info(source_name or Path(xml).name).get('component','unknown')
 by_name={bone['name']:index for index,bone in enumerate(skeleton)}
 by_tag={bone['tag']:index for index,bone in enumerate(skeleton)}
 for di,drawable in enumerate(drawables):
  shaders=drawable.findall('ShaderGroup/Shaders/Item');source_bones=drawable.findall('Skeleton/Bones/Item')
  mapped_bones=[by_tag.get(integer(bone,'Tag'),by_name.get(bone.findtext('Name'),-1)) for bone in source_bones]
  # Recover preview-only influences from helper bones absent in the active rig.
  # Keep direct bindings separate so cycles in a source hierarchy cannot pick
  # up a fallback assigned while resolving a different bone.
  parents=[integer(bone,'ParentIndex',-1) for bone in source_bones]
  preview_bones=mapped_bones.copy()
  for index,target in enumerate(mapped_bones):
   if target>=0:continue
   parent=parents[index];visited={index}
   while 0<=parent<len(parents) and parent not in visited:
    if mapped_bones[parent]>=0:
     preview_bones[index]=mapped_bones[parent];break
    visited.add(parent);parent=parents[parent]
  chosen_lod=lod
  if not drawable.findall('DrawableModels'+chosen_lod+'/Item'):
   chosen_lod=next((level for level in ['High','Medium','Low','VeryLow']if drawable.findall('DrawableModels'+level+'/Item')),lod)
  for mi,model in enumerate(drawable.findall('DrawableModels'+chosen_lod+'/Item')):
   for gi,geo in enumerate(model.findall('Geometries/Item')):
    layout=geo.find('VertexBuffer/Layout');data=vertex_text(geo);indices=[int(x) for x in geo.findtext('IndexBuffer/Data','').split()]
    if layout is None or not indices:continue
    labels=[n.tag for n in layout];widths=[2 if n.startswith('TexCoord') else WIDTHS.get(n,4)for n in labels];columns={n:[]for n in labels};count=sum(widths)
    spans=[];offset=0
    for label,width in zip(labels,widths):
     spans.append((columns[label].extend,offset,offset+width));offset+=width
    for line in data.strip().splitlines():
     values=numbers(line)
     if len(values)!=count:raise ValueError('Unsupported vertex layout in '+str(xml))
     for extend,start,end in spans:extend(values[start:end])
    positions=columns.get('Position',[])
    if not positions:continue
    weights=columns.get('BlendWeights',[]);joints=columns.get('BlendIndices',[])
    # Prop dictionaries use attachment-local coordinates. Stray exported blend
    # channels do not make a skeletonless prop a body-skinned component. Also
    # honour an explicit non-skinned model even if a full ped rig was copied in.
    rigid_prop=component.startswith('p_')and(not source_bones or model.find('HasSkin')is not None and integer(model,'HasSkin')==0)
    if rigid_prop:weights=[];joints=[]
    cloth_scale=255 if weights and max(weights)>1 else 1;cloth_bindings={'ids':list(joints),'weights':[w/cloth_scale for w in weights]}if any(int(joints[i])==255 for i in range(2,len(joints),4))else None;bone_ids=[int(x) for x in geo.findtext('BoneIDs','').replace(',',' ').split()]
    if weights and joints and skeleton:
     byte_weights=max(weights)>1
     weights=[x/255 if byte_weights else x for x in weights]
     for v in range(0,len(weights),4):
      if cloth_bindings and int(cloth_bindings['ids'][v+2])==255:weights[v:v+4]=[1,0,0,0];continue
      total=sum(weights[v:v+4]);weights[v:v+4]=[x/total for x in weights[v:v+4]]if total else[1,0,0,0]
     mapped=[]
     for influence,joint in enumerate(joints):
      if cloth_bindings and int(cloth_bindings['ids'][influence//4*4+2])==255:mapped.append(0);continue
      j=int(joint);j=bone_ids[j]if 0<=j<len(bone_ids)else j
      if 0<=j<len(preview_bones):j=preview_bones[j]
      mapped.append(j if 0<=j<len(skeleton) else -1)
     for v in range(0,len(weights),4):
      if -1 not in mapped[v:v+4]:continue
      surviving=[weight if joint>=0 else 0 for joint,weight in zip(mapped[v:v+4],weights[v:v+4])]
      total=sum(surviving)
      weights[v:v+4]=[weight/total for weight in surviving] if total else [1,0,0,0]
      mapped[v:v+4]=[max(0,joint) for joint in mapped[v:v+4]] if total else [by_tag.get(0,0),0,0,0]
     joints=mapped
    elif not skeleton:weights=[];joints=[]
    shader_index=integer(geo,'ShaderIndex');shader=shaders[shader_index]if shader_index<len(shaders)else None
    meshes.append({'name':f'{Path(xml).name}:{di}:{mi}:{gi}','source':[di,mi,gi],'component':component,'positions':positions,'normals':columns.get('Normal'),'uvs':columns.get('TexCoord0'),'uvs1':columns.get('TexCoord1'),'uvs2':columns.get('TexCoord2'),'tangents':columns.get('Tangent'),'gtaColour0':columns.get('Colour0'),'gtaColour1':columns.get('Colour1'),'gtaColourEncoding':'byte','joints':joints,'weights':weights,'clothBindings':cloth_bindings,'indices':indices,'colour':'#dfbd9e'if component in('head','uppr','hand','teef')else'#6b7174','lod':chosen_lod,'_shader':ET.tostring(shader,encoding='unicode')if shader is not None else None})
 return meshes

def is_garment_design(name):
 return bool(re.fullmatch(r'cr_design_(?:[0-9a-f]{12}|(?:proj_)?[a-z0-9_]{1,18}_[0-9a-f]{8})',name or '',re.I))

def is_garment_cuff(name):
 return bool(re.fullmatch(r'cr_split_cuff_(?:sock|fabric)(?:_\d+)?',name or '',re.I))

def is_patterned_cuff(name):
 return bool(re.fullmatch(r'cr_split_cuff_fabric(?:_\d+)?',name or '',re.I))

def is_glove_body_skin(name):
 return (name or '').casefold().startswith('cr_glove_body_skin_')

def surface_sampler_names(shaders):
 return {Path(name.replace('\\','/')).name.casefold() for shader in shaders
         for node in shader.findall('Parameters/Item')
         if node.get('name') in ('BumpSampler','SpecSampler','DetailSampler')
         if (name:=node.findtext('Name'))}

def model_meshes(xml,texture_folder,skeleton,source_name=None,lod='High',texture_limit=2048,geometry=None,materials_only=False,*,external_textures=None,dictionaries=None):
 meshes=[];alpha_modes={}
 folder=Path(texture_folder);external_textures=external_textures or {};dictionaries=dictionaries or {}
 component=clothing_info(source_name or Path(xml).name).get('component','unknown')
 scene_model=Path(source_name or '').suffix.lower()=='.ydr'
 def texture_file(name):
  path=texture_path(folder,name)
  return external_textures.get(path.name.casefold(),path)
 def is_surface_map(name):
  return material_map_name(name) or Path(name).stem.casefold() in surface_names
 @lru_cache(maxsize=1)
 def diffuse_candidates():
  files={path.name.casefold():path for path in folder.glob('*.dds')}
  files.update(external_textures)
  return [files[name]for pattern in (component+'_diff_*_a_*.dds',component+'_diff_*_a.dds')for name in sorted(files)if Path(name).match(pattern) and not is_surface_map(name)]
 @lru_cache(maxsize=1)
 def diffuse_dictionaries():
  files={path.name.casefold():path for path in folder.glob('*.ytd.xml')}
  files.update(dictionaries)
  return [files[name]for name in sorted(files)if component in name]
 geometry=geometry if geometry is not None else geometry_meshes(xml,skeleton,source_name,lod)
 prepared=[(base,ET.fromstring(base['_shader'])if base.get('_shader')else None)for base in geometry]
 surface_names=surface_sampler_names(shader for _,shader in prepared if shader is not None)
 paths={texture_file(node.findtext('Name'))for _,shader in prepared if shader is not None for node in shader.findall('Parameters/Item')if node.get('name')in ('DiffuseSampler','DiffuseSampler2','BumpSampler','SpecSampler','DetailSampler')and node.findtext('Name')}
 images={}
 if len(paths)>1:
  jobs={path:_IMAGE_CONVERTERS.submit(image_uri,path,limit=texture_limit)for path in paths}
  images={path:future.result()for path,future in jobs.items()}
 def prepared_image(path,roughness=False,limit=texture_limit):
  path=Path(path)
  return images[path]if path in images and not roughness and limit==texture_limit else image_uri(path,roughness,limit)
 @lru_cache(maxsize=1)
 def external_diffuse():
  pattern=re.compile(re.escape(component)+r'_diff_\d{3,4}_[a-z](?:_.*)?\.dds$',re.I)
  candidates=[path for name,path in external_textures.items()if pattern.fullmatch(name) and not is_surface_map(name)]
  return candidates[0]if len(candidates)==1 else None
 diffuse_samplers={name for _,shader in prepared if shader is not None
                   for name in [shader.findtext("Parameters/Item[@name='DiffuseSampler']/Name")]
                   if name and not is_garment_design(name) and not is_garment_cuff(name) and not is_glove_body_skin(name)}
 @lru_cache(maxsize=1)
 def black_placeholder(path):
  try:
   with load_rgba_image(path)as texture:
    return max(texture.size)<=4 and texture.convert('RGB').getextrema()==((0,0),(0,0),(0,0))
  except (OSError,ValueError):
   return False
 for base,shader in prepared:
  diffuse=shader.findtext("Parameters/Item[@name='DiffuseSampler']/Name")if shader is not None else None
  bump=shader.findtext("Parameters/Item[@name='BumpSampler']/Name")if shader is not None else None
  image=None
  design_layer=is_garment_design(diffuse)
  fixed_colour=design_layer or is_garment_cuff(diffuse) or is_glove_body_skin(diffuse)
  embedded_only=fixed_colour and not is_patterned_cuff(diffuse)
  shared_sampler=bool(diffuse and bump and texture_path(folder,diffuse).name.casefold()==texture_path(folder,bump).name.casefold())
  normal_only=scene_model and shared_sampler
  # Some clothing shaders point both samplers at the color texture.
  shared_colour=shared_sampler and not scene_model and not material_map_name(texture_path(folder,diffuse).name)
  if diffuse and not normal_only and (fixed_colour or scene_model or shared_colour or not is_surface_map(texture_path(folder,diffuse).name)):
   path=texture_path(folder,diffuse) if embedded_only else texture_file(diffuse)
   image=prepared_image(path,limit=texture_limit)
   # Renumbered variants may carry the diffuse under a different name.
   # A single unambiguous clothing diffuse can replace the embedded default.
   if not scene_model and not fixed_colour and path.parent==folder and external_diffuse() and (
    len(diffuse_samplers)==1 or diffuse.casefold()=='black' and black_placeholder(path)):
    image=prepared_image(external_diffuse(),limit=texture_limit)or image
  if not image and not scene_model and not fixed_colour:
   candidates=diffuse_candidates()
   if candidates:image=prepared_image(candidates[0],limit=texture_limit)
  if not image and not scene_model and not fixed_colour:
   for dictionary in diffuse_dictionaries():
    textures=[node for node in ET.parse(dictionary).getroot().findall('Item') if not is_surface_map(node.findtext('Name','')+'.dds')]
    chosen=colour_texture_node(textures,(Path(dictionary).name.removesuffix('.ytd.xml').split('^')[-1],))
    if chosen is not None:
     name=Path(chosen.findtext('FileName','')).name
     image=prepared_image(external_textures.get(name.casefold(),folder/name),limit=texture_limit)
     if image:break
  if component=='hair' and image and shader is not None and shader_name(shader.findtext('Name')).startswith('ped_hair_'):
   # GTA's dyeable hair diffuse is packed material data, not RGB colour.
   # Use its strand-intensity channel as a neutral base for the chosen tint.
   image=hair_preview_image(image)
  surface={'lod':lod}
  if shader is not None:
   spec=shader.findtext("Parameters/Item[@name='SpecSampler']/Name")
   surface={'normalMap':prepared_image(texture_file(bump),limit=texture_limit)if bump and not shared_colour else None,'roughnessMap':prepared_image(texture_file(spec),False,texture_limit)if spec else None,'diffuseName':diffuse,'vertexLight':base.get('gtaColour0')if scene_model else None,'shaderName':shader_name(shader.findtext('Name')),'renderBucket':integer(shader,'RenderBucket')}
  surface['lod']=base['lod']
  if shader is not None:
   allowed={'bumpiness','detailSettings','specMapIntMask','specularIntensityMult','specularFalloffMult','specularFresnel','wetnessMultiplier','AlphaScale','HardAlphaBlend','TextureAlphaMask','DirtDecalMask','globalAnimUV0','globalAnimUV1'}
   surface['gameParameters']={node.get('name'):[float(node.get(axis,'0'))for axis in ('x','y','z','w')]for node in shader.findall('Parameters/Item')if node.get('name')in allowed}
   diffuse2=shader.findtext("Parameters/Item[@name='DiffuseSampler2']/Name")
   surface['secondaryImage']=prepared_image(texture_file(diffuse2),limit=texture_limit)if diffuse2 else None
   surface['normalEncoding']='gta-rg'
   surface['specularEncoding']='gta-packed'
   detail=shader.findtext("Parameters/Item[@name='DetailSampler']/Name")
   surface['detailMap']=prepared_image(texture_file(detail),limit=texture_limit)if detail else None

  order=shader.find("Parameters/Item[@name='orderNumber']")if shader is not None else None
  surface['orderNumber']=float(order.get('x','0'))if order is not None else 0
  surface['normalsOnly']=(surface.get('shaderName')or'').startswith('ped_hair_spiked')and surface['orderNumber']==1
  shader_label=(surface.get('shaderName')or'').lower()
  dirt_mask=shader_label.removesuffix('.sps')=='decal_dirt'
  beard_texture=component=='berd' and (shader_label.startswith('ped_hair_') or
      bool(re.search(r'(?:^|[\^\\/])berd_diff_',diffuse or '',re.I)))
  beard_cutout=False
  if (beard_texture or component=='decl' and not dirt_mask) and image:
   if image not in alpha_modes:alpha_modes[image]=image_alpha_mode(image)
   beard_cutout=beard_texture and alpha_modes[image] in ('cutout','blend')
  decal_opacity=component=='decl' and alpha_modes.get(image) in ('cutout','blend')
  alpha_shader=beard_cutout or decal_opacity or component=='hair'or bool(re.search(r'alpha|cutout|glass|decal|see.?through|blend',shader_label))
  if image:
   if beard_cutout:surface['alphaMode']='cutout'
   elif not alpha_shader:surface['alphaMode']='opaque'
   elif 'glass'in shader_label or dirt_mask or shader_label=='ped_alpha'and surface.get('renderBucket')==1:surface['alphaMode']='blend'
   else:
    if image not in alpha_modes:alpha_modes[image]=image_alpha_mode(image)
    surface['alphaMode']=alpha_modes[image]
  if shader is not None:
   power=shader.find("Parameters/Item[@name='specularPower']")
   if power is None and re.search(r'spec|metal|chrome|glass|reflect',shader_label):power=shader.find("Parameters/Item[@name='specularFalloffMult']")
   if power is not None:surface['roughness']=max(.12,min(.9,(2/(max(float(power.get('x','20')),1)+2))**.25))
  surface['alphaSemantic']='opacity'if alpha_shader else'material-mask'
  if not alpha_shader:surface['alphaMode']='opaque'
  elif not beard_cutout and shader_label=='ped_alpha' and surface.get('renderBucket')==1:surface['alphaMode']='blend'
  if 'glass'in shader_label:surface.update(alphaMode='blend',opacity=.32)
  if dirt_mask:surface.update(alphaMode='blend',alphaSemantic='opacity')
  values={key:value for key,value in base.items()if key not in ('_shader','hasCloth')and(not materials_only or key in ('name','source','component','colour','lod'))}
  meshes.append({**values,'image':image,**surface})
 return meshes

def prepared_geometry(shared,skeleton,source_name,lod,materials_only=False,*,typed=False):
 """Persist parsed, rig-mapped geometry independently of YTD and texture resolution."""
 import preview_packet
 shared=Path(shared);version=4 if clothing_info(source_name or '').get('component','').startswith('p_')else 3;key=hashlib.sha256(json.dumps([version,shared.name,skeleton,source_name,lod],sort_keys=True,separators=(',',':')).encode()).hexdigest()
 binary=shared/('geometry-v'+str(version)+'-'+key+'.bin');metadata=binary.with_suffix('.json')
 with cache_lock(binary):
  try:
   manifest=json.loads(metadata.read_text('utf-8'))
   if manifest.get('key')!=key or not binary.is_file():raise ValueError('Incomplete geometry cache')
   geometry=manifest['meshes']if materials_only else preview_packet.decode(binary.read_bytes(),typed=typed)
  except (OSError,ValueError,KeyError,TypeError):
   meshes=geometry_meshes(shared/'clothing.ydd.xml',skeleton,source_name,lod)
   def reject_texture(*args):raise ValueError('Geometry cache contains a texture')
   packed=preview_packet.encode(meshes,reject_texture)
   descriptors=[{**{k:m.get(k)for k in ('name','source','component','colour','lod','_shader')},'hasCloth':bool(m.get('clothBindings'))}for m in meshes]
   preview_packet.atomic_bytes(binary,packed);preview_packet.atomic_bytes(metadata,json.dumps({'key':key,'meshes':descriptors},separators=(',',':')).encode())
   geometry=descriptors if materials_only else preview_packet.decode(packed,typed=typed)
 return key,geometry


def build_defaults(genders=("male","female")):
 clips=json.loads((DEFAULTS/'clips.json').read_text())if(DEFAULTS/'clips.json').is_file()else[]
 for gender,prefix in [('male','mp_m'),('female','mp_f')]:
  if gender not in genders:continue
  folder=DEFAULTS/gender;skeleton=read_skeleton(folder/(prefix+'_freemode_01.yft.xml'));meshes=[]
  for component in ['head','uppr','lowr','feet','jbib','hair']:
   choices=sorted(p for p in folder.glob(component+'_000_*.ydd.xml') if '_1.ydd'not in p.name)
   if choices:meshes+=model_meshes(choices[0],folder,skeleton)
  motion=[clip for clip in clips if ('move_m@' in clip['dictionary'] or 'celebrationmale' in clip['dictionary'])] if gender=='male' else [clip for clip in clips if 'move_f@' in clip['dictionary'] or 'celebrationfemale' in clip['dictionary']]
  dance=[dict(c,name='dance') for c in clips if 'podium_dancers' in c['dictionary'] and ('_male' if gender=='male' else '_female') in c['name']]
  motion=[c for c in motion if c['name'] in ('idle','walk','run','sprint','wave')]+dance[:1]
  result={'format':'clothroom-native/1','cacheVersion':15,'name':prefix+'_freemode_01','gender':gender,'skeleton':skeleton,'meshes':meshes,'animations':motion,'offset':.97,'edition':'Legacy'}
  target=folder/'character.json';temporary=target.with_suffix('.tmp')
  temporary.write_text(json.dumps(result,separators=(',',':')),encoding='utf-8');temporary.replace(target);print(gender,len(skeleton),'bones',len(meshes),'meshes',len(motion),'clips')

if __name__=='__main__':build_defaults()


@lru_cache(maxsize=4)
def default_rig(gender):
 prefix='mp_m'if gender=='male'else'mp_f'
 source=DEFAULTS/gender/(prefix+'_freemode_01.yft.xml')
 if not source.is_file():ensure_defaults(gender)
 return {'skeleton':read_skeleton(source),'offset':.97}


def decoded_model(source,cache_root,*,content_digest=None):
 """Share the expensive native decode between genders and texture variations.
 Copies are deliberately independent: YTD extraction may overwrite embedded DDS.
 """
 import shutil,tempfile
 source=Path(source)
 if content_digest is None:
  with source.open('rb') as model:content_digest=hashlib.file_digest(model,'sha256').hexdigest()
 identity=content_digest
 folder=Path(cache_root)/'decoded-models-v1'/identity
 with cache_lock(folder):
  if not(folder/'.ready').is_file():
   folder.parent.mkdir(parents=True,exist_ok=True)
   with tempfile.TemporaryDirectory(prefix='decode-',dir=folder.parent)as temporary:
    stage=Path(temporary);shutil.copyfile(source,stage/'clothing.ydd');bridge('decode',stage/'clothing.ydd',stage)
    if not(stage/'clothing.ydd.xml').is_file():raise ValueError('Native model decode produced no geometry')
    (stage/'clothing.ydd').unlink()
    if not folder.exists():
     (stage/'.ready').write_text('1')
     try:stage.rename(folder)
     except OSError:
      if not (folder/'.ready').is_file():raise
    elif not (folder/'.ready').is_file():
     shutil.copytree(stage,folder,dirs_exist_ok=True);(folder/'.ready').write_text('1')
 return folder


def copy_decoded_model(shared,folder,xml_name='clothing.ydd.xml'):
 import shutil
 # Only the decode outputs are immutable. Geometry caches in this directory
 # may be writing or replacing temporary files while another preview starts.
 for texture in shared.glob('*.dds'):
  shutil.copyfile(texture,folder/texture.name)
 shutil.copyfile(shared/'clothing.ydd.xml',folder/xml_name)


def direct_thumbnail_geometry(source,cache_root,skeleton,source_name,lod,content_digest):
 import native_worker,preview_packet,shutil,tempfile
 component=clothing_info(source_name or '').get('component','unknown')
 if not content_digest:return None
 rig=[{'tag':bone['tag'],'name':bone['name']} for bone in skeleton]
 key=hashlib.sha256(json.dumps([content_digest,rig,component,lod],separators=(',',':')).encode()).hexdigest()
 shared=Path(cache_root)/'direct-model-v1'/key
 with cache_lock(shared):
  try:
   return key,shared,preview_packet.decode((shared/'geometry.bin').read_bytes(),typed=True)
  except (OSError,ValueError,KeyError,TypeError):pass
  shared.parent.mkdir(parents=True,exist_ok=True)
  with tempfile.TemporaryDirectory(dir=shared.parent,prefix='direct-') as directory:
   stage=Path(directory)
   try:
    if native_worker.decode(BRIDGE,source,stage,{'bones':rig,'component':component,'lod':lod}) is None:return None
    geometry=preview_packet.decode((stage/'geometry.bin').read_bytes(),typed=True)
   except (OSError,ValueError,RuntimeError,KeyError,TypeError):return None
   shared.mkdir(exist_ok=True)
   for texture in stage.glob('*.dds'):shutil.copyfile(texture,shared/texture.name)
   (stage/'geometry.bin').replace(shared/'geometry.bin')
   return key,shared,geometry


def decoded_texture_dictionary(source,cache_root):
 import shutil,tempfile
 shared=Path(cache_root)/'decoded-textures-v1'/source.name
 metadata=shared/'texture.ytd.xml'
 with cache_lock(shared):
  if not metadata.is_file():
   shared.parent.mkdir(parents=True,exist_ok=True)
   with tempfile.TemporaryDirectory(dir=shared.parent,prefix='texture-')as temporary:
    stage=Path(temporary);texture=stage/'texture.ytd'
    shutil.copyfile(source,texture);bridge('decode',texture,stage);texture.unlink()
    if not (stage/metadata.name).is_file():raise ValueError('Texture dictionary decode produced no metadata')
    if shared.exists():
     for dds in stage.glob('*.dds'):dds.replace(shared/dds.name)
     (stage/metadata.name).replace(metadata)
    else:stage.rename(shared)
 return shared,metadata


def preview_model(source,cache,gender,companions=(),source_name=None,lod='High',cloth=None,ped_data=None,texture_limit=2048,materials_only=False,*,typed=False,content_digest=None,timings=None):
 started=time.perf_counter()
 def stage(name):
  nonlocal started
  if timings is not None:
   now=time.perf_counter();timings[name]=(now-started)*1000;started=now
 work_progress.update('Decoding model',0,len(companions)+3)
 folder=Path(cache);folder.mkdir(parents=True,exist_ok=True)
 shared_textures=bool(content_digest) and all(re.fullmatch(r'[a-f0-9]{64}',Path(path).name) for _,path in companions)
 marker=folder/'.direct-textures-ready'
 direct=None
 if typed and texture_limit==512 and not materials_only and not cloth:
  default=ped_data or default_rig(gender)
  direct=direct_thumbnail_geometry(source,folder.parent,default['skeleton'],source_name,lod,content_digest)
 if direct:
  import shutil
  geometry_key,shared,geometry=direct
  if not shared_textures and not marker.is_file() and not (folder/'clothing.ydd.xml').is_file():
   for texture in shared.glob('*.dds'):shutil.copyfile(texture,folder/texture.name)
   marker.touch()
 else:
  shared=decoded_model(source,folder.parent,content_digest=content_digest)
  if not shared_textures and not (folder/'clothing.ydd.xml').is_file():
   if marker.is_file():
    import shutil
    shutil.copyfile(shared/'clothing.ydd.xml',folder/'clothing.ydd.xml')
   else:copy_decoded_model(shared,folder)
 work_progress.update('Model decoded',1,len(companions)+3)
 stage('direct-geometry' if direct else 'model-decode')
 external_textures={};dictionaries={}
 for texture_index,(name,path) in enumerate(companions):
  work_progress.update('Decoding texture dictionaries',texture_index+1,len(companions)+3)
  safe=Path(name).name
  if shared_textures:
   decoded,metadata=decoded_texture_dictionary(Path(path),folder.parent)
   external_textures.update((texture.name.casefold(),texture) for texture in decoded.glob('*.dds'))
   dictionaries[(safe+'.xml').casefold()]=metadata
  else:
   target=folder/safe
   if not target.is_file():target.write_bytes(Path(path).read_bytes());bridge('decode',target,folder)
 stage('texture-decode')
 if not direct:default=ped_data or default_rig(gender)
 work_progress.update('Preparing geometry',len(companions)+1,len(companions)+3)
 if not direct:geometry_key,geometry=prepared_geometry(shared,default['skeleton'],source_name,lod,materials_only,typed=typed)
 stage('geometry')
 work_progress.update('Preparing materials',len(companions)+2,len(companions)+3)
 geometry_key=hashlib.sha256((geometry_key+json.dumps(default['offset'])).encode()).hexdigest()
 if any(m.get('clothBindings')or m.get('hasCloth')for m in geometry)and not cloth:raise ValueError('This garment uses cloth control vertices. Import and link its matching YLD physics file.')
 meshes=model_meshes(shared/'clothing.ydd.xml',shared if shared_textures else folder,default['skeleton'],source_name,lod,texture_limit,geometry,materials_only,external_textures=external_textures,dictionaries=dictionaries)
 stage('materials')
 if materials_only:return {'format':'clothroom-materials/1','geometryKey':geometry_key,'meshes':meshes}
 if any(m.get('clothBindings')for m in meshes)and not cloth:raise ValueError('This garment uses cloth control vertices. Import and link its matching YLD physics file.')
 return {'cloth':cloth,'geometryKey':geometry_key,'format':'clothroom-native/1','name':'Clothing','gender':gender,'skeleton':default['skeleton'],'meshes':meshes,'offset':default['offset'],'animations':[]}


def clothing_info(name):
 name=Path(name).name;base=name.split('^')[-1];match=re.match(r'^(p_head|p_eyes|p_ears|p_lwrist|p_rwrist|[a-z]+)_(diff_)?(\d{3,4})(?:_([a-z]))?',base,re.I)
 return {'component':match[1].lower()if match else base.split('_')[0],'number':match[3]if match else'000','letter':match[4].lower()if match and match[2]and match[4]else None,'prefix':name.rsplit('^',1)[0]+'^'if'^'in name else''}

def companion_textures(name,assets,all_variants=False):
 stem=Path(name).stem.casefold()
 exact=[a for a in assets if Path(a['name']).suffix.lower()=='.ytd' and Path(a['name']).stem.casefold()==stem]
 if exact:return exact
 info=clothing_info(name);result=[]
 for a in assets:
  other=clothing_info(a['name'])
  if a['name'].lower().endswith('.ytd')and other['component']==info['component']and other['number']==info['number']and(other['prefix'].casefold()==info['prefix'].casefold())and(all_variants or other['letter']=='a'):result.append(a)
 return sorted(result,key=lambda a:a['name'].casefold())

def ordered_texture_variations(item,textures):
 ranks={name:index for index,name in enumerate(item.get('textureSlotOrder') or [])}
 return sorted(textures,key=lambda asset:ranks.get(asset['name'],len(ranks)))


def material_map_name(name):
 """Recognize conventional names for maps that are separate from color."""
 tokens=re.split(r'[^a-z0-9]+',Path(name).stem.casefold())
 return any(token in {'normal','normals','normalmap','bump','bumpmap','spec','specular','roughness',
                      'gloss','glossiness','metallic','metalness','heightmap','occlusion','ao','orm','rma'}
            for token in tokens)


def colour_texture_node(nodes,preferred=()):
 candidates=[node for node in nodes if node.findtext('FileName')
             and not is_garment_design(node.findtext('Name'))
             and not is_garment_cuff(node.findtext('Name'))
             and not is_glove_body_skin(node.findtext('Name'))
             and not material_map_name(node.findtext('Name',''))
             and not material_map_name(node.findtext('FileName',''))
             and not re.search(r'NORMAL|BUMP|SPECULAR|ROUGHNESS|METALLIC',node.findtext('Usage',''),re.I)]
 names={node.findtext('Name','').casefold():node for node in candidates}
 atlas=[node for name,node in names.items()if re.fullmatch(r'cr_atlas_[a-z0-9]{1,12}_diff',name)]
 if len(atlas)==1:return atlas[0]
 for name in preferred:
  if name.casefold() in names:return names[name.casefold()]
 return next((node for node in candidates if 'diff' in node.findtext('Name','').casefold()
              or node.findtext('Usage','')=='DIFFUSE'),candidates[0] if len(candidates)==1 else None)


def fit_point(values,fit,offset=.97,normal=False,*,attachment_local=False):
 import math
 position=fit.get('position',[0,0,0]);rotation=fit.get('rotation',[0,0,0]);scale=fit.get('scale',[1,1,1]);x,y,z=values
 if attachment_local:offset=0
 else:x,y,z=x,z,-y
 if normal:x,y,z=x/scale[0],y/scale[1],z/scale[2]
 else:x,y,z=x*scale[0],(y+offset)*scale[1],z*scale[2]
 cx,cy,cz=[math.cos(a)for a in rotation];sx,sy,sz=[math.sin(a)for a in rotation]
 x,y=x*cz-y*sz,x*sz+y*cz;x,z=x*cy+z*sy,-x*sy+z*cy;y,z=y*cx-z*sx,y*sx+z*cx
 if normal:
  length=math.sqrt(x*x+y*y+z*z)or 1
  return [x/length,y/length,z/length] if attachment_local else [x/length,-z/length,y/length]
 if attachment_local:return [x+position[0],y+position[1],z+position[2]]
 return[x+position[0],-z-position[2],y+position[1]-offset]

def dds_with_mips(image,pixel_format='DXT5',*,independent_channels=False):
 import struct
 image=image.convert('RGBA');chunks=[];header=None;levels=0
 while True:
  out=io.BytesIO()
  if pixel_format=='A8':
   image.getchannel('A').save(out,format='DDS')
   data=bytearray(out.getvalue())
   struct.pack_into('<8I',data,76,32,2,0,8,0,0,0,255)
  elif pixel_format=='ATI2':
   image.convert('RGB').save(out,format='DDS',pixel_format='BC5')
   data=bytearray(out.getvalue())
   data[84:88]=b'ATI2'
   del data[128:148] # Replace the DX10 extension with the legacy BC5 FourCC.
  else:
   image.save(out,format='DDS',pixel_format=None if pixel_format in ('A8R8G8B8','A8B8G8R8') else pixel_format)
   data=out.getvalue()
   if pixel_format=='A8B8G8R8':
    header_rgba=bytearray(data[:128])
    struct.pack_into('<III',header_rgba,92,0xFF,0xFF00,0xFF0000)
    data=header_rgba+image.tobytes()
  if header is None:header=bytearray(data[:128])
  chunks.append(data[128:]);levels+=1
  if image.width==1 and image.height==1:break
  mip_size=(max(1,image.width//2),max(1,image.height//2))
  if independent_channels:
   # Packed material maps use alpha as a data channel, independent of RGB.
   image=Image.merge('RGBA',[channel.resize(mip_size,Image.Resampling.LANCZOS)for channel in image.split()])
  else:image=image.resize(mip_size,Image.Resampling.LANCZOS)
 struct.pack_into('<I',header,8,struct.unpack_from('<I',header,8)[0]|0x20000);struct.pack_into('<I',header,28,levels);struct.pack_into('<I',header,108,0x401008)
 return bytes(header)+b''.join(chunks),levels

def bake_model(source,name,cache,gender,companions,edits,fit,image_path=None,tint="#ffffff",*,component=None,deform=None):
 with cache_lock(cache):
  return _bake_model(source,name,cache,gender,companions,edits,fit,image_path,tint,component,deform)

def _bake_model(source,name,cache,gender,companions,edits,fit,image_path,tint,component,deform):
 import math
 folder=Path(cache);folder.mkdir(parents=True,exist_ok=True);original=folder/'clothing.ydd';original.write_bytes(Path(source).read_bytes())
 target=folder/'compiled';target.mkdir(exist_ok=True);textures={}
 geometry_changed=bool(edits) or deform is not None or any(list((fit or {}).get(key,default))!=default for key,default in [('position',[0,0,0]),('rotation',[0,0,0]),('scale',[1,1,1])])
 if not geometry_changed:(target/'clothing.ydd').write_bytes(original.read_bytes())
 else:
  bridge('decode',original,folder)
  tree=ET.parse(folder/'clothing.ydd.xml');root=tree.getroot();mesh_index=0;offset=.97
  prepare=getattr(deform,'prepare',None)
  if prepare is not None:
   import numpy as np
  for drawable in root.findall('Item'):
   if prepare is not None:
    reference=[]
    for level in ('High','Medium','Low','VeryLow'):
     geometries=drawable.findall('DrawableModels'+level+'/Item/Geometries/Item')
     if not geometries:continue
     for geometry in geometries:
      layout=geometry.find('VertexBuffer/Layout')
      if layout is None or not len(layout) or layout[0].tag!='Position':continue
      reference.extend(numbers(line)[:3] for line in vertex_text(geometry).strip().splitlines())
     break
    prepare(np.asarray(reference).reshape(-1,3))
   all_positions=[]
   for level in ('DrawableModelsHigh','DrawableModelsMedium','DrawableModelsLow','DrawableModelsVeryLow'):
    for model in drawable.findall(level+'/Item'):
     attachment_local=(component or clothing_info(name)['component']).startswith('p_') and (not drawable.findall('Skeleton/Bones/Item') or integer(model,'HasSkin')==0)
     for geo in model.findall('Geometries/Item'):
      layout=[n.tag for n in geo.find('VertexBuffer/Layout')];widths=[2 if n.startswith('TexCoord')else WIDTHS.get(n,4)for n in layout];start={};cursor=0
      for label,width in zip(layout,widths):start[label]=cursor;cursor+=width
      rows=[numbers(line)for line in vertex_text(geo).strip().splitlines()];position_offset=start.get('Position',0)
      change=edits[mesh_index]if level=='DrawableModelsHigh'and edits and mesh_index<len(edits)else None
      if level=='DrawableModelsHigh':mesh_index+=1
      if change is not None and len(change)!=len(rows)*3:raise ValueError('The edited vertex count does not match the native model')
      positions=[]
      for index,row in enumerate(rows):
       point=change[index*3:index*3+3]if change is not None else row[position_offset:position_offset+3];point=fit_point(point,fit,offset,attachment_local=attachment_local);row[position_offset:position_offset+3]=point;positions.append(point)
       if 'Normal'in start:
        at=start['Normal'];row[at:at+3]=fit_point(row[at:at+3],fit,offset,True,attachment_local=attachment_local)
      if deform is not None and 'Normal' in start:
       at=start['Normal']
       indices=[int(index) for index in geo.findtext('IndexBuffer/Data','').split()]
       positions=deform(positions,[row[at:at+3] for row in rows],indices)
       for row,point in zip(rows,positions):row[position_offset:position_offset+3]=point
      if change is not None and 'Normal'in start:
       sums=[[0.0,0.0,0.0]for _ in rows];indices=[int(x)for x in geo.findtext('IndexBuffer/Data','').split()]
       for k in range(0,len(indices)-2,3):
        a,b,c=indices[k:k+3];p0,p1,p2=positions[a],positions[b],positions[c];u=[p1[j]-p0[j]for j in range(3)];v=[p2[j]-p0[j]for j in range(3)];normal=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
        for vertex in (a,b,c):
         for j in range(3):sums[vertex][j]+=normal[j]
       for row,normal in zip(rows,sums):
        length=math.sqrt(sum(x*x for x in normal))or 1;at=start['Normal'];row[at:at+3]=[x/length for x in normal]
      vertex_data(geo).text='\n'+'\n'.join(' '.join(format(float(value),'.9g')for value in row)for row in rows)+'\n';all_positions.extend(positions)
      if positions:
       for label,fn in [('BoundingBoxMin',min),('BoundingBoxMax',max)]:
        child=geo.find(label)
        if child is not None:
         for j,axis in enumerate('xyz'):child.set(axis,str(fn(p[j]for p in positions)))
   if all_positions:
    lo=[min(p[j]for p in all_positions)for j in range(3)];hi=[max(p[j]for p in all_positions)for j in range(3)];center=[(a+b)/2 for a,b in zip(lo,hi)]
    for label,values in [('BoundingBoxMin',lo),('BoundingBoxMax',hi),('BoundingSphereCenter',center)]:
     child=drawable.find(label)
     if child is not None:
      for axis,value in zip('xyz',values):child.set(axis,str(value))
    radius=drawable.find('BoundingSphereRadius')
    if radius is not None:radius.set('value',str(math.sqrt(sum((a-b)**2 for a,b in zip(hi,center)))))
  # The XML encoder requires every embedded texture beside its XML file.
  # Rehydrate external dictionary dependencies only for actual geometry edits.
  missing=[]
  for texture in root.findall('.//TextureDictionary/Item'):
   relative=texture.findtext('FileName','').replace('\\','/');destination=(folder/relative).resolve()
   if not destination.is_relative_to(folder.resolve()):raise ValueError('Invalid embedded texture path')
   if relative and not destination.is_file():missing.append((relative,destination))
  if missing:
   import shutil
   for companion in companions:
    dependency=folder/'dependencies'/str(companion['id']);dependency.mkdir(parents=True,exist_ok=True)
    source_texture=dependency/Path(companion['name']).name;shutil.copyfile(companion['path'],source_texture);bridge('decode',source_texture,dependency)
   for relative,destination in missing:
    candidate=next((file for file in folder.rglob('*.dds')if file.name.lower()==Path(relative).name.lower()),None)
    if candidate is None:raise ValueError('Cannot compile edited geometry: missing embedded texture '+Path(relative).name+'. Import its texture dictionary and retry.')
    destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(candidate,destination)
  tree.write(folder/'clothing.ydd.xml',encoding='utf-8',xml_declaration=True);bridge('encode',folder/'clothing.ydd.xml',target)

 if image_path or tint.lower()!="#ffffff":
  if not companions:raise ValueError('A native YTD texture variation is required before painted textures can be compiled')
  for texture in companions[:1]:
   tex_folder=folder/'texture';tex_folder.mkdir(exist_ok=True);tex_name=Path(texture['name']).name;tex_source=tex_folder/tex_name;tex_source.write_bytes(Path(texture['path']).read_bytes());bridge('decode',tex_source,tex_folder);tex_xml=tex_folder/(tex_name+'.xml');tex_tree=ET.parse(tex_xml);nodes=tex_tree.getroot().findall('Item');item=colour_texture_node(nodes,(Path(tex_name).stem.split('^')[-1],))
   if item is None:raise ValueError('No color texture was found in this dictionary')
   input_image=image_path
   if not input_image:
    filename=item.findtext('FileName');input_image=tex_folder/Path(filename).name
   with Image.open(input_image)as opened:
    image=opened.convert('RGBA')
    if tint.lower()!='#ffffff':
     from PIL import ImageChops,ImageColor
     image=ImageChops.multiply(image,Image.new('RGBA',image.size,ImageColor.getrgb(tint)+(255,)))
    if image.width>4096 or image.height>4096:raise ValueError('Native textures are limited to 4096 pixels per side')
    raw,mips=dds_with_mips(image);(tex_folder/'painted.dds').write_bytes(raw)
    for tag,value in [('Width',image.width),('Height',image.height),('MipLevels',mips)]:item.find(tag).set('value',str(value))
   item.find('Format').text='D3DFMT_DXT5';item.find('FileName').text='painted.dds';tex_tree.write(tex_xml,encoding='utf-8',xml_declaration=True);bridge('encode',tex_xml,target);textures[texture['id']]=(target/tex_name).read_bytes()
 return (target/'clothing.ydd').read_bytes(),textures


def find_game_installation():
 override=globals().get('GAME_OVERRIDE')
 if override and (Path(override)/'GTA5.exe').is_file() and (Path(override)/'x64v.rpf').is_file():return Path(override)
 import os
 settings=APP_HOME/'workspace'/'settings.json'
 if settings.is_file():
  try:
   path=Path(json.loads(settings.read_text('utf-8')).get('game',''))
   if (path/'GTA5.exe').is_file():return path
  except(ValueError,OSError):pass
 candidates=[]
 for letter in 'CEFDGX':
  drive=Path(letter+':/')
  if not drive.exists():continue
  for relative in ['Grand Theft Auto V Legacy','Grand Theft Auto V','Steam/steamapps/common/Grand Theft Auto V Legacy','Steam/steamapps/common/Grand Theft Auto V','Program Files/Rockstar Games/Grand Theft Auto V','Program Files/Epic Games/GTAV','Program Files (x86)/Steam/steamapps/common/Grand Theft Auto V Legacy','Program Files (x86)/Steam/steamapps/common/Grand Theft Auto V']:
   candidates.append(drive/relative)
  for library_file in [drive/'Steam'/'steamapps'/'libraryfolders.vdf',drive/'Program Files (x86)'/'Steam'/'steamapps'/'libraryfolders.vdf']:
   if library_file.is_file():
    for library in re.findall(r'"path"\s+"([^"]+)"',library_file.read_text('utf-8',errors='replace')):
     base=Path(library.replace('\\\\','\\'))/'steamapps'/'common'
     candidates.extend(base/name for name in ['Grand Theft Auto V Legacy','Grand Theft Auto V'])
 for path in candidates:
  if(path/'GTA5.exe').is_file()and(path/'x64v.rpf').is_file():return path
 return None

def ensure_defaults(gender=None):
 genders=(gender,) if gender else ('male','female')
 with cache_lock(DEFAULTS):
  rebuild=[]
  extract=[]
  for current in genders:
   target=DEFAULTS/current/'character.json'
   if not target.is_file():
    extract.append(current)
   else:
    with target.open('r',encoding='utf-8') as stream:
     if not re.search(r'"cacheVersion"\s*:\s*15\s*[,}]',stream.read(256)):
      rebuild.append(current)
  if not extract and not rebuild:return
  if extract:
   game=find_game_installation()
   if game is None:raise ValueError('GTA V Legacy was not found. Use --game with its installation folder to load the default characters.')
   DEFAULTS.mkdir(parents=True,exist_ok=True)
   command='peds' if len(extract)==2 else 'peds-'+extract[0][0]
   with ThreadPoolExecutor(max_workers=2) as pool:
    peds=pool.submit(bridge,command,game,DEFAULTS)
    if not (DEFAULTS/'clips.json').is_file():
     pool.submit(bridge,'animations',game,DEFAULTS).result()
    peds.result()
   (DEFAULTS.parent/'settings.json').write_text(json.dumps({'game':str(game),'edition':'Legacy'},indent=2),encoding='utf-8')
  build_defaults((*extract,*rebuild))


def joaat(value):
 result=0
 for byte in value.lower().encode():
  result=(result+byte)&0xffffffff;result=(result+(result<<10))&0xffffffff;result^=result>>6
 result=(result+(result<<3))&0xffffffff;result^=result>>11
 return (result+(result<<15))&0xffffffff

def dressing_room():
 folder=DEFAULTS.parent/'michael-room';target=folder/'room.json'
 if target.is_file():
  try:
   with target.open('r',encoding='utf-8')as stream:header=stream.read(256)
   if re.search(r'"cacheVersion"\s*:\s*17\s*[,}]',header):return target
   cached=json.loads(target.read_text('utf-8'))
   if cached.get('cacheVersion')==17:return target
   if cached.get('cacheVersion')in(7,8,9)and not(folder/'room-catalog.json').is_file():
    from room_geometry import isolate
    isolated=isolate(cached);temporary=target.with_suffix('.tmp');temporary.write_text(json.dumps(isolated,separators=(',',':')),encoding='utf-8');temporary.replace(target);return target
  except (OSError,ValueError):pass
 game=find_game_installation()
 extracted=(folder/'room-catalog.json').is_file()and(folder/'v_int_44.ytyp.xml').is_file()
 if not extracted and game is None:raise ValueError('GTA V Legacy is required to extract Michael’s wardrobe room')
 folder.mkdir(parents=True,exist_ok=True)
 if not(folder/'room-catalog.json').is_file()or not(folder/'v_int_44.ytyp.xml').is_file():bridge('room',game,folder)
 root=ET.parse(folder/'v_int_44.ytyp.xml').getroot()
 mlo=next(m for m in root.findall("archetypes/Item[@type='CMloArchetypeDef']")if any(r.findtext('name')=='V_Michael_1_M_Ward'for r in m.findall('rooms/Item')))
 room=next(r for r in mlo.findall('rooms/Item')if r.findtext('name')=='V_Michael_1_M_Ward');entities=mlo.findall('entities/Item');room_index=mlo.findall('rooms/Item').index(room)
 default_set=next(s for s in mlo.findall('entitySets/Item')if s.findtext('name')=='v_michael_m_items');extra=[e for location,e in zip(map(int,default_set.findtext('locations').split()),default_set.findall('entities/Item'))if location==room_index];extra_indices=list(range(len(entities),len(entities)+len(extra)));entities+=extra
 catalog=json.loads((folder/'room-catalog.json').read_text('utf-8'));models={f'hash_{joaat(Path(e["Name"]).stem):08X}':e['Name'] for e in catalog};objects=[]
 shell_hashes={f'hash_{joaat(name):08X}'for name in ['v_44_shell','v_44_shell_dt','v_44_shell2']}
 for index in list(map(int,room.findtext('attachedObjects').split()))+extra_indices+[i for i,e in enumerate(entities)if e.findtext('archetypeName')in shell_hashes]:
  entity=entities[index];name=models.get(entity.findtext('archetypeName'))
  if not name or 'wrefl' in name:continue
  meshes=model_meshes(folder/(name+'.xml'),folder,[],name)
  for mesh in meshes:mesh['joints']=[];mesh['weights']=[]
  objects.append({'name':name,'position':vector(entity,'position'),'rotation':vector(entity,'rotation','xyzw'),'scale':[float(entity.find('scaleXY').get('value'))]*2+[float(entity.find('scaleZ').get('value'))],'meshes':meshes})
 # Center of the circular rug geometry (tl_V_Michael_rug_lounge2), transformed
 # by v_44_1_mast_wadeca's placement. The drawable origin is off to one side.
 textures={}
 for obj in objects:
  for mesh in obj['meshes']:
   for key in ('image','normalMap','roughnessMap'):
    data=mesh.get(key)
    if data:
     identity=hashlib.sha256(data.encode()).hexdigest();textures[identity]=data;mesh[key]=identity
 result={'format':'clothroom-room/1','cacheVersion':7,'name':'Michael’s wardrobe','origin':[-4.0911654,1.7353735,4.5773],'objects':objects,'textures':textures,'source':'GTA V Legacy / x64h.rpf / v_int_44.rpf','room':'V_Michael_1_M_Ward'}
 from room_geometry import isolate
 result=isolate(result)
 temporary=target.with_suffix('.tmp');temporary.write_text(json.dumps(result,separators=(',',':')),encoding='utf-8');temporary.replace(target);return target

BODY_COMPONENTS=('head','berd','hair','uppr','lowr','hand','feet','teef','accs','task','decl','jbib')
BODY_PROPS=('p_head','p_eyes','p_ears','p_lwrist','p_rwrist')
_BODY_OPTIONS={}

def body_options(gender,subset=None):
 if gender not in ('male','female'):raise ValueError('Unknown character')
 import stock_assets
 catalog=stock_assets.catalog() if subset is None else subset
 cached=_BODY_OPTIONS.get(gender) if subset is None else None
 if cached and cached[0] is catalog:return cached[1]
 result={c:[]for c in (*BODY_COMPONENTS,*BODY_PROPS)};seen=set()
 for entry in catalog['models']:
  component=entry['component']
  if entry['gender']!=gender or component not in result:continue
  value=entry['drawable']if entry['baseGame'] else 'stock:'+entry['id']
  key=(component,str(value))
  if key in seen:continue
  seen.add(key);result[component].append({'value':value,'label':('Base game'if entry['baseGame']else entry['collection'])+' · '+str(entry['drawable']),'id':entry['id'],'base':entry['baseGame'],'lod':entry.get('lod'),'texturesUsable':entry.get('texturesUsable',True)})
 for entries in result.values():entries.sort(key=lambda e:(not e['base'],e['label'].rsplit(' · ',1)[0],int(e['label'].rsplit(' · ',1)[1])))
 if subset is None:_BODY_OPTIONS[gender]=(catalog,result)
 return result

def appearance_defaults(prepare=False):
 import stock_assets
 if prepare:
  with ThreadPoolExecutor(max_workers=1) as pool:
   base=pool.submit(ensure_defaults,"male")
   models=stock_assets.startup_catalog()['models']
   base.result()
 else:
  models=stock_assets.startup_catalog()['models']
 result={}
 for gender,prefix in [('male','mp_m_freemode_01'),('female','mp_f_freemode_01')]:
  parts={'uppr':15,'head':45 if gender=='female'else 44,'hair':0,'jbib':-1,**{c:-1 for c in ['berd','hand','teef','accs','task','decl']}}
  targets=[('feet',prefix+('_male_apt01'if gender=='male'else'_female_apt01'),1)]
  if gender=='female':
   beach=prefix+'_female_freemode_beach'
   targets.extend([('jbib',beach,2),('lowr',beach,1)])
  else:
   targets.append(('lowr',prefix+'_mp_m_valentines_02',1))
  for component,collection,drawable in targets:
   entry=next((e for e in models if e['gender']==gender and e['component']==component and e['collection']==collection and e['drawable']==drawable),None)
   parts[component]='stock:'+entry['id']if entry else 15 if component=='lowr'else -1
  result[gender]=parts
 return result


def body_catalog(gender):
 return {c:[o['value']for o in options if o['base']]for c,options in body_options(gender).items()if c in BODY_COMPONENTS}

def body_character(gender,parts,as_path=False):
 if gender not in ('male','female'):raise ValueError('Unknown character')
 if not isinstance(parts,dict)or set(parts)-set(BODY_COMPONENTS):raise ValueError('Invalid body components')
 import stock_assets
 ensure_defaults(gender)
 subset=stock_assets.body_selection_catalog(gender,parts,stock_assets.startup_catalog())
 options=body_options(gender,subset)
 catalog_file=DEFAULTS.parent/'stock'/'stock-startup-catalog.json'
 stamp=[22,gender,parts,(DEFAULTS/gender/'character.json').stat().st_mtime_ns,catalog_file.stat().st_mtime_ns]
 if parts.get('berd',-1)!=-1:stamp.append('beard-cutout-v1')
 cache=DEFAULTS.parent/'body-cache'/ (hashlib.sha256(json.dumps(stamp,sort_keys=True).encode()).hexdigest()+'.json')
 if cache.is_file():return cache if as_path else json.loads(cache.read_text('utf-8'))
 data=json.loads((DEFAULTS/gender/'character.json').read_text('utf-8'))
 existing={mesh['component'] for mesh in data['meshes']}
 replacements=[]
 data['renderExpressions']={}
 for component,number in parts.items():
  if number==-1 and component!='head':
   data['meshes']=[mesh for mesh in data['meshes'] if mesh['component']!=component]
   continue
  option=next((entry for entry in options[component] if entry['value']==number),None)
  if option is None:raise ValueError('That '+component+' variant is not available')
  if number==0 and component in existing:
   if component=='feet':data['renderExpressions']=stock_assets.render_expression(option['id'],gender)
   continue
  replacements.append((component,option))

 def load_part(selection):
  component,option=selection
  def record(name,path):return {'id':hashlib.sha256(path.read_bytes()).hexdigest(),'name':name}
  identity=option['id']
  with cache_lock('stock:'+identity):
   extracted=stock_assets.extract_files(identity,record,preview=True,subset=subset)
   folder=DEFAULTS.parent/'stock-cache'/identity
   for texture in extracted['textures']:
    file=folder/texture['name']
    if not (folder/(texture['name']+'.xml')).exists():bridge('decode',file,folder)
   file=folder/(extracted['model']['name']+'.xml')
   meshes=model_meshes(file,folder,data['skeleton'],extracted['model']['name'],option.get('lod') or 'High')
  return component,meshes,extracted['renderExpressions']

 if replacements:
  if subset is not None:stock_assets.prefetch_preview([option['id'] for _,option in replacements],subset)
  with ThreadPoolExecutor(max_workers=min(3,len(replacements))) as pool:
   for component,meshes,expressions in pool.map(load_part,replacements):
    data['meshes']=[mesh for mesh in data['meshes'] if mesh['component']!=component]+meshes
    if component=='feet':data['renderExpressions']=expressions
 data['bodyParts']=parts
 idle=next((clip for clip in data.get('animations',[])if 'idle'in clip['name'].lower()),None)
 root=next((t for t in (idle or{}).get('tracks',[])if t['tag']==0 and t['kind']==1),None)
 data['restRootQuaternion']=root['values'][:4]if root else [0,0,0,1]
 data['animations']=[{'name':clip['name'],'dictionary':clip.get('dictionary',''),'duration':clip['duration'],'tracks':[],'deferred':True}for clip in data.get('animations',[])]
 cache.parent.mkdir(parents=True,exist_ok=True);temporary=cache.with_suffix('.'+str(threading.get_ident())+'.tmp');temporary.write_text(json.dumps(data,separators=(',',':')),encoding='utf-8');temporary.replace(cache)
 return cache if as_path else data


def character_animations(gender):
 if gender not in ('male','female'):raise ValueError('Unknown character')
 ensure_defaults(gender)
 with cache_lock(DEFAULTS/'animation-sampling-v2.json'):
  if not(DEFAULTS/'animation-sampling-v2.json').is_file():
   game=find_game_installation()
   if game is None:raise ValueError('Select the installed GTA V Legacy folder to update animation timing')
   with cache_lock(DEFAULTS):
    bridge('animations',game,DEFAULTS);build_defaults(tuple(g for g in ('male','female') if (DEFAULTS/g/'character.json').is_file()))
 return json.loads((DEFAULTS/gender/'character.json').read_text('utf-8')).get('animations',[])
