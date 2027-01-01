"""Custom ped previews and native resources, derived only from local assets."""
from pathlib import Path
import copy,hashlib,json,re,shutil,xml.etree.ElementTree as ET
import native_assets as n
import native_tools

def preview(records,source,data,path,store):
 identity=hashlib.sha256(json.dumps(sorted((asset['name'],asset['id']) for asset in records)).encode()).hexdigest()
 folder=Path(data)/'ped-previews'/source['id']/identity;folder.mkdir(parents=True,exist_ok=True);file=folder/'character.yft'
 if not(folder/'character.yft.xml').exists():file.write_bytes(path(source['id']).read_bytes());n.bridge('decode',file,folder)
 skeleton=n.read_skeleton(folder/'character.yft.xml')
 if not skeleton:raise ValueError('This character has no readable native skeleton')
 root=ET.parse(folder/'character.yft.xml').getroot();drawable=root.find('Drawable');meshes=[]
 prop_name=Path(source['name']).stem.casefold()+'_p'
 for asset in records:
  if not asset['name'].lower().endswith(('.ydd','.ytd')):continue
  short=asset['name'].split('^')[-1]
  if not re.match(r'^(head|uppr|lowr|feet|hair|hand|jbib|teef|eyes)_(?:diff_)?000',short)and Path(short).stem.casefold() not in (Path(source['name']).stem.casefold(),prop_name):continue
  target=folder/asset['name']
  if not target.exists():shutil.copy2(path(asset['id']),target);n.bridge('decode',target,folder)
 body_name=Path(source['name']).stem.casefold()+'.ydd'
 body=next((asset for asset in records if asset['name'].casefold()==body_name),None)
 if body:
  meshes=n.model_meshes(folder/(body['name']+'.xml'),folder,skeleton,body['name'])
 elif drawable is not None:
  model=folder/'base.ydr.xml';ET.ElementTree(copy.deepcopy(drawable)).write(model,encoding='utf-8',xml_declaration=True);meshes=n.model_meshes(model,folder,skeleton,source['name'])
 meshes=[m for m in meshes if max((max(m['positions'][i::3])-min(m['positions'][i::3])for i in range(3)),default=0)<5]
 for asset in records:
  short=asset['name'].split('^')[-1]
  if asset['name'].lower().endswith('.ydd')and re.match(r'^(head|uppr|lowr|feet|hair|hand|jbib|teef|eyes)_000',short):meshes+=n.model_meshes(folder/(asset['name']+'.xml'),folder,skeleton,asset['name'])
 if not meshes:raise ValueError('Import this ped’s accompanying YDD/YTD files with its YFT to preview its body')
 for asset in records:
  if asset['name'].casefold()==prop_name+'.ydd':
   meshes+=n.model_meshes(folder/(asset['name']+'.xml'),folder,skeleton,asset['name'])

 animations=[];tags={bone['tag']for bone in skeleton};gender='female'if'mp_f_'in source['name'].lower()else'male';default=n.DEFAULTS/gender/'character.json'
 if default.is_file():
  for clip in json.loads(default.read_text('utf-8')).get('animations',[]):
   tracks=[track for track in clip['tracks']if track['tag']in tags]
   if len(tracks)>=max(8,len(clip['tracks'])*.6):animations.append({**clip,'tracks':tracks})
 cloth=None
 if any(mesh.get('clothBindings')for mesh in meshes):
  candidates=[a for a in records if a['name'].lower().endswith('.yld')]
  if len(candidates)!=1:raise ValueError('Import exactly one matching YLD to preview this character’s cloth geometry')
  import cloth_physics
  cloth=cloth_physics.decode(path(candidates[0]['id']),folder/'physics',Path(source['name']).stem)
 output={'format':'clothroom-native/1','name':Path(source['name']).stem,'skeleton':skeleton,'meshes':meshes,'offset':.97,'animations':animations,'cloth':cloth};file=folder/'character.native.json';file.write_text(json.dumps(output),'utf-8');return store(Path(source['name']).stem+'.native.json',file)

def ped_metadata(name,source_name,folder):
 template=Path(folder)/'peds-template.meta'
 if not template.exists():
  request=Path(folder)/'ped-template-request.json';request.write_text(json.dumps({'game':str(n.find_game_installation()),'ped':source_name}),'utf-8');n.bridge('stock-ped-template',request,folder)
 tree=ET.parse(template);entry=tree.getroot().find('InitDatas/Item');old=entry.findtext('Name')
 for node in entry.iter():
  if node.text and node.text.strip()==old:node.text=name
  elif node.text and node.text.strip()==old+'_p':node.text=name+'_p'
 return ET.tostring(tree.getroot(),encoding='utf-8',xml_declaration=True)

