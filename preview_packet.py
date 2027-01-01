"""Versioned preview buffers and immutable texture resources; never changes sources."""
from pathlib import Path
import array,base64,hashlib,json,os,re,struct,sys,tempfile,time
MIME='application/vnd.kesslur.preview'
FIELDS={'positions':'f','normals':'f','uvs':'f','uvs1':'f','uvs2':'f','tangents':'f','gtaColour0':'f','gtaColour1':'f','weights':'f','vertexLight':'f','joints':'H','indices':None}

def atomic_bytes(path,data):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.NamedTemporaryFile(dir=path.parent,delete=False)as f:f.write(data);temporary=f.name
 try:os.replace(temporary,path)
 finally:
  if os.path.exists(temporary):os.unlink(temporary)

def encode(data,store):
 """Return one packed geometry packet. All texture bytes are stored once by SHA256."""
 buffers=[];chunks=[];cursor=0;resources={}
 def texture(value):
  if not isinstance(value,str)or not value.startswith(('data:image/','data:application/x-dds')):return value
  if value not in resources:
   header,payload=value.split(',',1)
   if ';base64'not in header:raise ValueError('Unsupported inline preview texture')
   content=base64.b64decode(payload,validate=True);ext='dds'if'application/x-dds'in header else'jpg'if'jpeg'in header else'webp'if'webp'in header else'png';record=store('preview-texture.'+ext,content);resources[value]='/assets/'+record['id']+'/'+record['name']
  return resources[value]
 def packed(values,kind):
  nonlocal cursor
  if kind is None:
   if isinstance(values,array.array) and values.typecode in ('H','I'):kind=values.typecode
   else:kind='H'if max(values,default=0)<=65535 else'I'
  if not isinstance(values,array.array) or values.typecode!=kind or sys.byteorder!='little':
   values=array.array(kind,values)
   if sys.byteorder!='little':values.byteswap()
  padding=(-cursor)%4
  if padding:chunks.append(b'\0'*padding);cursor+=padding
  descriptor={'type':{'f':'f32','H':'u16','I':'u32'}[kind],'offset':cursor,'count':len(values)};buffers.append(descriptor);blob=values.tobytes();chunks.append(blob);cursor+=len(blob);return {'$buffer':len(buffers)-1}
 def walk(node):
  if isinstance(node,dict):
   result={}
   for key,value in node.items():
    if key in FIELDS and isinstance(value,(list,tuple,array.array))and value and isinstance(value[0],(int,float)):result[key]=packed(value,FIELDS[key])
    elif key in ('image','normalMap','roughnessMap','detailMap','secondaryImage','resource')and isinstance(value,str):result[key]=texture(value)
    elif key=='textures'and isinstance(value,dict):result[key]={name:texture(uri)for name,uri in value.items()}
    else:result[key]=walk(value)
   return result
  if isinstance(node,list):return[walk(item)for item in node]
  return node
 document=walk(data);metadata=json.dumps({'version':1,'buffers':buffers,'document':document},separators=(',',':'),ensure_ascii=False,allow_nan=False).encode();padding=(-len(metadata))%4;header=struct.pack('<4sIII',b'KCTP',1,len(metadata),cursor)
 return header+metadata+b'\0'*padding+b''.join(chunks)

def cached_textures_available(packet, assets):
 """Check external image dependencies without reading the geometry buffers."""
 try:
  packet=Path(packet)
  with packet.open('rb') as source:
   stat=os.fstat(source.fileno())
   magic,version,length,size=struct.unpack('<4sIII',source.read(16))
   if magic!=b'KCTP' or version!=1:return False
   if 16+length+(-length)%4+size!=stat.st_size:return False
   metadata=source.read(length)
   if len(metadata)!=length:return False
  ids=set(re.findall(rb'/assets/([a-f0-9]{64})/preview-texture[.]',metadata))
  if not all((Path(assets)/identity.decode('ascii')).is_file() for identity in ids):return False
  # Keep actively used packets warm without writing timestamps on every request.
  if time.time()-stat.st_mtime>3600:
   try:os.utime(packet,None)
   except OSError:pass
  return True
 except (OSError,struct.error):
  return False

def decode(blob,*,typed=False):
 """Reference decoder for round-trip tests and native renderer fixtures."""
 if len(blob)<16:raise ValueError('Truncated preview packet')
 magic,version,length,size=struct.unpack_from('<4sIII',blob)
 if magic!=b'KCTP'or version!=1:raise ValueError('Unknown preview packet')
 start=16+length+(-length)%4
 if start+size!=len(blob):raise ValueError('Invalid preview packet length')
 header=json.loads(blob[16:16+length]);descriptors=header['buffers']
 def walk(node):
  if isinstance(node,dict):
   if set(node)=={'$buffer'}:
    index=node['$buffer']
    if not isinstance(index,int)or index<0 or index>=len(descriptors):raise ValueError('Invalid preview buffer reference')
    d=descriptors[index];kind={'f32':'f','u16':'H','u32':'I'}[d['type']];width=array.array(kind).itemsize;end=d['offset']+d['count']*width
    if not isinstance(d['offset'],int)or not isinstance(d['count'],int)or d['count']<0 or d['offset']<0 or d['offset']%4 or end>size:raise ValueError('Invalid preview buffer')
    values=array.array(kind);values.frombytes(memoryview(blob)[start+d['offset']:start+end])
    if sys.byteorder!='little':values.byteswap()
    return values if typed else values.tolist()
   return{k:walk(v)for k,v in node.items()}
  if isinstance(node,list):return[walk(v)for v in node]
  return node
 return walk(header['document'])
