import sys,pathlib,json,tempfile,time,threading,base64
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets as n
from native_smoke import ART
from playwright.sync_api import sync_playwright
workspace=pathlib.Path.cwd()/'dist/Clothroom-v0.7/workspace';project=json.loads((workspace/'projects/9f130761-306f-4180-b3e8-dd18cc345dbb.json').read_text(encoding='utf-8'));assets=project['assets'];byid={a['id']:a for a in assets};item=max((i for i in project['items']if i.get('component')=='task'and i.get('nativeSource')in byid),key=lambda i:byid[i['nativeSource']].get('size',0));source=next(a for a in assets if a['id']==item['nativeSource']and a['name']==item['sourceName']and a.get('resourceName')==item.get('sourceResource'));records=[a for a in assets if a.get('resourceName')==source.get('resourceName')];textures=n.companion_textures(source['name'],records);chosen=next((a for a in records if a['id']==item.get('nativeTextureSource')),None)
if chosen:textures=[chosen]
with tempfile.TemporaryDirectory()as d:
 root=pathlib.Path(d);packet=n.preview_model(workspace/'assets'/source['id'],root/'model',item.get('gender')or'male',[(a['name'],workspace/'assets'/a['id'])for a in textures],source['name']);payload=json.dumps(packet,separators=(',',':')).encode();(root/'fixture.json').write_bytes(payload)
 all_uris=[m[k]for m in packet['meshes']for k in ['image','normalMap','roughnessMap']if m.get(k)];unique=set(all_uris);numeric=0
 for m in packet['meshes']:
  numeric+=sum(len(m.get(k,[]))*4 for k in ['positions','normals','uvs','uvs1','weights']);numeric+=len(m.get('joints',[]))*2;numeric+=len(m.get('indices',[]))*(2 if max(m.get('indices',[]),default=0)<65536 else 4)
 report={'payload_bytes':len(payload),'repeated_texture_uri_chars':sum(map(len,all_uris)),'unique_texture_uri_chars':sum(map(len,unique)),'duplicate_texture_uri_chars':sum(map(len,all_uris))-sum(map(len,unique)),'estimated_typed_geometry_bytes':numeric,'unique_png_bytes':sum(len(base64.b64decode(uri.split(',')[1]))for uri in unique),'browser_runs':[]}
 class Handler(server.Handler):
  def do_GET(self):
   if self.path=='/fixture.json':return self.send_file(root/'fixture.json','application/json')
   return super().do_GET()
 server.DATA=root;server.ASSETS=root/'assets';server.PROJECTS=root/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.LocalServer(('127.0.0.1',0),Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   for name,args in [('automatic_gpu',[]),('software_test_renderer',['--enable-unsafe-swiftshader','--use-angle=swiftshader'])]:
    browser=p.chromium.launch(headless=True,args=args);page=browser.new_page(viewport={'width':900,'height':900});page.goto('http://127.0.0.1:'+str(http.server_port)+'/app/experience.css');page.set_content('<script type="importmap">{"imports":{"three":"/vendor/three.module.js","three/addons/":"/vendor/addons/"}}</script><div id="view" style="width:800px;height:800px"></div>')
    result=page.evaluate('''async()=>{const output={},start=performance.now(),response=await fetch('/fixture.json'),buffer=await response.arrayBuffer();output.fetch_ms=performance.now()-start;let at=performance.now();const text=new TextDecoder().decode(buffer);output.utf8_decode_ms=performance.now()-at;at=performance.now();const data=JSON.parse(text);output.json_parse_ms=performance.now()-at;const {DressingRoom}=await import('/app/scene.js');at=performance.now();const view=new DressingRoom(document.getElementById('view'),()=>{});view.renderer.setAnimationLoop(null);output.renderer_init_ms=performance.now()-at;const gl=view.renderer.getContext(),debug=gl.getExtension('WEBGL_debug_renderer_info');output.gpu=debug?gl.getParameter(debug.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER);at=performance.now();const model=await view.nativeModel(data);output.build_meshes_and_decode_textures_ms=performance.now()-at;view.world.add(model);view.camera.position.set(0,1.25,2.6);view.camera.lookAt(0,1.1,0);at=performance.now();await view.renderer.compileAsync(view.scene,view.camera);output.compile_ms=performance.now()-at;at=performance.now();view.renderer.render(view.scene,view.camera);gl.finish();output.first_frame_ms=performance.now()-at;view.observer.disconnect();view.dispose(view.scene);view.reflections.dispose();view.renderer.dispose();return output;}''');result['mode']=name;report['browser_runs'].append(result);print(json.dumps(result),flush=True);browser.close()
 finally:http.shutdown();http.server_close()
(ART/'loading-payload-research.json').write_text(json.dumps(report,indent=2));print('PAYLOAD BREAKDOWN',json.dumps({k:v for k,v in report.items()if k!='browser_runs'}),flush=True)
