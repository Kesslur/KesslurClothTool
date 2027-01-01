"""User-reported persistence, controls, and orbit regressions in an isolated project."""
from pathlib import Path
import copy,json,os,sys,tempfile,threading,hashlib,subprocess,time,urllib.request
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server,native_assets as n
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory(prefix='requested-update-',dir=ROOT/'build')as tmp:
 server.DATA=Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
 process=None
 if os.environ.get('KCT_TEST_PACKAGED'):
  http.shutdown();http.server_close();http=None
  process=subprocess.Popen([str(ROOT/'dist/Clothroom-v0.7/KesslurClothTool.exe'),'--no-browser','--workspace',str(server.DATA),'--port','0'],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  for attempt in range(300):
   if(server.DATA/'runtime.json').is_file():break
   if process.poll()is not None:raise RuntimeError('Packaged app exited')
   time.sleep(.1)
  url=json.loads((server.DATA/'runtime.json').read_text())['url'].split('/?')[0].rstrip('/')
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-gpu','--use-angle=d3d11','--disable-software-rasterizer']);page=browser.new_page(viewport={'width':1800,'height':1100});errors=[];saves=[];page.on('pageerror',lambda e:errors.append(e.stack));page.on('request',lambda r:saves.append(r.post_data)if r.url.endswith('/api/save')else None)
   page.add_init_script("const original=setTimeout;window.setTimeout=(fn,delay,...args)=>{if(delay===300000)window.autosaveDelay=delay;return original(fn,delay,...args);}")
   page.goto(url);wait(page,'window.clothroom',180);
   if os.environ.get('KCT_LIGHTING_REFERENCE'):
    profile=page.evaluate("()=>fetch('/api/game-lighting-reference').then(r=>r.json())");assert profile['edition']=='Legacy'and profile['weather']=='CLEAR'and profile['hour']==12 and not profile['verifiedInGame'],profile
   assert not errors,errors;assert not saves,'Startup saved a new project';assert not list(server.PROJECTS.glob('*.json'));assert page.locator('#save-state').inner_text()=='Unsaved'
   page.locator('#export-project').click();wait(page,"document.getElementById('loading-overlay').hidden",60);assert page.locator('.checks-complete-gif').is_visible();assert page.locator('#export-next').inner_text()=='Next →';assert page.locator('#export-skip').is_hidden()
   dock=page.evaluate("()=>{const dialog=document.getElementById('export-dialog').getBoundingClientRect(),dock=document.querySelector('.export-dock').getBoundingClientRect();return Math.abs(dialog.bottom-dock.bottom)}");assert dock<=2,dock
   page.locator('#export-next').click();page.locator('[data-export-format=fivem]').click();assert page.locator('#export-game-version option').count()>10;page.locator('#export-game-version').select_option('legacy-1604');assert page.locator('#build-size').input_value()=='256';page.locator('#export-dialog>.dialog-close').click();assert not saves,'Export review saved a new project'
   page.locator('#open-project').click();page.locator('#project-name').fill('Unsaved clothing');page.locator('#open-dialog [data-close]').click();page.wait_for_timeout(1000);assert not saves,'Editing auto-saved before first Save';page.locator('#save-project').click();wait(page,"document.getElementById('save-state').textContent==='Saved'",15);assert len(saves)==1
   page.locator('#open-project').click();page.locator('#project-name').fill('Changed after saving');page.locator('#open-dialog [data-close]').click();page.wait_for_timeout(1000);assert len(saves)==1,'Autosave ran before five minutes';assert page.evaluate('autosaveDelay')==300000
   page.locator('#global-undo').click();wait(page,"document.getElementById('loading-overlay').hidden",120);assert page.locator('#project-name').input_value()=='Unsaved clothing';page.locator('#global-redo').click();wait(page,"document.getElementById('loading-overlay').hidden",120);assert page.locator('#project-name').input_value()=='Changed after saving'
   assert page.locator('#camera-tools #reset-camera').count()==1;assert page.locator('.view-actions>.focus-toggle').count()==1
   assert page.locator('#library-favourites').inner_text()=='☆ Favorites',page.locator('#library-favourites').inner_text()
   assert page.locator('#texture-budget').input_value()=='2048';assert not page.locator('#settings-wardrobe').evaluate('(e)=>e.open');assert page.locator('#settings-animations summary').inner_text()=='Other Animations'
   assert page.evaluate("()=>!!(document.getElementById('settings-wardrobe').compareDocumentPosition(document.getElementById('ped-project-settings'))&Node.DOCUMENT_POSITION_FOLLOWING)")
   defaults=page.evaluate("()=>fetch('/api/appearance-defaults').then(r=>r.json())");assert defaults['female']['head']==45
   page.locator('[data-tab=character]').click();page.locator('#settings-display summary').click();page.evaluate("()=>{const r=clothroom.room;r.playing=false;r.frameDirty=false;window.renderCount=0;const original=r.renderer.render.bind(r.renderer);r.renderer.render=(...args)=>{renderCount++;return original(...args);};}");page.locator('#skeleton-visible').check();page.wait_for_timeout(120);assert page.evaluate('renderCount')>0
   page.evaluate("()=>{const overlay=document.getElementById('drop-overlay');overlay.classList.add('visible');const target=document.getElementById('texture-preview');target.addEventListener('drop',e=>e.stopPropagation(),{once:true});target.dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:new DataTransfer()}));}");assert not page.locator('#drop-overlay').evaluate("e=>e.classList.contains('visible')")
   # Isolated copies of actual small accessories; verify skinning stays invariant while orbiting.
   info=json.loads((ROOT/'build/hat-0134/project-source.json').read_text());workspace=Path(info['workspace']);project=json.loads((workspace/'projects'/(info['project']+'.json')).read_text());fixtures=[i for i in project['items']if i.get('component')in ('hand','teef','decl')and i.get('gender')=='male'and(not os.environ.get('KCT_BADGE_VIEWS')or '70ssheriff'in i.get('sourceName','').lower())][:4];assert fixtures
   records={};checks=[]
   for item in fixtures:
    source=next(a for a in project['assets']if a['id']==item['nativeSource']);textures=n.companion_textures(source['name'],[a for a in project['assets']if a.get('resourceName')==source.get('resourceName')]);chosen=next((a for a in textures if a['id']==item.get('nativeTextureSource')),textures[0]if textures else None)
    for asset in [source]+([chosen]if chosen else[]):
     record=server.store_asset_file(asset['name'],workspace/'assets'/asset['id']);records[(asset['id'],asset['name'],asset.get('resourceName'))]={**asset,**record}
    candidate=copy.deepcopy(item);candidate.update(visible=True,texture=None);candidate['nativeTextureSource']=chosen['id']if chosen else None
    page.evaluate('assets=>{clothroom.project.assets=assets;}',list(records.values()))
    result=page.evaluate("""async item=>{const r=clothroom.room,T=await import('three');for(const id of [...r.items.keys()])r.removeItem(id);r.setBodyPose({});r.playing=false;const g=await r.addItem(item,clothroom.project.assets);g.visible=true;r.world.rotation.y=0;r.world.updateMatrixWorld(true);r.renderer.render(r.scene,r.camera);const meshes=[];g.traverse(m=>{if(m.isSkinnedMesh)meshes.push(m);});const sample=()=>meshes.map(m=>{m.skeleton.update();m.onBeforeRender?.();const p=m.getVertexPosition(0,new T.Vector3());m.localToWorld(p);return p.applyMatrix4(r.world.matrixWorld.clone().invert()).toArray();});const baseline=sample();let maxError=0;for(const yaw of [.5,-1.2,2.4]){r.world.rotation.y=yaw;r.world.updateMatrixWorld(true);r.renderer.render(r.scene,r.camera);const values=sample();for(let i=0;i<values.length;i++)maxError=Math.max(maxError,new T.Vector3().fromArray(values[i]).distanceTo(new T.Vector3().fromArray(baseline[i])));}const center=r.itemBounds(item.id).getCenter(new T.Vector3());r.controls.target.copy(center);r.camera.position.copy(center).add(new T.Vector3(0,0,-.08));r.controls.update();r.renderer.render(r.scene,r.camera);return {name:item.name,meshes:meshes.length,maxError,minDistance:r.controls.minDistance,closeDistance:r.camera.position.distanceTo(r.controls.target),notCulled:meshes.every(m=>!m.frustumCulled)};}""",candidate)
    assert result['maxError']<1e-4,result;assert result['notCulled'],result;assert result['minDistance']<.05,result;checks.append(result)
    if os.environ.get('KCT_BADGE_VIEWS'):
     for yaw in [-.2,0,.2]:
      for distance in [.25,.45]:
       page.evaluate("""async state=>{const r=clothroom.room,T=await import('three'),g=r.items.get(state.id);r.world.rotation.y=state.yaw;r.world.updateMatrixWorld(true);const center=r.itemBounds(state.id).getCenter(new T.Vector3());r.controls.target.copy(center);r.camera.position.copy(center).add(new T.Vector3(0,.02,-state.distance));r.controls.update();r.renderer.render(r.scene,r.camera);}""",{'id':item['id'],'yaw':yaw,'distance':distance})
       page.locator('#viewport').screenshot(path=str(ART/('badge-'+item['id']+'-'+str(yaw)+'-'+str(distance)+'.png')))

   
   if os.environ.get('KCT_LIGHTING_VIEWS'):
    page.locator('#skeleton-visible').uncheck()
    reference=copy.deepcopy(fixtures[0]);reference.update(visible=True,texture=None)
    page.evaluate("""async item=>{const r=clothroom.room,T=await import('three');for(const id of [...r.items.keys()])r.removeItem(id);await r.addItem(item,clothroom.project.assets);r.setBodyPose({leftArm:45,rightArm:45,elbows:0});r.world.rotation.y=0;const center=r.itemBounds(item.id).getCenter(new T.Vector3());r.controls.target.copy(center);r.camera.position.copy(center).add(new T.Vector3(0,.12,-.9));r.controls.update();}""",reference)
    for mode in ['warm','neutral','daylight']:
     state=page.evaluate("""mode=>{const r=clothroom.room;r.setLighting(mode);r.renderer.render(r.scene,r.camera);return {mode:r.lightingMode,artificial:r.scene.userData.gtaArtificialAmbient,key:r.key.intensity,environment:r.scene.environmentIntensity,exposure:r.renderer.toneMappingExposure};}""",mode)
     assert state['mode']==mode and state['exposure']==(1.02 if mode=='warm'else 1),state
     assert state['artificial']==(.8 if mode=='warm'else 0),state
     page.locator('#viewport').screenshot(path=str(ART/('lighting-'+mode+'.png')))
    page.evaluate("clothroom.room.setLighting('warm')")

   camera=page.evaluate("""async()=>{const {linkComparisonCameras}=await import('/app/comparison_camera.js'),T=await import('three'),r=clothroom.room;const controls=new T.EventDispatcher();controls.target=new T.Vector3();controls.update=()=>controls.dispatchEvent({type:'change'});const peer={camera:r.camera.clone(),controls,world:new T.Group()};const unlink=linkComparisonCameras([r,peer]);let max=0;for(let i=0;i<120;i++){const from=i%2?r:peer,to=i%2?peer:r;from.camera.position.set(Math.sin(i)*.2,1+i/300,-.2-i/100);from.controls.target.set(.1,1,0);from.world.rotation.y=i*.037;from.camera.zoom=1+i/500;from.controls.dispatchEvent({type:'change'});max=Math.max(max,from.camera.position.distanceTo(to.camera.position),from.controls.target.distanceTo(to.controls.target),Math.abs(from.world.rotation.y-to.world.rotation.y),Math.abs(from.camera.zoom-to.camera.zoom));}unlink();return {gestures:120,maxError:max};}""");assert camera['maxError']<1e-10,camera
   
   loops=page.evaluate("""async()=>{const r=clothroom.room,session=await fetch('/api/session').then(v=>v.json()),defaults=await fetch('/api/appearance-defaults').then(v=>v.json()),results=[];for(const gender of ['male','female']){const body=await fetch('/api/body-character',{method:'POST',headers:{'Content-Type':'application/json','X-Clothroom-Token':session.token},body:JSON.stringify({gender,parts:defaults[gender]})}).then(v=>v.json());await r.loadCharacter(body,[body]);r.clips=r.nativeClips(await fetch('/api/character-animations/'+gender).then(v=>v.json()));r.playing=false;for(const motion of ['idle','walk','run']){const index=r.setMotion(motion),clip=r.clips[index];if(!clip)throw Error('Missing '+gender+' '+motion);r.mixer.setTime(clip.duration-1/600);const before=r.bones.map(b=>b.quaternion.clone());r.mixer.setTime(clip.duration+1/600);let jump=0;for(let i=0;i<r.bones.length;i++)jump=Math.max(jump,before[i].angleTo(r.bones[i].quaternion)*180/Math.PI);if(jump>15)throw Error(gender+' '+motion+' jumps '+jump+' degrees at loop');for(let cycle=0;cycle<3;cycle++)for(let frame=0;frame<120;frame++)r.mixer.setTime(cycle*clip.duration+frame/120*clip.duration);results.push({gender,motion,dictionary:clip.userData.dictionary,duration:clip.duration,loopJumpDegrees:jump,cycles:3});}}return results;}""")
   page.screenshot(path=str(ART/'requested-update-0135.png'));assert not errors,errors;(ART/'requested-update-0135.json').write_text(json.dumps({'firstSaveOnly':True,'autosaveDelay':300000,'redo':True,'controls':True,'orbit':checks,'animations':loops},indent=2));browser.close();print('PASS first Save, five-minute autosave scheduling, Undo/Redo, controls and real accessory orbit invariance')
 finally:
  if http:http.shutdown();http.server_close()
  if process:
   try:
    with urllib.request.urlopen(url+'/api/session')as response:session=json.load(response)
    request=urllib.request.Request(url+'/api/shutdown',data=b'{}',headers={'Content-Type':'application/json','X-Clothroom-Token':session['token']},method='POST');urllib.request.urlopen(request,timeout=5).close();process.wait(timeout=30)
   except Exception:process.terminate()
