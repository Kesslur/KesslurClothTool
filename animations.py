"""Read-only, lazy animation browsing across the installed game and DLC archives."""
import json,hashlib,re
import native_assets as n

def folder():
 p=n.DEFAULTS.parent/'animations';p.mkdir(parents=True,exist_ok=True);return p

def run(command,output,extra=None):
 game=n.find_game_installation()
 if game is None:raise ValueError('Select a GTA V Legacy installation to browse its animations')
 output.mkdir(parents=True,exist_ok=True);request=output/'request.json';request.write_text(json.dumps({'game':str(game),**(extra or{})}),encoding='utf-8');n.bridge(command,request,output)

def catalog():
 root=folder()
 with n.cache_lock(root):
  file=root/'catalog.json'
  if not file.is_file():run('animation-catalog',root)
  return json.loads(file.read_text('utf-8'))

def entry(identity):
 if not isinstance(identity,str)or not re.fullmatch('[a-f0-9]{64}',identity):raise ValueError('Invalid animation dictionary')
 found=next((e for e in catalog()if e['id']==identity),None)
 if not found:raise ValueError('Animation dictionary not found')
 return found

def names(identity):
 e=entry(identity);root=folder()/identity
 with n.cache_lock(root):
  file=root/'names.json'
  if not file.is_file():run('animation-names',root,e)
  return json.loads(file.read_text('utf-8'))

def clip(identity,name):
 if name not in names(identity):raise ValueError('That clip is not in this animation dictionary')
 e=entry(identity);root=folder()/identity/'sampling-v2'/hashlib.sha256(name.encode()).hexdigest()
 with n.cache_lock(root):
  file=root/'clip.json'
  if not file.is_file():run('animation-clip',root,{**e,'clip':name})
  return json.loads(file.read_text('utf-8'))
