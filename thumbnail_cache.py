"""Persistent, visual-signature keyed thumbnail reuse across local projects."""
import re,json,base64
from pathlib import Path
from PIL import Image
import io
import tempfile,os

def atomic_json(path,value):
 with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False)as stream:
  json.dump(value,stream);temporary=stream.name
 try:os.replace(temporary,path)
 finally:
  if os.path.exists(temporary):os.unlink(temporary)

def key_path(root,key):
 if not isinstance(key,str)or not re.fullmatch('[a-f0-9]{64}',key):raise ValueError('Invalid thumbnail key')
 return Path(root)/'thumbnail-cache'/key[:2]/(key+'.json')

MAX_PNG_BYTES=2*1024*1024

def save_png(root,key,data,store_asset):
 path=key_path(root,key)
 if len(data)>MAX_PNG_BYTES:raise ValueError('Thumbnail too large')
 with Image.open(io.BytesIO(data))as image:
  if image.format!='PNG'or image.size!=(320,384):raise ValueError('Invalid thumbnail image')
  image.verify()
 record=store_asset('thumbnail.png',data);path.parent.mkdir(parents=True,exist_ok=True);atomic_json(path,record)
 return record

def request(root,body,asset_path,store_asset):
 if 'data'in body:
  return save_png(root,body.get('key'),base64.b64decode(body['data'],validate=True),store_asset)
 keys=body.get('keys',[])
 if not isinstance(keys,list)or len(keys)>128:raise ValueError('Too many thumbnail keys')
 records={}
 for key in keys:
  path=key_path(root,key)
  if path.is_file():
   try:
    record=json.loads(path.read_text('utf-8'))
    if asset_path(record['id']).is_file():records[key]=record
   except (OSError,ValueError,KeyError):pass
 return records
