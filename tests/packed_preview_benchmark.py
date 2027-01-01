"""Measure the user's largest vest without modifying their source files."""
import pathlib,sys,json,tempfile,time,hashlib,shutil
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import preview_packet as p,native_assets as n,native_worker
ROOT=pathlib.Path.cwd();workspace=ROOT/'dist/Clothroom-v0.7/workspace';project=json.loads((workspace/'projects/9f130761-306f-4180-b3e8-dd18cc345dbb.json').read_text(encoding='utf-8'));byid={a['id']:a for a in project['assets']};item=max((i for i in project['items']if i.get('component')=='task'and i.get('nativeSource')in byid),key=lambda i:byid[i['nativeSource']].get('size',0));source=byid[item['nativeSource']];records=[a for a in project['assets']if a.get('resourceName')==item.get('sourceResource')];textures=n.companion_textures(item['sourceName'],records);chosen=next((a for a in records if a['id']==item.get('nativeTextureSource')),None)
if chosen:textures=[chosen]
with tempfile.TemporaryDirectory(dir=ROOT/'build')as tmp:
 folder=pathlib.Path(tmp);data=n.preview_model(workspace/'assets'/source['id'],folder/'model',item.get('gender')or'male',[(a['name'],workspace/'assets'/a['id'])for a in textures],item['sourceName']);assets={}
 def store(name,blob):
  identity=hashlib.sha256(blob).hexdigest();assets[identity]=blob;return {'id':identity,'name':name}
 old=len(json.dumps(data,separators=(',',':')).encode());at=time.perf_counter();packet=p.encode(data,store);elapsed=time.perf_counter()-at
 report={'old_json_bytes':old,'binary_geometry_bytes':len(packet),'unique_texture_bytes':sum(map(len,assets.values())),'total_first_load_bytes':len(packet)+sum(map(len,assets.values())),'binary_encode_seconds':round(elapsed,4),'duplicate_inline_textures_removed':True,'cached_switch_geometry_bytes':len(packet)};report['total_payload_reduction_percent']=round((1-report['total_first_load_bytes']/old)*100,2);assert report['total_payload_reduction_percent']>80,report
 native=folder/'worker-source.ydd';shutil.copyfile(workspace/'assets'/source['id'],native)
 at=time.perf_counter();n.bridge('decode',native,folder/'worker-one');report['resident_decode_seconds']=round(time.perf_counter()-at,4)
 # A bad request must not poison the resident worker pool.
 bad=folder/'bad.ydd';bad.write_bytes(b'bad')
 try:n.bridge('decode',bad,folder/'bad-output')
 except ValueError:pass
 else:raise AssertionError('Bad native input was accepted')
 n.bridge('decode',native,folder/'worker-recovery');report['worker_recovered_after_bad_input']=True;native_worker.close()
 (ROOT/'tests/artifacts/packed-preview-benchmark.json').write_text(json.dumps(report,indent=2));print(report,flush=True)
