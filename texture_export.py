"""Export full-resolution selected diffuse images without altering source assets."""
from pathlib import Path
import io,base64,re,xml.etree.ElementTree as ET
import native_assets as n
import work_progress

PREVIEW_STEPS = 5

class MissingColorTexture(ValueError):
 pass

def export(body,data,asset_path):
 item=body['item'];fmt=body.get('format','png').lower()
 if fmt not in ('png','webp','dds'):raise ValueError('Choose PNG, WebP or DDS')
 records=body.get('assets',[]);replacement=item.get('texture');source=None
 if replacement:source=asset_path(replacement)
 elif item.get('nativeSource'):
  model=next((a for a in records if a['id']==item['nativeSource']and a['name']==item.get('sourceName')and(a.get('resourceName')or None)==(item.get('sourceResource')or None)),None)
  if model is None:raise ValueError('Clothing source model is missing')
  scoped=[a for a in records if(a.get('resourceName')or None)==(model.get('resourceName')or None)]
  disabled=set(item.get('disabledVariations') or [])
  choices=n.ordered_texture_variations(item,[a for a in n.companion_textures(model['name'],scoped,True) if a['id'] not in disabled])
  slot=item.get('nativeTextureSlot');selected=item.get('nativeTextureSource')
  if isinstance(slot,int) and 0<=slot<len(choices) and choices[slot]['id']==selected:
   chosen=choices[slot]
  else:
   chosen=next((a for a in choices if a['id']==selected),choices[0] if choices else None)
  cache=Path(data)/'native-cache'
  if chosen:
   folder,xml=n.decoded_texture_dictionary(asset_path(chosen['id']),cache)
  else:
   folder=n.decoded_model(asset_path(model['id']),cache,content_digest=model['id'])
   xml=folder/'clothing.ydd.xml'
  root=ET.parse(xml).getroot();textures=root.findall('Item')if chosen else root.findall('.//TextureDictionary/Item');nodes=[t for t in textures if t.find('FileName')is not None]
  if not chosen:
   surface_names=n.surface_sampler_names(root.findall('.//ShaderGroup/Shaders/Item'))
   nodes=[node for node in nodes if node.findtext('Name','').casefold() not in surface_names and not n.is_garment_design(node.findtext('Name'))]
  exact=(Path(chosen['name']).stem.split('^')[-1]if chosen else'')
  texture=n.colour_texture_node(nodes,(exact,))
  if texture is None and not chosen:
   samplers=[node.text for node in root.findall(".//Shaders/Item/Parameters/Item[@name='DiffuseSampler']/Name") if node.text]
   texture=n.colour_texture_node(nodes,samplers)
  if texture is None:raise MissingColorTexture('No diffuse image was found. Import its matching texture dictionary first.')
  source=folder/Path(texture.findtext('FileName')).name
 if source is None:
  raw=body.get('image')
  if not isinstance(raw,str):raise ValueError('This item has no texture image to export')
  source=io.BytesIO(base64.b64decode(raw,validate=True))
 if fmt=='dds'and isinstance(source,Path)and source.read_bytes()[:4]==b'DDS ':return source.read_bytes(),'image/vnd-ms.dds'
 preview=body.get('previewAsset') and fmt=='png'
 if preview:work_progress.update('Texture source ready',1,PREVIEW_STEPS)
 with n.Image.open(source)as image:
  rgba=image.convert('RGBA')
  if fmt=='dds':return n.dds_with_mips(rgba)[0],'image/vnd-ms.dds'
  if preview:work_progress.update('Image pixels decoded',2,PREVIEW_STEPS)
  out=io.BytesIO();rgba.save(out,format=fmt.upper(),**({'lossless':True,'exact':True}if fmt=='webp'else{}))
  if preview:work_progress.update('PNG encoded',3,PREVIEW_STEPS)
  return out.getvalue(),'image/'+fmt
