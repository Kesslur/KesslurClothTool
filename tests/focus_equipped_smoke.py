"""Auto-focus must never follow an unequipped or invisible item."""
from pathlib import Path
import os,sys,tempfile,threading,json
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server
from native_smoke import wait
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory(prefix='focus-equipped-',dir=ROOT/'build') as tmp:
 server.DATA=Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
 asset=server.store_asset('example.obj',b'v 0 1 0\nv .2 1 0\nv 0 1.2 0\nf 1 2 3\n')
 def item(identity,visible):return {'id':identity,'name':identity,'model':asset['id'],'sourceName':asset['name'],'sourceResource':None,'component':'jbib','slot':'tops','gender':'male','visible':visible,'colour':'#ffffff','bound':False,'fit':{'position':[0,0,0],'rotation':[0,0,0],'scale':[1,1,1]}}
 project={'id':'focus-test','format':'clothroom/1','name':'Focus test','gender':'male','assets':[asset],'items':[item('equipped',True),item('unequipped',False)]};(server.PROJECTS/'focus-test.json').write_text(json.dumps(project));http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright() as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1600,'height':1000});errors=[];page.on('pageerror',lambda error:errors.append(str(error)));page.goto('http://127.0.0.1:'+str(http.server_port)+'/?project=focus-test');wait(page,'window.clothroom',180);wait(page,"document.documentElement.dataset.workspaceRestored==='true'")
   page.locator('#camera-auto-focus').check()
   def camera():return page.evaluate('()=>({p:clothroom.room.camera.position.toArray(),t:clothroom.room.controls.target.toArray(),yaw:clothroom.room.world.rotation.y})')
   baseline=camera();page.locator('[data-item=unequipped] .item-copy').click();assert camera()==baseline;assert not page.evaluate("clothroom.project.items.find(i=>i.id==='unequipped').visible")
   page.locator('[data-item=equipped] .item-copy').click();assert camera()!=baseline
   # A previously loaded but unequipped model must also leave the camera alone.
   page.locator('[data-item=unequipped] [data-visibility]').click();wait(page,"document.getElementById('loading-overlay').hidden");assert page.evaluate("clothroom.project.items.find(i=>i.id==='unequipped').visible")
   page.locator('[data-item=unequipped] [data-visibility]').click();baseline=camera();page.locator('[data-item=unequipped] [data-edit]').click();assert camera()==baseline
   # Re-equipping the same item must not be suppressed by the previous focus key.
   page.evaluate('()=>{const r=clothroom.room;r.camera.position.set(0,1,-3);r.controls.target.set(0,1,0);r.controls.update();r.frameDirty=true;}');baseline=camera();page.locator('[data-item=unequipped] [data-visibility]').click();wait(page,"document.getElementById('loading-overlay').hidden");assert camera()!=baseline
   page.locator('#camera-auto-focus').uncheck();baseline=camera();page.locator('[data-item=equipped] [data-edit]').click();assert camera()==baseline
   assert not errors,errors;print('PASS selecting unloaded or retained hidden clothing does not focus; equipped selection and re-equip focus; Focus off leaves camera unchanged',flush=True);browser.close()
 finally:http.shutdown();http.server_close()
