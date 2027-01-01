"""Decode character-cloth control meshes without changing their native data."""
from pathlib import Path
import hashlib,math,tempfile,xml.etree.ElementTree as ET
import native_assets as n

def decode(source,folder,model_name=None):
 folder=Path(folder);folder.mkdir(parents=True,exist_ok=True);xml=folder/'physics.yld.xml'
 with n.cache_lock(folder):
  if not xml.is_file():
   with tempfile.TemporaryDirectory(dir=folder,prefix='decode-') as work:
    stage=Path(work);staged_source=stage/'physics.yld'
    staged_source.write_bytes(Path(source).read_bytes());n.bridge('decode',staged_source,stage)
    (stage/xml.name).replace(xml)
  root=ET.parse(xml).getroot();xml.touch()
 entries=root.findall('Item');short=Path(model_name or'').stem.split('^')[-1];expected='hash_'+format(n.joaat(short),'08X');chosen=next((e for e in entries if e.findtext('Name')in(short,expected)),entries[0]if len(entries)==1 else None)
 if chosen is None:raise ValueError('This YLD contains several cloth entries but none matches '+short)
 controller=chosen.find('Controller')
 if controller is None:raise ValueError('The YLD has no character cloth controller')
 raw=n.numbers(controller.findtext('Vertices',''));points=[raw[i:i+3]for i in range(0,len(raw),4)]
 if not points or len(points)>4096 or any(not math.isfinite(v)for p in points for v in p):raise ValueError('Unsupported cloth control vertex data')
 tags=[int(v)for v in controller.findtext('BoneIDs','').split()];joints=[];weights=[]
 for node in controller.findall('BoneWeightsIndices/Item'):
  ids=[n.integer(node,'Index'+str(j))for j in range(4)];joints.append([tags[i]if i<len(tags)else 0 for i in ids]);weights.append(n.vector(node,'Weights','xyzw'))
 mobility=n.numbers(controller.findtext('BridgeSimGfx/Unknown20',''));mobility=[max(0,min(1,v))for v in mobility]
 if len(mobility)!=len(points):mobility=[0 if i<len(points)*.1 else 1 for i in range(len(points))]
 constraints=[]
 for node in controller.findall('VerletCloth1/Constraints/Item')+controller.findall('VerletCloth1/Constraints2/Item'):
  a=n.integer(node,'Unknown0');b=n.integer(node,'Unknown2')
  if a>=len(points)or b>=len(points)or a==b:continue
  distance=math.sqrt(sum((points[a][i]-points[b][i])**2 for i in range(3)));constraints.append([a,b,distance])
 # Some files only expose a triangle control mesh, from which structural edges
 # can be recovered without guessing unrecognised native constraint fields.
 if not constraints:
  indices=[int(v)for v in controller.findtext('Indices','').split()];edges=set()
  for i in range(0,len(indices)-2,3):
   for a,b in [(indices[i],indices[i+1]),(indices[i+1],indices[i+2]),(indices[i+2],indices[i])]:
    if max(a,b)<len(points):edges.add(tuple(sorted((a,b))))
  constraints=[[a,b,math.sqrt(sum((points[a][i]-points[b][i])**2 for i in range(3)))]for a,b in edges]
 return {'name':chosen.findtext('Name'),'points':points,'joints':joints,'weights':weights,'mobility':mobility,'constraints':constraints,'approximation':True,'note':'Position-based preview using native control vertices, distance constraints and attachment weights. Collision capsules and solver tuning approximate the game.'}
