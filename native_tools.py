"""Local native mesh/UV tools. Edits always produce a new validated YDD/YTD."""
import work_progress
from pathlib import Path
import copy,json,math,re,xml.etree.ElementTree as ET
import native_assets as n
from PIL import Image

LEVELS=['DrawableModelsHigh','DrawableModelsMedium','DrawableModelsLow','DrawableModelsVeryLow']
BUDGETS={'highVertices':10000,'mediumRatio':.5,'lowVertices':499,'geometryVertices':65535,'defaultTriangles':10000}

def geometry_rows(geo):
 labels=[v.tag for v in geo.find('VertexBuffer/Layout')];offsets={};cursor=0
 for label in labels:offsets[label]=cursor;cursor+=2 if label.startswith('TexCoord')else n.WIDTHS.get(label,4)
 rows=[n.numbers(line)for line in n.vertex_text(geo).strip().splitlines()]
 if any(len(row)!=cursor for row in rows):raise ValueError('Unsupported native vertex layout')
 return rows,offsets

def geometries(tree):
 root=tree.getroot()if hasattr(tree,'getroot')else tree
 for di,drawable in enumerate(root.findall('Item')):
  for level in LEVELS:
   for mi,model in enumerate(drawable.findall(level+'/Item')):
    for gi,geo in enumerate(model.findall('Geometries/Item')):yield (di,level,mi,gi),geo

def consolidate_triangle_chunks(tree):
 """Join consecutive small triangle chunks with identical material and vertex metadata."""
 for container in tree.findall('./Item/DrawableModelsHigh/Item/Geometries'):
  chunks=[];pending=[];previous=None;index_count=0
  for geo in container.findall('Item'):
   index=geo.findtext('IndexBuffer/Data','').split()
   key=None
   if 0<len(index)<=96 and len(index)%3==0 and all(geo.find(tag) is not None for tag in ('BoundingBoxMin','BoundingBoxMax')):
    metadata=copy.deepcopy(geo)
    for tag in ('BoundingBoxMin','BoundingBoxMax','VertexBuffer/Data','VertexBuffer/Data2','IndexBuffer/Data'):
     node=metadata.find(tag)
     if node is not None:node.clear()
    key=ET.tostring(metadata)
   if key is None or key!=previous or index_count+len(index)>65535:
    if pending:chunks.append(pending)
    pending=[];index_count=0
   pending.append(geo);previous=key;index_count+=len(index)
  if pending:chunks.append(pending)
  for group in chunks:
   if len(group)<2:continue
   first=group[0];vertices={};indices=[]
   for geo in group:
    rows=n.vertex_text(geo).splitlines()
    rows=[tuple(row.split()) for row in rows if row.strip()]
    for index in geo.findtext('IndexBuffer/Data').split():
     row=rows[int(index)]
     indices.append(vertices.setdefault(row,len(vertices)))
   n.vertex_data(first).text='\n'+'\n'.join(' '.join(row) for row in vertices)+'\n'
   first.find('IndexBuffer/Data').text=' '.join(map(str,indices))
   for tag,choose in (('BoundingBoxMin',min),('BoundingBoxMax',max)):
    bound=first.find(tag)
    for axis in bound.attrib:
     bound.set(axis,choose((geo.find(tag).get(axis) for geo in group),key=float))
   for geo in group[1:]:container.remove(geo)