def build(project,path,data):
 definition=project.get('customPed')
 if not definition:return {},[]
 name=definition['name']
 if not re.fullmatch(r'[a-z][a-z0-9_]{2,39}',name):raise ValueError('Use a ped name of 3–40 lowercase letters, numbers or underscores')
 resource='clothroom_ped_'+name;folder=Path(data)/'custom-peds'/project['id'];folder.mkdir(parents=True,exist_ok=True);files={};gender=definition.get('gender','male');base='mp_'+('f'if gender=='female'else'm')+'_freemode_01'
 if definition.get('sourceYft'):
  old=Path(definition['sourceName']).stem;records=definition['files']
  for record in records:
   if Path(record['name']).suffix.lower()not in ('.yft','.ydd','.ytd','.ymt','.yld','.yed','.ycd'):continue
   filename=record['name'];filename=name+filename[len(old):]if filename.startswith(old)else name+'^'+filename
   files[resource+'/stream/'+filename]=path(record['id']).read_bytes()
  files[resource+'/peds.meta']=ped_metadata(name,definition.get('templatePed')or base,folder)
 else:
  # A whole-body mesh is split into streamed head, torso, legs and feet so
  # ordinary GTA component replacement can still dress the new character.
  source=path(definition['body']);file=folder/'body.ydd';file.write_bytes(source.read_bytes());n.bridge('decode',file,folder);tree=ET.parse(folder/'body.ydd.xml');skeleton=n.read_skeleton(next((n.DEFAULTS/gender).glob('mp_*_freemode_01.yft.xml')));components={0:'head',3:'uppr',4:'lowr',6:'feet'};part_entries=[]
  for ci,component in components.items():
   part=copy.deepcopy(tree);total=0
   for _,geo in native_tools.geometries(part):
    rows,offsets=native_tools.geometry_rows(geo);indices=[int(v)for v in geo.findtext('IndexBuffer/Data','').split()];palette=[int(v)for v in geo.findtext('BoneIDs','').split()];keep=[]
    for at in range(0,len(indices),3):
     votes={key:0 for key in components}
     for index in indices[at:at+3]:
      row=rows[index]
      for joint,weight in zip(row[offsets['BlendIndices']:offsets['BlendIndices']+4],row[offsets['BlendWeights']:offsets['BlendWeights']+4]):
       bone=palette[int(joint)]if int(joint)<len(palette)else int(joint);label=skeleton[bone]['name']if bone<len(skeleton)else'';group=0 if any(s in label for s in ('Head','Neck','FACIAL','FB_'))else 6 if any(s in label for s in ('Foot','Toe'))else 4 if any(s in label for s in ('Thigh','Calf','Pelvis'))else 3;votes[group]+=weight
     if max(votes,key=votes.get)==ci:keep+=indices[at:at+3]
    geo.find('IndexBuffer/Data').text=' '.join(map(str,keep));total+=len(keep)//3
   if not total:continue
   for drawable in part.getroot().findall('Item'):
    drawable.find('Name').text=component+'_000_u'
    for model in drawable.findall('DrawableModelsHigh/Item'):
     geometries=model.find('Geometries')
     for geo in list(geometries):
      if not geo.findtext('IndexBuffer/Data','').strip():geometries.remove(geo)
   xml=folder/(component+'.ydd.xml');part.write(xml,encoding='utf-8',xml_declaration=True);n.bridge('encode',xml,folder/'compiled');files[resource+'/stream/'+name+'^'+component+'_000_u.ydd']=(folder/'compiled'/(component+'.ydd')).read_bytes();part_entries.append({'component':ci,'drawable':0,'textures':1})
  yft=next((n.DEFAULTS/gender).glob('mp_*_freemode_01.yft.xml'));fragment=ET.parse(yft);fragment.getroot().find('Name').text='pack:/'+name;xml=folder/(name+'.yft.xml');fragment.write(xml,encoding='utf-8',xml_declaration=True);n.bridge('encode',xml,folder/'compiled');files[resource+'/stream/'+name+'.yft']=(folder/'compiled'/(name+'.yft')).read_bytes()
  from pack_builder import metadata
  meta=metadata('',part_entries);meta.set('name',name);xml=folder/(name+'.ymt.xml');ET.ElementTree(meta).write(xml,encoding='utf-8',xml_declaration=True);n.bridge('encode',xml,folder/'compiled');files[resource+'/stream/'+name+'.ymt']=(folder/'compiled'/(name+'.ymt')).read_bytes();files[resource+'/peds.meta']=ped_metadata(name,base,folder)
 files[resource+'/fxmanifest.lua']=("fx_version 'cerulean'\ngame 'gta5'\nfiles { 'peds.meta' }\ndata_file 'PED_METADATA_FILE' 'peds.meta'\n").encode();files[resource+'/README.txt']=("Spawn model: "+name+"\nCustom body partitioning and nearest-body rigging are experimental. Check every body part and animation in game.\n").encode();return files,[resource]
