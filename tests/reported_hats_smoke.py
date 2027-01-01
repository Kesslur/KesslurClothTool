"""Reproduce the user's prop pack in an isolated project; never edit live assets."""
from pathlib import Path
import copy,hashlib,json,os,subprocess,sys,tempfile,threading,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server,native_assets as n
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
info=json.loads((ROOT/'build/hat-0134/project-source.json').read_text('utf-8'));workspace=Path(info['workspace']);live=workspace/'projects'/(info['project']+'.json');project=json.loads(live.read_text('utf-8'));original_hashes={}
with tempfile.TemporaryDirectory(prefix='hat-regression-',dir=ROOT/'build')as tmp:
 data=Path(tmp);server.DATA=data;server.ASSETS=data/'assets';server.PROJECTS=data/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();fixtures=[];records={}
 for item in project['items']:
  if item.get('component')!='p_head'or item.get('gender')not in ('male','female'):continue
  source=next(a for a in project['assets']if a['id']==item['nativeSource']);companions=n.companion_textures(source['name'],[a for a in project['assets']if a.get('resourceName')==source.get('resourceName')]);chosen=next((a for a in companions if a['id']==item.get('nativeTextureSource')),companions[0]if companions else None)
  for asset in [source]+([chosen]if chosen else[]):
   path=workspace/'assets'/asset['id'];original_hashes[path]=hashlib.sha256(path.read_bytes()).hexdigest();stored=server.store_asset_file(asset['name'],path);records[(asset['id'],asset['name'],asset.get('resourceName'))]={**asset,**stored}
  candidate=copy.deepcopy(item);candidate.update(visible=True,texture=None,thumbnail=None,thumbnailKey=None);candidate['nativeTextureSource']=chosen['id']if chosen else None;fixtures.append(candidate)
 assert fixtures
 packaged=bool(os.environ.get('KCT_TEST_PACKAGED'));process=None;http=None
 if packaged:
  process=subprocess.Popen([str(ROOT/'dist/Clothroom-v0.7/KesslurClothTool.exe'),'--no-browser','--workspace',str(data),'--port','0'],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  for _ in range(300):
   if(data/'runtime.json').is_file():break
   if process.poll()is not None:raise RuntimeError('Packaged server exited')
   time.sleep(.1)
  url=json.loads((data/'runtime.json').read_text('utf-8'))['url'].split('/?')[0].rstrip('/')
 else:
  http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-gpu','--use-angle=d3d11','--disable-software-rasterizer']);page=browser.new_page(viewport={'width':1600,'height':1100});errors=[];page.on('pageerror',lambda error:errors.append(str(error)));page.goto(url);wait(page,'window.clothroom',180)
   page.evaluate('assets=>clothroom.project.assets.push(...assets)',list(records.values()));results=[]
   for gender in ['male','female']:
    if gender=='female':
     page.locator('[data-tab=character]').click();page.locator('[data-gender=female]').click();wait(page,"clothroom.project.gender==='female'&&document.getElementById('loading-overlay').hidden",180)
    for item in [i for i in fixtures if i['gender']==gender]:
     result=page.evaluate("""async item=>{const r=clothroom.room;for(const id of [...r.items.keys()])r.removeItem(id);r.playing=false;r.setBodyPose({leftArm:45,rightArm:45,elbows:0});const group=await r.addItem(item,clothroom.project.assets);r.world.updateMatrixWorld(true);const head=r.bones.find(b=>b.name==='SKEL_Head'),pos=head.getWorldPosition(head.position.clone()),meshes=[];group.traverse(m=>{if(m.isMesh)meshes.push(m);});const {Box3,Vector3}=await import('three'),box=new Box3().setFromObject(group),center=box.getCenter(new Vector3()),size=box.getSize(new Vector3());if(group.parent!==head)throw Error(item.name+' was not attached to the head');if(meshes.some(m=>m.isSkinnedMesh))throw Error(item.name+' still has stray body skinning');if(center.distanceTo(pos)>.4||size.y>.65||center.y<pos.y-.3)throw Error(item.name+' is outside the head region: '+center.toArray());r.frame();r.renderer.render(r.scene,r.camera);return {id:item.id,name:item.name,gender:item.gender,parent:group.parent.name,center:center.toArray(),head:pos.toArray(),distance:center.distanceTo(pos),size:size.toArray()};}""",item)
     results.append(result)
     if 'sasp'in item['sourceName']and item['sourceName'].endswith('p_head_001.ydd'):
      page.screenshot(path=str(ART/('hat-fixed-'+gender+'-0134.png')))
      page.evaluate("""()=>{const r=clothroom.room,head=r.bones.find(b=>b.name==='SKEL_Head'),target=head.getWorldPosition(head.position.clone());r.controls.target.copy(target);r.camera.position.copy(target).add({x:0,y:.045,z:-.8});r.controls.update();r.renderer.render(r.scene,r.camera);}""")
      page.locator('#viewport').screenshot(path=str(ART/('hat-fixed-'+gender+'-detail-0134.png')))
   assert not errors,errors
   (ART/('reported-hats-'+('packaged-'if packaged else'')+'0134.json')).write_text(json.dumps({'tested':len(results),'results':results,'sourceAssetsUnchanged':True},indent=2),encoding='utf-8');browser.close()
  for path,digest in original_hashes.items():assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
  print('PASS',len(results),'real male/female hats attached upright at the head; original assets unchanged',flush=True)
 finally:
  if http:http.shutdown();http.server_close()
  if process:
   try:
    import urllib.request
    with urllib.request.urlopen(url+'/api/session')as response:session=json.load(response)
    request=urllib.request.Request(url+'/api/shutdown',data=b'{}',headers={'Content-Type':'application/json','X-Clothroom-Token':session['token']},method='POST');urllib.request.urlopen(request,timeout=5).close();process.wait(timeout=30)
   except Exception:process.terminate()
