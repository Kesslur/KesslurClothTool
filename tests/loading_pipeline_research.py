import sys,pathlib,json,tempfile,time,collections
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import native_assets as n
from native_smoke import ART
root=pathlib.Path.cwd();workspace=root/'dist/Clothroom-v0.7/workspace';project=json.loads((workspace/'projects/9f130761-306f-4180-b3e8-dd18cc345dbb.json').read_text(encoding='utf-8'));assets=project['assets'];asset_by_id={a['id']:a for a in assets};items=[i for i in project['items']if i.get('nativeSource')in asset_by_id];items.sort(key=lambda i:asset_by_id[i['nativeSource']].get('size',0),reverse=True);selected=[];seen=set()
for item in items:
 if item.get('component')not in seen:selected.append(item);seen.add(item.get('component'))
 if len(selected)==6:break
bridge=n.bridge;meshes=n.model_meshes;report=[];events=[]
def measured_bridge(*args,**kw):
 start=time.perf_counter()
 try:return bridge(*args,**kw)
 finally:events.append({'phase':'native_decode','command':args[0],'seconds':time.perf_counter()-start})
def measured_meshes(*args,**kw):
 start=time.perf_counter()
 try:return meshes(*args,**kw)
 finally:events.append({'phase':'python_mesh_and_texture_conversion','seconds':time.perf_counter()-start})
n.bridge=measured_bridge;n.model_meshes=measured_meshes
with tempfile.TemporaryDirectory()as d:
 for index,item in enumerate(selected):
  events=[];source=next(a for a in assets if a['id']==item['nativeSource']and a['name']==item.get('sourceName')and a.get('resourceName')==item.get('sourceResource'));records=[a for a in assets if a.get('resourceName')==source.get('resourceName')];companions=n.companion_textures(source['name'],records);chosen=next((a for a in records if a['id']==item.get('nativeTextureSource')),None)
  if chosen:companions=[chosen]
  folder=pathlib.Path(d)/str(index);start=time.perf_counter()
  try:
   result=n.preview_model(workspace/'assets'/source['id'],folder,item.get('gender')or'male',[(a['name'],workspace/'assets'/a['id'])for a in companions],source['name'],texture_limit=2048);total=time.perf_counter()-start;start=time.perf_counter();payload=json.dumps(result,separators=(',',':')).encode();encoding=time.perf_counter()-start;uris={m[key]for m in result['meshes']for key in ['image','normalMap','roughnessMap']if m.get(key)}
   entry={'component':item.get('component'),'native_model_bytes':(workspace/'assets'/source['id']).stat().st_size,'native_texture_bytes':sum((workspace/'assets'/a['id']).stat().st_size for a in companions),'xml_bytes':(folder/'clothing.ydd.xml').stat().st_size,'json_bytes':len(payload),'mesh_count':len(result['meshes']),'triangles':sum(len(m['indices'])//3 for m in result['meshes']),'base64_texture_chars':sum(len(uri)for uri in uris),'cold_preview_seconds':round(total,4),'json_encode_seconds':round(encoding,4),'phases':[{**e,'seconds':round(e['seconds'],4)}for e in events]};report.append(entry);print(json.dumps(entry),flush=True)
  except Exception as error:report.append({'component':item.get('component'),'error':str(error)});print('ERROR',item.get('component'),str(error),flush=True)
(ART/'loading-pipeline-research.json').write_text(json.dumps(report,indent=2))
