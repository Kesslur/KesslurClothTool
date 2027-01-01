"""Behavioral checks for partial retries, recovery, remembered choices and export handoff."""
from pathlib import Path
import os,sys,tempfile,threading,json,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory(prefix='efficiency-',dir=ROOT/'build') as tmp:
 data=Path(tmp);server.DATA=data;server.ASSETS=data/'assets';server.PROJECTS=data/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  archives=[]
  for index,name in enumerate(['good.zip','retry.zip']):
   archive=data/name
   with zipfile.ZipFile(archive,'w') as z:z.writestr('mp_m_freemode_01^jbib_00'+str(index)+'_u.obj','v 0 1 0\nv '+str(index+1)+' 1 0\nv 0 2 0\nf 1 2 3\n')
   archives.append(str(archive))
  with sync_playwright() as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);context=browser.new_context(viewport={'width':1600,'height':1000},accept_downloads=True);page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept());url='http://127.0.0.1:'+str(http.server_port);page.goto(url);wait(page,'window.clothroom',180)
   def close_review():
    if page.locator('#import-review').is_visible():page.locator('#import-review-done').click()
   def failed_archive(route):
    if route.request.post_data_json.get('name')=='retry.zip':route.fulfill(status=400,json={'error':'Simulated interrupted archive'})
    else:route.continue_()
   page.route('**/api/import-archive',failed_archive)
   with page.expect_file_chooser() as chosen:page.locator('#welcome-import-files').click()
   chosen.value.set_files(archives);wait(page,"clothroom.project.items.length===1&&!document.getElementById('import-progress')",120);close_review()
   page.locator('.library-actions>summary').click();page.locator('#import-report-open').click();assert '1 failed'in page.locator('#import-report-summary').inner_text()
   page.unroute('**/api/import-archive',failed_archive);page.locator('#import-report-retry').click();wait(page,"clothroom.project.items.length===2&&!document.getElementById('import-progress')",120);close_review();assert len(set(page.evaluate('clothroom.project.items.map(i=>i.model)')))==2
   page.locator('#save-project').click();wait(page,"document.getElementById('save-state').textContent==='Saved'");identity=page.evaluate('clothroom.project.id');page.locator('[data-item]').first.locator('[data-edit]').click();page.locator('#item-name').fill('Recovered after interruption')
   wait(page,"document.getElementById('save-state').textContent==='Unsaved changes'");page.wait_for_timeout(15500);assert (data/'recovery'/(identity+'.json')).is_file();assert json.loads((server.PROJECTS/(identity+'.json')).read_text())['items'][0]['name']!='Recovered after interruption'
   page.reload();wait(page,'window.clothroom',180);page.locator('#recover-work').wait_for(state='visible');page.locator('#recovery-restore').click();wait(page,"document.getElementById('loading-overlay').hidden",120);assert page.evaluate('clothroom.project.items.some(i=>i.name===\"Recovered after interruption\")')
   page.locator('#save-project').click();wait(page,"document.getElementById('save-state').textContent==='Saved'");assert not(data/'recovery'/(identity+'.json')).exists()
   # Keep the equipped model visible and interactive while preparing a replacement.
   ids=page.evaluate('clothroom.project.items.map(i=>i.id)');page.locator('[data-item=\"'+ids[0]+'\"] [data-visibility]').click();wait(page,'clothroom.project.items[0].visible',60)
   page.evaluate("()=>{const r=clothroom.room;window.originalModelLoader=r.loadModel.bind(r);r.loadModel=async function(asset,assets,item,signal){if(item?.id===clothroom.project.items[1].id)await new Promise((resolve,reject)=>{window.releaseSlow=resolve;signal?.addEventListener('abort',()=>reject(new DOMException('Superseded','AbortError')),{once:true});});return originalModelLoader(asset,assets,item,signal);};}")
   page.locator('[data-item=\"'+ids[1]+'\"] [data-visibility]').click();wait(page,'!!window.releaseSlow');assert page.evaluate('!clothroom.room.loading&&getComputedStyle(clothroom.room.renderer.domElement).pointerEvents==="auto"&&clothroom.room.items.get(clothroom.project.items[0].id).visible')
   page.locator('[data-item=\"'+ids[0]+'\"] [data-edit]').click();wait(page,"document.getElementById('loading-overlay').hidden");assert page.evaluate('!clothroom.project.items[1].visible');page.evaluate('()=>{clothroom.room.loadModel=originalModelLoader;}')
   # Export remembers the selected target and provides a real ZIP handoff.
   page.locator('#export-project').click();wait(page,"document.getElementById('loading-overlay').hidden",60)
   page.locator('#export-skip' if page.locator('#export-skip').is_visible() else '#export-next').click();page.locator('[data-export-format=fivem]').click();page.locator('#export-game-version').select_option('legacy-3889');page.locator('[data-export-format=zip]').click()
   with page.expect_download() as download:page.locator('#download-project').click()
   page.locator('#export-finished').wait_for(state='visible');assert 'Open KesslurClothTool'in page.locator('#finished-instructions').inner_text();assert download.value.suggested_filename.endswith('.clothroom.zip');page.screenshot(path=str(ART/'efficiency-export-ready.png'));page.locator('#finished-done').click()
   page.evaluate('delete clothroom.project.buildSettings');page.locator('#export-project').click();wait(page,"document.getElementById('loading-overlay').hidden",60);page.locator('#export-skip' if page.locator('#export-skip').is_visible() else '#export-next').click();page.locator('[data-export-format=fivem]').click();assert page.locator('#export-game-version').input_value()=='legacy-3889';page.locator('#export-dialog>.dialog-close').click()
   # Reuse a confirmed choice for the identical model under an ambiguous name.
   page.evaluate("async()=>{const token=(await(await fetch('/api/session')).json()).token;await fetch('/api/import-decisions',{method:'POST',headers:{'Content-Type':'application/json','X-Clothroom-Token':token},body:JSON.stringify({id:clothroom.project.items[0].model,gender:'female',component:'p_head'})});}")
   remembered=data/'remembered.zip'
   with zipfile.ZipFile(remembered,'w') as z:z.writestr('mystery.obj',zipfile.ZipFile(archives[0]).read('mp_m_freemode_01^jbib_000_u.obj'))
   page.locator('#add-button').click()
   with page.expect_file_chooser() as chosen:page.locator('#import-model').click()
   chosen.value.set_files(str(remembered));wait(page,"clothroom.project.items.length===3&&!document.getElementById('import-progress')",120)
   recalled=page.evaluate("clothroom.project.items.find(i=>i.sourceName==='mystery.obj')");assert recalled['gender']=='female' and recalled['component']=='p_head',recalled
   assert page.locator('#import-attention').is_hidden();close_review()
   page.locator('#help-nav').click();page.locator('#app-status').click();wait(page,"document.getElementById('health-cache').textContent.includes('free')");page.locator('#health-cache-budget').select_option('1024');wait(page,"document.getElementById('health-cache-budget').value==='1024'");page.screenshot(path=str(ART/'efficiency-health.png'));page.locator('#app-health>.dialog-close').click();page.locator('#help-dialog>.dialog-close').click()
   assert not errors,errors
   print('PASS partial archive retry without duplicate items, opt-in recovery and restore, responsive model cancellation, remembered FiveM target, export completion and app health',flush=True);browser.close()
 finally:http.shutdown();http.server_close()
