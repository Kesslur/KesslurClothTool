"""Local editor folders, project recovery and self-contained image operations."""
from pathlib import Path
import hashlib,json,shutil,uuid
from PIL import Image

SESSIONS={}

def start(data,body,path):
 identity=uuid.uuid4().hex;folder=Path(data)/'live-edit'/identity;folder.mkdir(parents=True,exist_ok=True);kind=body.get('kind','diffuse');source=path(body['id']);suffix='.glb'if kind=='model'else'.png';target=folder/('edit'+suffix)
 if suffix=='.png':
  with Image.open(source)as image:image.convert('RGBA').save(target)
 else:shutil.copy2(source,target)
 SESSIONS[identity]={'file':target,'digest':hashlib.sha256(target.read_bytes()).hexdigest(),'kind':kind}
 return {'session':identity,'folder':str(folder.resolve()),'file':str(target.resolve()),'kind':kind}

def poll(body,store):
 session=SESSIONS.get(body['session'])
 if not session:raise ValueError('This edit session has ended')
 target=session['file']
 if not target.exists():return {'changed':False}
 try:
  raw=target.read_bytes();digest=hashlib.sha256(raw).hexdigest()
  if digest==session['digest']:return {'changed':False}
  # A save can briefly leave the file incomplete. Do not advance the digest
  # until decoding succeeds; the next poll retries the same file.
  if session['kind']!='model':
   with Image.open(target)as image:image.verify()
  elif raw[:4]!=b'glTF':return {'changed':False,'saving':True}
  record=store(target.name,target);session['digest']=digest;return {'changed':True,'asset':record,'kind':session['kind']}
 except (OSError,ValueError):return {'changed':False,'saving':True}

def recover(project,folder,store):
 folder=Path(folder).expanduser().resolve()
 if not folder.is_dir():raise ValueError('Choose an existing local folder')
 wanted={a['name'].lower():[]for a in project.get('assets',[])}
 for a in project.get('assets',[]):wanted[a['name'].lower()].append(a)
 found=[];checked=0
 for file in folder.rglob('*'):
  if not file.is_file()or any(p in ('.git','node_modules')for p in file.relative_to(folder).parts):continue
  checked+=1
  if checked>100000:break
  candidates=wanted.get(file.name.lower(),[])
  if not candidates:continue
  record=store(file.name,file)
  for expected in candidates:
   if record['id']==expected['id']:found.append(expected['id'])
 return {'recovered':sorted(set(found)),'checked':checked,'note':'Only exact content matches restore an existing asset ID.'}

def quick_look(source,name,assets,folder,path):
 import native_assets as native
 folder=Path(folder);folder.mkdir(parents=True,exist_ok=True);file=folder/'clothing.ydd'
 if not(folder/'clothing.ydd.xml').exists():file.write_bytes(Path(source).read_bytes());native.bridge('decode',file,folder)
 for a in native.companion_textures(name,assets):
  target=folder/a['name']
  if not target.exists():shutil.copy2(path(a['id']),target);native.bridge('decode',target,folder)
 skeleton=native.read_skeleton(folder/'clothing.ydd.xml')
 if not skeleton:skeleton=[{'name':'Bone_'+str(i),'tag':i,'parent':-1,'index':i,'position':[0,0,0],'rotation':[0,0,0,1],'scale':[1,1,1]}for i in range(256)]
 meshes=native.model_meshes(folder/'clothing.ydd.xml',folder,skeleton,name)
 return {'format':'clothroom-native/1','name':name,'skeleton':skeleton,'meshes':meshes,'animations':[],'offset':0}
