"""Texture inventory and reversible mip/size/compression maintenance."""
from pathlib import Path
import io,math,shutil,struct,xml.etree.ElementTree as ET
from PIL import Image
import native_assets as n
import work_progress

RECOMMENDED_MAX_SIZE = 2048

def inventory(model,variants):
 tree=ET.parse(model);rows=[]
 for di,drawable in enumerate(tree.getroot().findall('Item')):
  used={p.text for p in drawable.findall("ShaderGroup/Shaders/Item/Parameters/Item[@type='Texture']/Name")}
  for ti,node in enumerate(drawable.findall('ShaderGroup/TextureDictionary/Item')):rows.append(describe(node,'embedded',di,ti,used))
 for vi,variant in enumerate(variants):
  if variant.get('xml'):
   for ti,node in enumerate(ET.parse(variant['xml']).getroot().findall('Item')):rows.append(describe(node,variant['name'],vi,ti,None))
 return {'textures':rows,'bytesApprox':sum(t['estimatedBytes']for t in rows),'issues':sum(len(t['issues'])for t in rows)}

def describe(node,scope,group,index,used):
 width=n.integer(node,'Width');height=n.integer(node,'Height');mips=n.integer(node,'MipLevels');name=node.findtext('Name');issues=[];expected=math.floor(math.log2(max(width,height,1)))+1
 if width&(width-1)or height&(height-1):issues.append('Dimensions are not powers of two')
 if mips<expected:issues.append('Mip chain is incomplete')
 if max(width,height)>2048:issues.append('Large streaming texture')
 if used is not None and name not in used:issues.append('Unused embedded image')
 return {'scope':scope,'group':group,'index':index,'name':name,'width':width,'height':height,'mips':mips,'format':node.findtext('Format'),'usage':node.findtext('Usage'),'estimatedBytes':round(width*height*(.5 if node.findtext('Format')=='D3DFMT_DXT1'else 1)*4/3),'issues':issues}

def resize_dimensions(width,height,max_size):
 # Fit to power-of-two dimensions without stretching the existing UV layout.
 longer,shorter=max(width,height),min(width,height)
 target_long=1<<(min(longer,max_size).bit_length()-1)
 target_short,remainder=divmod(target_long*shorter,longer)
 if not remainder and target_short and not target_short&(target_short-1):
  return (target_long,target_short) if width>=height else (target_short,target_long)
 # Keep the existing rejection reasons for layouts that cannot fit exactly.
 while max(width,height)>max_size and width%2==0 and height%2==0:width//=2;height//=2
 return width,height

def dimension_problem(width,height,max_size):
 if min(width,height)<1:raise ValueError('Invalid texture dimensions')
 width,height=resize_dimensions(width,height,max_size)
 if max(width,height)>max_size:return 'Size limit cannot be reached without changing the aspect ratio'
 if width&(width-1)or height&(height-1):return 'Non-power-of-two layout requires manual review'
 return None

def is_palette_texture(name):
 return bool(name and '_pall_' in name.casefold())

def needs_review_repair(width,height,mips,max_size):
 return max(width,height)>max_size or mips<max(width,height).bit_length()

def bc7_block(pixels):
 # Mode 6 uses one pair of RGBA endpoints and a shared index per texel.
 bounds=[(min(channel),max(channel))for channel in zip(*pixels)]
 axis=max(range(4),key=lambda index:bounds[index][1]-bounds[index][0])
 endpoints=[min(pixels,key=lambda p:p[axis]),max(pixels,key=lambda p:p[axis])]
 pbits=[int(sum(value&1 for value in endpoint)>=2)for endpoint in endpoints]
 decoded=[tuple((value&254)|bit for value in endpoint)for endpoint,bit in zip(endpoints,pbits)]
 delta=[b-a for a,b in zip(*decoded)]
 span=sum(value*value for value in delta)
 indices=[max(0,min(15,round(15*sum((v-a)*d for v,a,d in zip(pixel,decoded[0],delta))/span))) if span else 0 for pixel in pixels]
 if indices[0]>=8:
  endpoints.reverse();pbits.reverse();indices=[15-index for index in indices]
 fields=[(64,7),*((value>>1,7)for pair in zip(*endpoints)for value in pair),
         *((bit,1)for bit in pbits), (indices[0],3),*((index,4)for index in indices[1:])]
 bits=offset=0
 for value,width in fields:
  bits|=value<<offset;offset+=width
 return bits.to_bytes(16,'little')

