"""Local tattoo decoration collections and native image dictionaries."""
from pathlib import Path
import json,math,re,xml.etree.ElementTree as ET
from PIL import Image
import native_assets as n

ZONES={'ZONE_TORSO','ZONE_HEAD','ZONE_LEFT_ARM','ZONE_RIGHT_ARM','ZONE_LEFT_LEG','ZONE_RIGHT_LEG'}

def build(project,path,cache):
 tattoos=project.get('tattoos',[])
 if not tattoos:return {},[]
 folder=Path(cache)/'tattoos';folder.mkdir(parents=True,exist_ok=True);resource='clothroom_'+re.sub(r'[^a-z0-9_]','_',project.get('name','design').lower())[:20]+'_tattoos';collection=resource+'_overlays';root=ET.Element('PedDecorationCollection');ET.SubElement(root,'bRequiredForSync',{'value':'true'});presets=ET.SubElement(root,'presets');files={};catalog=[]
 for index,tattoo in enumerate(tattoos):
  zone=tattoo.get('zone','ZONE_TORSO')
  if zone not in ZONES:raise ValueError('Unknown tattoo body zone')
  gender=tattoo.get('gender','male')
  if gender not in ('male','female'):raise ValueError('Choose male or female for each tattoo placement')
  name=resource+'_'+str(index).zfill(3)+'_'+gender[0];texture_name=name;dictionary=ET.Element('TextureDictionary');node=ET.SubElement(dictionary,'Item')
  for key,value in [('Name',texture_name),('Usage','DIFFUSE'),('Format','D3DFMT_DXT5'),('FileName',name+'.dds')]:ET.SubElement(node,key).text=value
  for key,value in [('Unk32',128),('ExtraFlags',0)]:ET.SubElement(node,key,{'value':str(value)})
  with Image.open(path(tattoo.get('rendered')or tattoo['image']))as opened:image=opened.convert('RGBA');image.thumbnail((2048,2048),Image.Resampling.LANCZOS)
  from studio_native import put_image
  put_image(node,image,folder/(name+'.dds'));xml=folder/(name+'.ytd.xml');ET.ElementTree(dictionary).write(xml,encoding='utf-8',xml_declaration=True);n.bridge('encode',xml,folder/'compiled');files[resource+'/stream/'+name+'.ytd']=(folder/'compiled'/(name+'.ytd')).read_bytes()
  item=ET.SubElement(presets,'Item');uv=tattoo.get('uv',[.5,.5]);scale=tattoo.get('scale',[.2,.2]);rotation=float(tattoo.get('rotation',0))
  if len(uv)!=2 or len(scale)!=2 or any(not math.isfinite(float(v))for v in [*uv,*scale,rotation])or not all(0<abs(float(v))<=2 for v in scale):raise ValueError('Invalid tattoo position or scale')
  ET.SubElement(item,'uvPos',dict(zip('xy',map(str,uv))));ET.SubElement(item,'scale',dict(zip('xy',map(str,scale))));ET.SubElement(item,'rotation',{'value':str(rotation)})
  for key,value in [('nameHash',name),('txdHash',name),('txtHash',texture_name),('zone',zone),('type','TYPE_TATTOO'),('faction','FM'),('garment','All'),('gender','GENDER_'+gender.upper()),('award',''),('awardLevel','')]:ET.SubElement(item,key).text=value or None
  catalog.append({'name':tattoo.get('name','Tattoo '+str(index+1)),'collection':collection,'overlay':name,'gender':gender,'zone':zone,'price':int(tattoo.get('price',0))})
 ET.SubElement(root,'nameHash').text=collection;files[resource+'/'+collection+'.xml']=ET.tostring(root,encoding='utf-8',xml_declaration=True);files[resource+'/tattoos.json']=json.dumps(catalog,indent=2).encode();files[resource+'/fxmanifest.lua']=("fx_version 'cerulean'\ngame 'gta5'\nfiles { '"+collection+".xml', 'tattoos.json' }\ndata_file 'PED_OVERLAY_FILE' '"+collection+".xml'\nclient_script 'preview.lua'\n").encode()
 files[resource+'/preview.lua']=("local tattoos=json.decode(LoadResourceFile(GetCurrentResourceName(),'tattoos.json'))\nRegisterCommand('cttattoo',function(_,args) local i=tonumber(args[1]) or 1 local t=tattoos[i] if t then AddPedDecorationFromHashes(PlayerPedId(),joaat(t.collection),joaat(t.overlay)) end end,false)\n").encode();files[resource+'/INSTALL.txt']=b'Load this resource at server startup. The native decoration collection and textures are included. /cttattoo 1 applies the first design to your character. Import tattoos.json into your appearance framework as appropriate. Desktop placement uses native UV channels but still needs an in-game positioning check.\n'
 return files,[resource]
