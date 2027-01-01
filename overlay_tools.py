"""Edit original facial overlay dictionaries while preserving other styles."""
from pathlib import Path
from collections import defaultdict
import json,re,uuid,xml.etree.ElementTree as ET
from PIL import Image
import native_assets as n
from studio_native import put_image

def catalog(data):
 folder=Path(data)/'overlay-cache';folder.mkdir(exist_ok=True);file=folder/'overlay-catalog.json'
 if not file.exists():n.bridge('stock-overlay-catalog',n.find_game_installation(),folder)
 return json.loads(file.read_text('utf-8'))

def extract(data,identity,store):
 entry=next((e for e in catalog(data)if e['id']==identity),None)
 if not entry:raise ValueError('Unknown local overlay dictionary')
 folder=Path(data)/'overlay-cache'/identity;folder.mkdir(exist_ok=True);source=entry['asset'];file=folder/source['name']
 if not file.exists():
  request=folder/'extract.json';request.write_text(json.dumps({'game':str(n.find_game_installation()),'files':[source]}),'utf-8');n.bridge('stock-extract',request,folder)
 xml=folder/(source['name']+'.xml')
 if not xml.exists():n.bridge('decode',file,folder)
 source_record=store(source['name'],file);images=[]
 for node in ET.parse(xml).getroot().findall('Item'):
  image_file=folder/Path(node.findtext('FileName')).name;preview=image_file.with_suffix('.png')
  if not preview.exists():
   with Image.open(image_file)as image:image=image.convert('RGBA');image.thumbnail((192,192));image.save(preview)
  images.append({'name':node.findtext('Name'),'width':n.integer(node,'Width'),'height':n.integer(node,'Height'),'preview':store(preview.name,preview)})
 return {'source':source_record,'textures':images}

def build(project,path,folder):
 overlays=project.get('facialOverlays',[])
 if not overlays:return {},[]
 groups=defaultdict(list)
 for overlay in overlays:groups[overlay['sourceName']].append(overlay)
 root=Path(folder)/'facial-overlays';root.mkdir(parents=True,exist_ok=True);resource='clothroom_facial_overlays';files={}
 for source_name,changes in groups.items():
  if not source_name.endswith('.ytd')or Path(source_name).name!=source_name:raise ValueError('Invalid overlay dictionary filename')
  work=root/uuid.uuid4().hex;work.mkdir();source=work/source_name;source.write_bytes(path(changes[0]['source']).read_bytes());n.bridge('decode',source,work);tree=ET.parse(work/(source_name+'.xml'))
  for change in changes:
   node=next((t for t in tree.getroot().findall('Item')if t.findtext('Name')==change['texture']),None)
   if node is None:raise ValueError('The original overlay texture no longer exists: '+change['texture'])
   with Image.open(path(change['image']))as image:image=image.convert('RGBA').resize((n.integer(node,'Width'),n.integer(node,'Height')),Image.Resampling.LANCZOS)
   put_image(node,image,work/(node.findtext('Name')+'.dds'))
  xml=work/(source_name+'.xml');tree.write(xml,encoding='utf-8',xml_declaration=True);n.bridge('encode',xml,work/'compiled');files[resource+'/stream/'+source_name]=(work/'compiled'/source_name).read_bytes()
 files[resource+'/fxmanifest.lua']=b"fx_version 'cerulean'\ngame 'gta5'\n";files[resource+'/overlay-changes.json']=json.dumps(overlays,indent=2).encode();return files,[resource]

def image(data,body,path,store):
 folder=Path(data)/'overlay-images'/body['id'];folder.mkdir(parents=True,exist_ok=True);file=folder/'source.ytd'
 if not(folder/'source.ytd.xml').exists():file.write_bytes(path(body['id']).read_bytes());n.bridge('decode',file,folder)
 node=next((t for t in ET.parse(folder/'source.ytd.xml').getroot().findall('Item')if t.findtext('Name')==body['texture']),None)
 if node is None:raise ValueError('Unknown facial overlay image')
 output=folder/(node.findtext('Name')+'.png')
 if not output.exists():
  with Image.open(folder/Path(node.findtext('FileName')).name)as image:image.convert('RGBA').save(output)
 return store(output.name,output)