def append_bc7_mips(source,width,height,levels):
 raw=source.read_bytes()
 if len(raw)<148 or raw[:4]!=b'DDS ' or raw[84:88]!=b'DX10':raise ValueError('Expected a DX10 BC7 DDS texture')
 size,flags,h,w,_,_,count=struct.unpack_from('<7I',raw,4)
 format_id,dimension,misc,array_size,_=struct.unpack_from('<5I',raw,128)
 if (size,w,h,count)!=(124,width,height,levels)or format_id not in (97,98,99)or dimension!=3 or misc&4 or array_size!=1:
  raise ValueError('Unsupported BC7 mip layout')
 if not 0<levels<max(width,height).bit_length():raise ValueError('Invalid BC7 mip count')
 def level_size(w,h):return ((w+3)//4)*((h+3)//4)*16
 dims=[(max(1,width>>level),max(1,height>>level))for level in range(levels)]
 sizes=[level_size(w,h)for w,h in dims]
 if len(raw)!=148+sum(sizes):raise ValueError('BC7 data does not match the recorded mip levels')
 header=bytearray(raw[:148])
 w,h=dims[-1]
 # Present the smallest authored mip as a standalone image for decoding.
 struct.pack_into('<5I',header,8,flags&~0x20000,h,w,sizes[-1],0)
 struct.pack_into('<I',header,28,1)
 with Image.open(io.BytesIO(header+raw[-sizes[-1]:]))as decoded:image=decoded.convert('RGBA')
 out=bytearray(raw)
 while w>1 or h>1:
  w,h=max(1,w//2),max(1,h//2)
  # Packed shader channels need independent filtering, including alpha.
  image=Image.merge('RGBA',[channel.resize((w,h),Image.Resampling.BOX)for channel in image.split()])
  pixel=image.load()
  for y in range(0,h,4):
   for x in range(0,w,4):
    out.extend(bc7_block([pixel[min(x+i,w-1),min(y+j,h-1)]for j in range(4)for i in range(4)]))
  levels+=1
 struct.pack_into('<I',out,8,flags|0x20000)
 struct.pack_into('<I',out,28,levels)
 struct.pack_into('<I',out,108,struct.unpack_from('<I',raw,108)[0]|0x400008)
 return out,levels

def optimize(model,output,variants,folder,max_size=RECOMMENDED_MAX_SIZE,remove_unused=False,*,variation_count=None,findings_only=False,write_unchanged_model=True,force=False,texture_targets=None):
 if max_size not in (256,512,1024,2048,4096):raise ValueError('Choose a 256–4096 pixel texture limit')
 folder=Path(folder);tree=ET.parse(model);count=0;removed=0;preserved=[]
 def process(dictionary,source,dest,used=None,stage="embedded textures"):
  nonlocal count,removed
  initial=count+removed;copies=[]
  for index,node in enumerate(list(dictionary)):
   work_progress.update(f'{stage}: checking {node.findtext('Name') or 'texture'} ({index+1}/{len(dictionary)})',index,len(dictionary))
   name=node.findtext('Name');usage=node.findtext('Usage','')
   if used is not None and name not in used and remove_unused:dictionary.remove(node);removed+=1;continue
   source_file=Path(source)/Path(node.findtext('FileName')).name
   if (texture_targets is not None and name not in texture_targets) or findings_only and not needs_review_repair(n.integer(node,'Width'),n.integer(node,'Height'),n.integer(node,'MipLevels'),max_size):
    if source_file.is_file():copies.append((source_file,Path(dest)/source_file.name))
    continue
   # Channel layouts are shader data. Only ordinary diffuse images are safe
   # for this generic colour resampler; keep packed/unknown maps byte exact.
   protected=usage!='DIFFUSE'or any(token in (name or '').lower()for token in ('pall','palette','lookup','lut','blend','mask','normal','spec'))
   original_format=node.findtext('Format','').removeprefix('D3DFMT_')
   lookup=any(token in (name or '').lower() for token in ('pall','palette','lookup','lut'))
   bc7_only=(texture_targets or {}).get(name)=='bc7-mips'
   if force and original_format=='BC7' and not lookup:
    width,height,levels=(n.integer(node,key)for key in ('Width','Height','MipLevels'))
    if 0<levels<max(width,height).bit_length():
     try:raw,mips=append_bc7_mips(source_file,width,height,levels)
     except (ValueError,OSError,NotImplementedError) as error:
      if not source_file.is_file():raise
      copies.append((source_file,Path(dest)/source_file.name))
      preserved.append({'name':name,'reason':str(error)})
     else:
      (Path(dest)/source_file.name).write_bytes(raw)
      node.find('MipLevels').set('value',str(mips))
      count+=1
     continue
   if bc7_only:
    if source_file.is_file():copies.append((source_file,Path(dest)/source_file.name))
    continue
   force_map=force and protected and not lookup and original_format in ('DXT1','DXT3','DXT5','A8R8G8B8','A8B8G8R8','ATI2','A8')
   reason='Protected packed, lookup or unknown texture role' if protected and not force_map else None
   if reason is None:
    width,height=n.integer(node,'Width'),n.integer(node,'Height')
    reason=dimension_problem(width,height,max_size)
    if not reason:width,height=resize_dimensions(width,height,max_size)
    elif force:
     width,height=(1<<(min(side,max_size).bit_length()-1) for side in (width,height))
     reason=None
   if reason:
    target=Path(dest)/source_file.name
    if source_file!=target and (used is None or source_file.is_file()):copies.append((source_file,target))
    preserved.append({'name':name,'reason':reason});continue
   work_progress.update('Decoding '+name,index,len(dictionary))
   try:image=n.load_rgba_image(source_file)
   except (OSError,ValueError,NotImplementedError) as error:
    if not force or not source_file.is_file():raise
    copies.append((source_file,Path(dest)/source_file.name))
    preserved.append({'name':name,'reason':str(error)})
    continue
   work_progress.update('Resampling '+name,index,len(dictionary))
   if image.size!=(width,height):image=image.resize((width,height),Image.Resampling.LANCZOS)
   if force_map:
    # Pillow's DXT3 writer can lose explicit alpha. Use lossless BGRA.
    pixel_format='A8R8G8B8' if original_format=='DXT3' else original_format
   else:pixel_format='DXT1' if image.getchannel('A').getextrema()==(255,255) else 'DXT5'
   expected_mips=max(width,height).bit_length()
   if (width,height)==(n.integer(node,'Width'),n.integer(node,'Height')) and n.integer(node,'MipLevels')>=expected_mips and node.findtext('Format')=='D3DFMT_'+pixel_format:
    target=Path(dest)/source_file.name
    if source_file!=target:copies.append((source_file,target))
    continue
   work_progress.update('Compressing '+name,index,len(dictionary))
   raw,mips=n.dds_with_mips(image,pixel_format);target=Path(dest)/source_file.name;target.write_bytes(raw)
   node.find('Format').text='D3DFMT_'+pixel_format;node.find('FileName').text=target.name
   for key,value in [('Width',image.width),('Height',image.height),('MipLevels',mips)]:node.find(key).set('value',str(value))
   count+=1
  changed=count+removed!=initial
  if used is not None or changed:
   for source_file,target in copies:
    if source_file.resolve()!=target.resolve():shutil.copy2(source_file,target)
  return changed
 for drawable in tree.getroot().findall('Item'):
  dictionary=drawable.find('ShaderGroup/TextureDictionary')
  if dictionary is not None:process(dictionary,Path(model).parent,folder,{p.text for p in drawable.findall("ShaderGroup/Shaders/Item/Parameters/Item[@type='Texture']/Name")})
 embedded_changed=bool(count+removed);outputs=[]
 if variation_count is None:variation_count=len(variants)
 for vi,variant in enumerate(variants):
  if variant.get('preserved'):
   preserved.extend(variant['preserved'])
   outputs.append({'name':variant['name'],'path':variant['path'],'oldId':variant['id']})
   continue
  if 'repaired' in variant:
   reused=variant['repaired']
   count+=reused['processed'];preserved.extend(reused['preserved'])
   outputs.append({'name':variant['name'],'path':variant['path'],'oldId':variant['id'],'record':reused['record']})
   continue
  if not variant.get('xml'):continue
  before=count;preserved_before=len(preserved)
  target=folder/('variation-'+str(vi));target.mkdir();dictionary=ET.parse(variant['xml'])
  if process(dictionary.getroot(),variant['folder'],target,stage=f'Variation {vi+1}/{variation_count}'):
   xml=target/'texture.ytd.xml';dictionary.write(xml,encoding='utf-8',xml_declaration=True)
   work_progress.update('Compiling texture variation '+str(vi+1),vi,variation_count)
   n.compile_texture_dictionary(xml,target/'compiled')
   path=target/'compiled/texture.ytd'
  else:path=variant['path']
  entry={'name':variant['name'],'path':path,'oldId':variant.get('id')}
  if save_repair:=variant.get('saveRepair'):
   entry['record']=save_repair(path,count-before,preserved[preserved_before:])
  outputs.append(entry)
 if embedded_changed or write_unchanged_model:tree.write(output,encoding='utf-8',xml_declaration=True)
 return outputs,{'operation':'texture-optimize','embeddedChanged':embedded_changed,'processed':count,'removedUnused':removed,'maxSize':max_size,'preserved':preserved}