def mesh_report(path,include_geometry=True,*,read_rows=geometry_rows,regenerate_lods=False,force=False):
 tree=path if isinstance(path,(ET.Element,ET.ElementTree)) else ET.parse(path)
 if force and regenerate_lods and not has_cloth_bindings(tree):consolidate_triangle_chunks(tree)
 levels={level:{'vertices':0,'triangles':0,'geometries':0}for level in LEVELS};output=[];issues=[];cloth_topology=False
 for key,geo in geometries(tree):
  rows,offsets=read_rows(geo);indices=[int(i)for i in geo.findtext('IndexBuffer/Data','').split()];summary=levels[key[1]];summary['vertices']+=len(rows);summary['triangles']+=len(indices)//3;summary['geometries']+=1
  if len(rows)>65535:issues.append('Geometry exceeds the native 65,535 vertex capacity')
  if indices and(max(indices)>=len(rows)or min(indices)<0):raise ValueError('Native model has invalid indices')
  if not cloth_topology and 'BlendIndices' in offsets:cloth_topology=any(int(row[offsets['BlendIndices']+2])==255 for row in rows)
  if include_geometry and not (regenerate_lods and key[1] in LEVELS[1:3]):
   values={'source':list(key),'indices':indices,'positions':[v for row in rows for v in row[offsets['Position']:offsets['Position']+3]],'normals':[],'uvs':[],'joints':[],'weights':[]}
   for field,label,width in [('normals','Normal',3),('uvs','TexCoord0',2),('joints','BlendIndices',4),('weights','BlendWeights',4)]:
    if label in offsets:values[field]=[v for row in rows for v in row[offsets[label]:offsets[label]+width]]
   if values['weights']and max(values['weights'])>1:values['weights']=[v/255 for v in values['weights']]
   output.append(values)
 high=levels[LEVELS[0]]['vertices'];medium=levels[LEVELS[1]]['vertices'];low=levels[LEVELS[2]]['vertices']
 if high>10000:issues.append('High LOD exceeds the community 10,000-vertex recommendation')
 if high and not medium:issues.append('Medium LOD is missing')
 elif medium>high*.5:issues.append('Medium LOD exceeds half the high-LOD vertex count')
 if high and not low:issues.append('Low LOD is missing')
 elif low>=500:issues.append('Low LOD exceeds the recommended fewer than 500 vertices')
 return {'levels':levels,'issues':issues,'budgets':BUDGETS,'geometries':output,'guidance':'Community clothing recommendations, not a universal FiveM triangle cap','source':'https://docs.gta.clothing/cloth-modding','clothTopology':cloth_topology}

def has_cloth_bindings(tree,*,read_rows=geometry_rows):
 for _,geo in geometries(tree):
  rows,offsets=read_rows(geo)
  if 'BlendIndices'in offsets:
   at=offsets['BlendIndices']
   if any(int(row[at+2])==255 for row in rows):return True
 return False


