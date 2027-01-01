"""Real native import, bounded library rendering and simplified offline workflow."""
import pathlib,sys,tempfile,threading,json,time,shutil
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets as n
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright

def run():
 with tempfile.TemporaryDirectory() as directory:
  server.DATA=pathlib.Path(directory);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();folder=server.DATA/'import';(folder/'male').mkdir(parents=True)
  model=next((n.DEFAULTS/'male').glob('jbib_000_*.ydd'));shutil.copy2(model,folder/'male'/model.name)
  texture=next((n.DEFAULTS/'male').glob('jbib_diff_000_a_*.ytd'));shutil.copy2(texture,folder/'male'/texture.name)
  (folder/'unassigned.obj').write_text('v 0 0 0\nv 0 1 0\nv 1 0 0\nf 1 2 3\n')
  http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1600,'height':1000});errors=[];page.on('pageerror',lambda e:(errors.append(str(e)),print('JS ERROR',e,flush=True)));page.goto(url);wait(page,'window.clothroom',180);print('READY',flush=True)
    assert page.locator('#show-all').count()==0
    page.locator('#add-button').click()
    with page.expect_file_chooser() as chooser:page.locator('#import-model-folder').click()
    chooser.value.set_files(str(folder));wait(page,"document.getElementById('add-dialog').open===false&&!!document.getElementById('import-progress')",30)
    wait(page,"document.getElementById('import-review').open",180);print('IMPORTED',flush=True);assert page.evaluate('clothroom.project.items.length')==2
    assert '1 male' in page.locator('#import-summary').inner_text() and '1 unassigned'in page.locator('#import-summary').inner_text()
    assert not page.evaluate('clothroom.project.items.some(i=>i.visible)')
    page.locator('#import-review-done').click();native=page.evaluate('clothroom.project.items.find(i=>i.nativeSource).id');page.locator('[data-item="'+native+'"] .card-edit').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
    assert page.locator('#clothing-advanced').get_attribute('open') is None
    assert page.locator('#quick-fit').is_visible();assert page.evaluate('clothroom.room.camera.view.enabled')
    width=page.locator('#viewport').bounding_box()['width'];projected=page.evaluate('()=>{const p=clothroom.room.controls.target.clone().project(clothroom.room.camera);return (p.x+1)/2;}');assert projected<.5,projected
    wait(page,"document.querySelector('#texture-swatches button')",60);page.locator('[data-hide-part=uppr]').check();assert page.evaluate("(()=>{let visible=false;clothroom.room.character.traverse(m=>{if(m.isMesh&&m.userData.component==='uppr'&&m.visible)visible=true;});return !visible;})()")
    page.locator('#editor-close').click();assert not page.evaluate('clothroom.room.camera.view?.enabled||false')
    page.locator('[data-item="'+native+'"] .favourite').click();page.locator('#library-favourites').click();assert page.locator('[data-item]').count()==1;page.locator('#library-favourites').click()
    page.evaluate("()=>{const seed=clothroom.project.items[0];for(let i=0;i<1600;i++)clothroom.project.items.push({...structuredClone(seed),id:'bulk_'+i,name:'Bulk '+i,visible:false,favourite:false});}");page.locator('#search').fill('Bulk');wait(page,"Number(document.getElementById('item-list').dataset.importedMatches)===1600");assert page.locator('[data-item]').count()<50
    page.locator('#item-list').evaluate('(e)=>e.scrollTop=e.scrollHeight');page.wait_for_timeout(150);assert page.locator('[data-item]').count()<50;page.locator('#catalog-grid').click();page.wait_for_timeout(100);assert page.locator('[data-item]').count()<100
    page.locator('#search').fill('');page.evaluate("clothroom.project.items=clothroom.project.items.filter(i=>!i.id.startsWith('bulk_'))");page.locator('#search').fill(' ');page.locator('#search').fill('');print('VIRTUAL LIST PASS',flush=True)
    page.locator('#add-button').click()
    with page.expect_file_chooser() as chooser:page.locator('#import-model-folder').click()
    chooser.value.set_files(str(folder));wait(page,"document.getElementById('import-review').open",180) if False else None
    wait(page,"!document.getElementById('import-progress')",180);assert page.evaluate('clothroom.project.items.length')==2
    if page.locator('#import-review').is_visible():page.locator('#import-review-done').click()
    cancel_folder=server.DATA/'cancel-files';cancel_folder.mkdir()
    for i in range(300):(cancel_folder/(str(i)+'.obj')).write_text('v 0 0 0\nv 0 1 0\nv 1 0 0\nf 1 2 3\n')
    page.locator('#add-button').click()
    with page.expect_file_chooser() as chooser:page.locator('#import-model-folder').click()
    chooser.value.set_files(str(cancel_folder));wait(page,"!!document.getElementById('cancel-import')",30);page.locator('#cancel-import').click();wait(page,"!document.getElementById('import-progress')&&document.getElementById('loading-overlay').hidden",180)
    assert page.evaluate('clothroom.project.items.length')==2;print('CANCEL ROLLBACK PASS',flush=True)
    page.locator('#export-project').click();wait(page,"document.getElementById('export-review-status').textContent.includes('problems')",60);assert page.locator('#download-fivem').is_disabled();assert 'preview-format'in page.locator('#export-review-issues').inner_text()
    page.keyboard.press('Escape');page.locator('#catalog-list').click();page.screenshot(path=str(ART/'workflow-improvements.png'))
    assert not errors,errors;browser.close();print('PASS import review, immediate modal close, no bulk wear, fitting masks, drawer camera, favourites, 1600-item virtualization, deduplication and export guardrails',flush=True)
  finally:http.shutdown();http.server_close()
if __name__=='__main__':run()