def optimize(source,output,plans,generate_lods=False,*,report=False,force=False):
 tree=ET.parse(source)
 if force and generate_lods and not has_cloth_bindings(tree):consolidate_triangle_chunks(tree)
 mapping={tuple(plan['source']):plan for plan in plans};seen=set()
 original_rows={}
 formatted_rows={}
 geometry_by_key=dict(geometries(tree))
 targets={geo for key,geo in geometry_by_key.items()
          if (key in mapping or generate_lods and key[1]==LEVELS[0])
          and not (generate_lods and key[1] in LEVELS[1:3])}
 def read_rows(geo):
  rows=geometry_rows(geo)
  if geo in targets:original_rows[geo]=rows[0]
  return rows
 if report:
  before=mesh_report(tree,False,read_rows=read_rows)
  cloth_topology=before['clothTopology']
 else:cloth_topology=has_cloth_bindings(tree,read_rows=read_rows)
 if cloth_topology:raise ValueError('Cloth control vertices require the original topology; geometry reduction is unavailable for this model')
 drawables=tree.getroot().findall('Item')
 # Both generated levels index the untouched high-detail rows.
 original_high={
  index:copy.deepcopy(high) for index,drawable in enumerate(drawables)
  if (high:=drawable.find(LEVELS[0])) is not None
 } if generate_lods else {}
 def replace(geo,indices,source_geo):
  rows=original_rows[source_geo]
  if not isinstance(indices,list)or len(indices)%3 or not indices:raise ValueError('Optimizer returned an invalid triangle list')
  if any(type(i)is not int or not 0<=i<len(rows)for i in indices):raise ValueError('Optimizer returned an invalid vertex index')
  unique=list(dict.fromkeys(indices));remap={old:new for new,old in enumerate(unique)}
  if len(unique)>65535:raise ValueError('Split geometries before exceeding 65,535 vertices')
  rows_for_lods=formatted_rows.setdefault(source_geo,{})
  for i in unique:
   if i not in rows_for_lods:rows_for_lods[i]=' '.join(format(value,'.9g')for value in rows[i])
  n.vertex_data(geo).text='\n'+'\n'.join(rows_for_lods[i]for i in unique)+'\n'
  geo.find('IndexBuffer/Data').text='\n'+' '.join(str(remap[i])for i in indices)+'\n'
 for key,geo in list(geometries(tree)):
  if generate_lods and key[1]in LEVELS[1:3]:continue
  if key in mapping:replace(geo,mapping[key]['indices'],geo);seen.add(key)
 if generate_lods:
  for di,high in original_high.items():
   drawable=drawables[di]
   for level in LEVELS[1:3]:
    existing=drawable.find(level)
    clone=copy.deepcopy(high);clone.tag=level
    for mi,model in enumerate(clone.findall('Item')):
     for gi,geo in enumerate(model.findall('Geometries/Item')):
      source_key=(di,level,mi,gi)
      plan=mapping.get(source_key)
      if not plan:
       if not geo.findtext('IndexBuffer/Data','').strip():continue
       raise ValueError('Missing generated LOD geometry')
      replace(geo,plan['indices'],geometry_by_key[(di,LEVELS[0],mi,gi)]);seen.add(source_key)
    def size(node):
     geos=node.findall('Item/Geometries/Item')
     return(sum(len(n.vertex_text(g).strip().splitlines())for g in geos),sum(len(g.findtext('IndexBuffer/Data','').split())//3 for g in geos))
    old_size=size(existing)if existing is not None else(0,0);new_size=size(clone)
    # Validate proposals, but retain a valid authored LOD when the generated
    # replacement would increase either its vertices or its triangle count.
    force_vertex_gain=force and new_size[0]<old_size[0]
    if old_size[0]and old_size[1]and not force_vertex_gain and(new_size[0]>old_size[0]or new_size[1]>old_size[1]):continue
    if existing is not None:drawable.remove(existing)
    drawable.append(clone)
    if new_size[1]:
     # Imported drawables advertise only the high LOD until an optimizer adds these levels.
     slot='FlagsMed' if level==LEVELS[1] else 'FlagsLow'
     flag=drawable.find(slot)
     if flag is None:flag=ET.SubElement(drawable,slot)
     if not int(flag.get('value','0')):flag.set('value',str(n.integer(drawable,'FlagsHigh') or 1))
  # Plans for generated LODs are validated during insertion above.
 if seen!=set(mapping):raise ValueError('The model changed; refresh the optimizer preview')
 original_rows.clear()
 formatted_rows.clear()
 tree.write(output,encoding='utf-8',xml_declaration=True)
 if report:return before,mesh_report(tree,False)

ATLAS_CHANNELS = ('DiffuseSampler', 'BumpSampler', 'SpecSampler')


def referenced_uv_islands(geo, count):
 """Partition referenced vertices so each shared vertex gets one UV transform."""
 indices = [int(value) for value in geo.findtext('IndexBuffer/Data', '').split()]
 if not indices:
  return []
 if len(indices) % 3 or min(indices) < 0 or max(indices) >= count:
  raise ValueError('A textured mesh has invalid triangle indices')
 parents = list(range(count))

 def root(vertex):
  while parents[vertex] != vertex:
   parents[vertex] = parents[parents[vertex]]
   vertex = parents[vertex]
  return vertex

 for first, second, third in zip(indices[::3], indices[1::3], indices[2::3]):
  anchor = root(first)
  parents[root(second)] = anchor
  parents[root(third)] = anchor
 islands = {}
 for vertex in sorted(set(indices)):
  islands.setdefault(root(vertex), []).append(vertex)
 return list(islands.values())


def covered_rect(a, b):
 return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


def rect_area(bounds):
 return (bounds[2] - bounds[0]) * (bounds[3] - bounds[1])


def shared_atlas_rect(anchor, other):
 """Find an overlapping repeat of a region using identical source map data."""
 if any(a and b and a.casefold() != b.casefold() for a, b in zip(anchor['maps'].values(), other['maps'].values())):
  return None
 a, b = anchor['bounds'], other['bounds']
 around_x = round((a[0] + a[2] - b[0] - b[2]) / 2)
 around_y = round((a[1] + a[3] - b[1] - b[3]) / 2)
 options = []
 for dx in range(around_x - 1, around_x + 2):
  for dy in range(around_y - 1, around_y + 2):
   shifted = [b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy]
   overlap_w = min(a[2], shifted[2]) - max(a[0], shifted[0])
   overlap_h = min(a[3], shifted[3]) - max(a[1], shifted[1])
   if overlap_w > 1e-9 and overlap_h > 1e-9:
    joined = covered_rect(a, shifted)
    options.append((rect_area(joined), -overlap_w * overlap_h, abs(dx) + abs(dy), dx, dy, joined))
 return min(options) if options else None


def atlas_regions(tree):
 shader_maps = {}
 drawables = tree.getroot().findall('Item')
 shaders = [drawable.findall('ShaderGroup/Shaders/Item') for drawable in drawables]
 regions = []
 for key, geo in geometries(tree):
  di, si = key[0], n.integer(geo, 'ShaderIndex')
  if (di, si) not in shader_maps:
   shader = shaders[di][si]
   maps = {channel: shader.findtext(f"Parameters/Item[@name='{channel}']/Name") for channel in ATLAS_CHANNELS}
   if not maps['DiffuseSampler'] or n.is_garment_design(maps['DiffuseSampler']):
    shader_maps[di, si] = None
   else:
    extras = [param.get('name') for param in shader.findall("Parameters/Item[@type='Texture']")
              if param.findtext('Name') and param.get('name') not in (*maps, 'TextureSamplerDiffPal', 'TintPaletteSampler', 'VolumeSampler')]
    if extras:
     raise ValueError('This shader uses extra UV samplers: ' + ', '.join(extras) + '. Atlas remapping requires a supported diffuse/normal/specular shader.')
    shader_maps[di, si] = maps
  maps = shader_maps[di, si]
  if maps is None:
   continue
  rows, offsets = geometry_rows(geo)
  if 'TexCoord0' not in offsets:
   raise ValueError('A material has no primary UV coordinates')
  at = offsets['TexCoord0']
  for island, vertices in enumerate(referenced_uv_islands(geo, len(rows))):
   us, vs = zip(*(rows[index][at:at + 2] for index in vertices))
   if not all(math.isfinite(value) for value in (*us, *vs)):
    raise ValueError('A material has invalid primary UV coordinates')
   left, top = min(us), min(vs)
   dx, dy = math.floor(left), math.floor(top)
   bounds = [left - dx, top - dy, max(max(us), left + .00001) - dx, max(max(vs), top + .00001) - dy]
   regions.append({'maps': maps.copy(), 'shaders': [(di, si)], 'bounds': bounds,
                   'assignments': [(key, island, dx, dy)]})
 if not regions:
  raise ValueError('No supported textured geometry was found')
 cells = []
 for region in sorted(regions, key=lambda cell: rect_area(cell['bounds']), reverse=True):
  while True:
   overlaps = [(match[:5], i, match[5]) for i, cell in enumerate(cells) if (match := shared_atlas_rect(region, cell))]
   if not overlaps:
    break
   score, index, region['bounds'] = min(overlaps)
   dx, dy = score[-2:]
   other = cells.pop(index)
   region['maps'] = {channel: name or other['maps'][channel] for channel, name in region['maps'].items()}
   region['shaders'].extend(other['shaders'])
   region['assignments'].extend((key, island, x - dx, y - dy) for key, island, x, y in other['assignments'])
  cells.append(region)
 return cells, len(regions)


def atlas_layout(path,size=2048,padding=8,variants=None):
 if size not in (512,1024,2048,4096)or not 2<=padding<=32:raise ValueError('Invalid atlas size or padding')
 tree=ET.parse(path)
 cells, island_count = atlas_regions(tree)
 tiled = any((math.ceil(right) - math.floor(left) + 1) * (math.ceil(bottom) - math.floor(top) + 1) > 64
             for left, top, right, bottom in (cell['bounds'] for cell in cells))
 if tiled:
  maps = {}
  for channel in ATLAS_CHANNELS:
   names = {name.casefold(): name for cell in cells if (name := cell['maps'][channel])}
   if len(names) > 1:
    raise ValueError('UVs repeat more than 64 times; reduce tiling before atlasing multiple materials')
   maps[channel] = next(iter(names.values()), None)
  cells = [{'maps': maps, 'bounds': [0, 0, 1, 1], 'shaders': [shader for cell in cells for shader in cell['shaders']], 'assignments': []}]
 variants = variants or ({'folder': Path(path).parent},)
 channels = {channel: [0, 0] for channel in ATLAS_CHANNELS}
 dimensions = {}
 for cell in cells:
  source_width, source_height = 0, 0
  for variant in variants:
   for channel, name in cell['maps'].items():
    if not name:
     continue
    image_path = atlas_image_path(path, variant, channel, name)
    if image_path not in dimensions:
     if image_path.is_file():
      with Image.open(image_path) as image:
       dimensions[image_path] = image.size
     else:
      dimensions[image_path] = (0, 0)
    w, h = dimensions[image_path]
    source_width, source_height = max(source_width, w), max(source_height, h)
    channels[channel] = [max(w, channels[channel][0]), max(h, channels[channel][1])]
  source_width, source_height = source_width or 1024, source_height or 1024
  left, top, right, bottom = cell['bounds']
  left, right = math.floor(left * source_width), math.ceil(right * source_width)
  top, bottom = math.floor(top * source_height), math.ceil(bottom * source_height)
  cell['bounds'] = [left / source_width, top / source_height, right / source_width, bottom / source_height]
  cell['sourcePixels'] = [right - left, bottom - top]
 def pack(scale):
  rects=[(max(1,round(w*scale))+2*padding,max(1,round(h*scale))+2*padding)for w,h in (c['sourcePixels']for c in cells)]
  spaces=[(0,0,size,size)];placed=[None]*len(cells)
  for i in sorted(range(len(rects)),key=lambda i:(max(rects[i]),math.prod(rects[i])),reverse=True):
   w,h=rects[i]
   fitting=[rect for rect in spaces if w<=rect[2]and h<=rect[3]]
   if not fitting:return None
   x,y,_,_=min(fitting,key=lambda r:(min(r[2]-w,r[3]-h),math.prod(r[2:]),r[1],r[0]))
   placed[i]=[x+padding,y+padding,w-2*padding,h-2*padding]
   free=[]
   for left,top,width,height in spaces:
    right=left+width;bottom=top+height
    if x>=right or x+w<=left or y>=bottom or y+h<=top:
     free.append((left,top,width,height));continue
    if x>left:free.append((left,top,x-left,height))
    if x+w<right:free.append((x+w,top,right-x-w,height))
    if y>top:free.append((left,top,width,y-top))
    if y+h<bottom:free.append((left,y+h,width,bottom-y-h))
   spaces=[]
   for l,t,w2,h2 in dict.fromkeys(free): # discard rectangles wholly covered by another free rectangle
    if not any((l,t,w2,h2)!=(l2,t2,w3,h3) and l>=l2 and t>=t2 and l+w2<=l2+w3 and t+h2<=t2+h3 for l2,t2,w3,h3 in free):
     spaces.append((l,t,w2,h2))
  return placed
 low=0;high=min(1,*(size/max(c['sourcePixels'])for c in cells));best=pack(0)
 if best is None:raise ValueError('Atlas is too small for this many materials and their padding')
 if tiled:
  best = [[0, 0, size, size]]
  low = min(1, size / max(cells[0]['sourcePixels']))
 else:
  for _ in range(18):
   scale=(low+high)/2;rects=pack(scale)
   if rects is None:high=scale
   else:low=scale;best=rects
 for cell,rect in zip(cells,best):cell['rect']=rect
 assignments = [cell.pop('assignments') for cell in cells]
 for cell in cells:
  cell['shaders'] = list(dict.fromkeys(cell['shaders']))
 reference = max(max(channels['DiffuseSampler']), 1)
 channel_sizes = {'DiffuseSampler': size}
 for channel in ATLAS_CHANNELS[1:]:
  if any(cell['maps'][channel] for cell in cells):
   minimum = size / padding
   target = max(size * max(channels[channel]) / reference, minimum)
   channel_sizes[channel] = min(size, 2 ** math.ceil(math.log2(target)))
 return {'size':size,'padding':0 if tiled else padding,'cells':cells,'texelScale':round(low,3),
  'coverage':round(sum(c['rect'][2]*c['rect'][3]for c in cells)/size**2,3),
  'assignments':assignments,'referencedIslands':island_count,'sharedIslands':island_count-len(cells),
  'channelSizes':channel_sizes,'sourceSizes':channels}

def atlas_image_path(source,variant,channel,name):
 folder=Path(variant['folder']);path=n.texture_path(folder,name)
 if not path.is_file()and channel=='DiffuseSampler'and variant.get('xml'):
  textures=ET.parse(variant['xml']).getroot().findall('Item');letter=n.clothing_info(variant['name']).get('letter');expected=re.sub(r'(_diff_\d{3,4}_)[a-z]',lambda m:m[1]+(letter or 'a'),name)
  fallback=next((t for t in textures if t.findtext('Name')==expected),None)
  if fallback is None:
   diffuse=[t for t in textures if not n.material_map_name(t.findtext('Name','')) and
            not n.is_garment_design(t.findtext('Name')) and (t.findtext('Usage')=='DIFFUSE'or'diff'in t.findtext('Name','').lower())]
   if len(diffuse)>1:raise ValueError('A variation has multiple unmatched diffuse textures; match the texture sampler names before atlasing')
   fallback=diffuse[0]if diffuse else n.colour_texture_node(textures)
  if fallback is not None:path=folder/Path(fallback.findtext('FileName','')).name
 return path if path.is_file() else n.texture_path(Path(source).parent,name)

def sampled_tile(image,bounds,size):
 """Bake the used UV rectangle, including modest repeated/tiled UV ranges."""
 u0,v0,u1,v1=bounds
 if 0<=u0<u1<=1 and 0<=v0<v1<=1:
  return image.resize(size,Image.Resampling.LANCZOS,box=(u0*image.width,v0*image.height,u1*image.width,v1*image.height))
 width,height=size;result=Image.new(image.mode,size);xs=range(math.floor(u0),math.ceil(u1));ys=range(math.floor(v0),math.ceil(v1))
 if len(xs)*len(ys)>64:raise ValueError('UVs repeat more than 64 times; reduce tiling before atlasing')
 edge=2
 wrapped=Image.new(image.mode,(image.width+2*edge,image.height+2*edge))
 for ix in range(-math.ceil(edge/image.width),1+math.ceil(edge/image.width)):
  for iy in range(-math.ceil(edge/image.height),1+math.ceil(edge/image.height)):
   wrapped.paste(image,(edge+ix*image.width,edge+iy*image.height))
 for tx in xs:
  for ty in ys:
   left=max(0,round((max(u0,tx)-u0)/(u1-u0)*width));right=min(width,round((min(u1,tx+1)-u0)/(u1-u0)*width));top=max(0,round((max(v0,ty)-v0)/(v1-v0)*height));bottom=min(height,round((min(v1,ty+1)-v0)/(v1-v0)*height))
   if right<=left or bottom<=top:continue
   scale_x=(u1-u0)*image.width/width;scale_y=(v1-v0)*image.height/height
   patch=wrapped.transform((right-left,bottom-top),Image.Transform.AFFINE,(scale_x,0,edge+(u0-tx)*image.width+left*scale_x,0,scale_y,edge+(v0-ty)*image.height+top*scale_y),Image.Resampling.BICUBIC)
   result.paste(patch,(left,top))
 return result

def atlas_patch(canvas, image, cell, atlas_size, padding, packed_channels):
 x, y, w, h = cell['rect']
 ratio = canvas.width / atlas_size
 left, top = math.ceil((x - padding) * ratio), math.ceil((y - padding) * ratio)
 right, bottom = math.ceil((x + w + padding) * ratio), math.ceil((y + h + padding) * ratio)
 u0, v0, u1, v1 = cell['bounds']
 ux, vy = (u1 - u0) / (w * ratio), (v1 - v0) / (h * ratio)
 box = (u0 + (left - x * ratio) * ux, v0 + (top - y * ratio) * vy,
        u1 + (right - (x + w) * ratio) * ux, v1 + (bottom - (y + h) * ratio) * vy)
 size = (right - left, bottom - top)
 patch = (Image.merge('RGBA', tuple(sampled_tile(layer, box, size) for layer in image.split()))
          if packed_channels else sampled_tile(image, box, size))
 canvas.paste(patch, (left, top))


def atlas_texture(path, name, channel, image):
 raw, mips = n.dds_with_mips(image, independent_channels=channel != 'DiffuseSampler')
 filename = name + '.dds'
 (path / filename).write_bytes(raw)
 item = ET.Element('Item')
 usage = {'DiffuseSampler': 'DIFFUSE', 'BumpSampler': 'NORMAL', 'SpecSampler': 'SPECULAR'}
 for tag, value in (('Name', name), ('Usage', usage[channel]), ('Format', 'D3DFMT_DXT5'), ('FileName', filename)):
  ET.SubElement(item, tag).text = value
 for tag, value in (('Unk32', 128), ('ExtraFlags', 0), ('Width', image.width), ('Height', image.height), ('MipLevels', mips)):
  ET.SubElement(item, tag, {'value': str(value)})
 return item


def atlas(source, output, layout, variants, folder, *, preview_index=0):
 """Remap every existing LOD and bake all variants with identical atlas layout."""
 import hashlib, shutil

 folder = Path(folder)
 tree = ET.parse(source)
 size, padding = layout['size'], layout['padding']
 token = re.sub('[^a-zA-Z0-9]', '', folder.name)[:12].lower()
 channel_names = dict(zip(ATLAS_CHANNELS, (f'cr_atlas_{token}_{suffix}' for suffix in ('diff', 'normal', 'spec'))))
 channel_sizes = layout['channelSizes']
 defaults = {'DiffuseSampler': (0, 0, 0, 0), 'BumpSampler': (128, 128, 255, 255), 'SpecSampler': (64, 64, 64, 255)}
 mapped_shaders = {tuple(shader) for cell in layout['cells'] for shader in cell['shaders']}
 drawables = tree.getroot().findall('Item')
 model_folder = Path(source).parent.resolve()
 consumed_embedded = set()
 untouched = {node.text.casefold() for di, drawable in enumerate(drawables)
              for si, shader in enumerate(drawable.findall('ShaderGroup/Shaders/Item'))
              for param in shader.findall("Parameters/Item[@type='Texture']") if (di, si) not in mapped_shaders or param.get('name') not in channel_sizes
              if (node := param.find('Name')) is not None and node.text}
 staging, maps = [], {}
 for vi, variant in enumerate(variants):
  work_progress.update('Building atlas variations', vi, len(variants))
  target = folder / ('atlas-' + str(vi))
  target.mkdir(parents=True, exist_ok=True)
  images = {channel: Image.new('RGBA', (side, side), defaults[channel]) for channel, side in channel_sizes.items()}
  sources = {}
  for cell in layout['cells']:
   for channel, name in cell['maps'].items():
    if not name:
     continue
    path = atlas_image_path(source, variant, channel, name)
    if path not in sources:
     if not path.is_file():
      raise ValueError('Missing texture ' + name)
     sources[path] = n.load_rgba_image(path)
    atlas_patch(images[channel], sources[path], cell, size, padding, channel != 'DiffuseSampler')
  dictionary = ET.Element('TextureDictionary')
  if variant.get('xml'):
   consumed = {path.resolve() for path in sources}
   for existing in ET.parse(variant['xml']).getroot().findall('Item'):
    filename = Path(existing.findtext('FileName', '')).name
    path = Path(variant['folder']) / filename
    if path.resolve() in consumed and existing.findtext('Name', '').casefold() not in untouched:
     continue
    if not path.is_file():
     raise ValueError('Missing texture ' + existing.findtext('Name', filename))
    shutil.copyfile(path, target / filename)
    dictionary.append(copy.deepcopy(existing))
  consumed_embedded.update(path.name.casefold() for path in sources if path.parent.resolve() == model_folder)
  auxiliary = {}
  for channel, image in images.items():
   name = channel_names[channel]
   if channel == 'DiffuseSampler':
    dictionary.append(atlas_texture(target, name, channel, image))
    continue
   digest = hashlib.sha256(image.tobytes()).digest()
   entries = maps.setdefault(channel, {})
   if digest not in entries:
    entries[digest] = (atlas_texture(target, name, channel, image), target)
   auxiliary[channel] = entries[digest]
  if vi == preview_index:
   images['DiffuseSampler'].save(folder / 'atlas-preview.png')
  staging.append((variant, target, dictionary, auxiliary))

 for channel, entries in maps.items():
  if len(entries) != 1:
   continue
  item, target = next(iter(entries.values()))
  filename = item.findtext('FileName')
  shutil.copyfile(target / filename, folder / filename)
  for di in sorted({di for di, _ in mapped_shaders}):
   group = drawables[di].find('ShaderGroup')
   embedded = group.find('TextureDictionary')
   if embedded is None:
    embedded = ET.SubElement(group, 'TextureDictionary')
   embedded.append(copy.deepcopy(item))

 compiled = []
 for variant, target, dictionary, auxiliary in staging:
  for channel, (item, saved) in auxiliary.items():
   if len(maps[channel]) == 1:
    continue
   filename = item.findtext('FileName')
   if saved != target:
    shutil.copyfile(saved / filename, target / filename)
   dictionary.append(copy.deepcopy(item))
  xml = target / 'atlas.ytd.xml'
  ET.ElementTree(dictionary).write(xml, encoding='utf-8', xml_declaration=True)
  n.compile_texture_dictionary(xml, target / 'compiled')
  compiled.append({'name': variant['name'], 'path': target / 'compiled' / 'atlas.ytd', 'oldId': variant.get('id')})

 placements = {}
 for cell, assignments in zip(layout['cells'], layout['assignments']):
  for key, island, dx, dy in assignments:
   placements.setdefault(tuple(key), {})[island] = (cell, dx, dy)
 for key, geo in geometries(tree):
  if key not in placements:
   continue
  rows, offsets = geometry_rows(geo)
  at = offsets['TexCoord0']
  for island, vertices in enumerate(referenced_uv_islands(geo, len(rows))):
   cell, dx, dy = placements[key][island]
   u0, v0, u1, v1 = cell['bounds']
   x, y, w, h = cell['rect']
   for index in vertices:
    row = rows[index]
    row[at] = (x + (row[at] - dx - u0) / (u1 - u0) * w) / size
    row[at + 1] = (y + (row[at + 1] - dy - v0) / (v1 - v0) * h) / size
  n.vertex_data(geo).text = '\n' + '\n'.join(' '.join(format(value, '.9g') for value in row) for row in rows) + '\n'
 retired = {}
 for di, si in sorted(mapped_shaders):
  shader = drawables[di].findall('ShaderGroup/Shaders/Item')[si]
  for channel in channel_sizes:
   parameter = shader.find(f"Parameters/Item[@name='{channel}']/Name")
   if parameter is not None and parameter.text:
    retired.setdefault(di, set()).add(parameter.text.casefold())
    parameter.text = channel_names[channel]
 for di, previous in retired.items():
  group = drawables[di].find('ShaderGroup')
  dictionary = group.find('TextureDictionary')
  if dictionary is None:
   continue
  references = {node.text.casefold() for node in group.findall("Shaders/Item/Parameters/Item[@type='Texture']/Name") if node.text}
  for original in dictionary.findall('Item'):
   if (original.findtext('Name', '').casefold() in previous - references
       and Path(original.findtext('FileName', '')).name.casefold() in consumed_embedded):
    dictionary.remove(original)
 tree.write(output, encoding='utf-8', xml_declaration=True)
 return compiled
