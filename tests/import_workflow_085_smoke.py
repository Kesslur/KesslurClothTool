import pathlib,tempfile,sys,threading,json,time,shutil
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets as n
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright

def run():
 with tempfile.TemporaryDirectory()as d:
  server.DATA=pathlib.Path(d);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();folder=server.DATA/'import';folder.mkdir()
  for name in ['jbib_000_u.ydd','lowr_000_r.ydd']:
   file=n.DEFAULTS/'male'/name
   if not file.is_file():file=next((n.DEFAULTS/'male').glob(name.split('_')[0]+'_000_*.ydd'))
   shutil.copy2(file,folder/file.name)
  for file in list((n.DEFAULTS/'male').glob('jbib_diff_000_a_*.ytd'))[:1]+list((n.DEFAULTS/'male').glob('jbib_diff_000_b_*.ytd'))[:1]+list((n.DEFAULTS/'male').glob('lowr_diff_000_a_*.ytd'))[:1]:shutil.copy2(file,folder/file.name)
  (folder/'sample.obj').write_text('v 0 0 0\nv 0 1 0\nv 1 0 0\nf 1 2 3\n')
  http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright()as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1080});errors=[];progress=[];page.on('pageerror',lambda e:(errors.append(str(e)),print('JS',e,flush=True)));page.goto(url);wait(page,'window.clothroom',180)
    assert page.locator('.inspector').is_visible() and page.locator('#editor-close').count()==0
    assert page.locator('.inspector .inspector-tabs').count()==1 and page.locator('.studio-bar .inspector-tabs').count()==0
    page.keyboard.press('Escape');assert page.locator('.inspector').is_visible()
    for tab in ['item','tattoos','character']:page.locator('[data-tab='+tab+']').click();assert page.locator('.inspector').is_visible()
    page.evaluate("""()=>{window.importProgressSamples=[];new MutationObserver(()=>{const bar=document.getElementById('import-progress-bar');if(bar)importProgressSamples.push(parseFloat(bar.style.width)||0);}).observe(document.body,{subtree:true,attributes:true,childList:true});}""")
    page.locator('#add-button').click()
    with page.expect_file_chooser()as chooser:page.locator('#import-model-folder').click()
    chooser.value.set_files(str(folder));wait(page,"document.getElementById('import-review').open&&document.getElementById('loading-overlay').hidden",180)
    values=page.evaluate('importProgressSamples');assert len(set(values))>2 and max(values)==100 and all(a<=b for a,b in zip(values,values[1:])),values
    assert page.locator('#import-add-all').is_visible();assert page.locator('#review-male').is_visible() and page.locator('#review-female').is_visible()
    wait(page,"document.getElementById('review-preview-status').textContent.includes('same piece')",180)
    assert page.locator('#review-male canvas').count()==1 and page.locator('#review-female canvas').count()==1
    page.locator('#review-next').click();wait(page,"document.getElementById('review-preview-status').textContent.includes('same piece')",180);page.screenshot(path=str(ART/'import-review-085.png'))
    page.locator('#import-add-all').click();wait(page,"!document.getElementById('import-review').open",180);assert page.evaluate("clothroom.project.items.every(i=>i.gender==='male'||i.gender==='female')")
    print('PASS monotonic whole-job progress to 100%, actual dual-ped previews and Just Add All assignment',flush=True)
    page.locator('[data-category=all]').click();page.locator('#item-list [data-item]').first.click();wait(page,"document.getElementById('loading-overlay').hidden",180)
    first=page.evaluate('clothroom.project.items.find(i=>i.visible).id');page.locator('[data-item="'+first+'"] .wear-pin').check();wait(page,"document.getElementById('loading-overlay').hidden",180)
    other=page.evaluate('clothroom.project.items.find(i=>i.id!=="'+first+'").id');page.locator('[data-item="'+other+'"]').click();wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.evaluate('clothroom.project.items.filter(i=>i.visible).length')==2
    third=page.evaluate('clothroom.project.items.find(i=>i.id!=="'+first+'"&&i.id!=="'+other+'").id');page.locator('[data-item="'+third+'"]').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
    assert page.evaluate('clothroom.project.items.find(i=>i.id==="'+first+'").visible') and not page.evaluate('clothroom.project.items.find(i=>i.id==="'+other+'").visible')
    top=page.evaluate("clothroom.project.items.find(i=>i.component==='jbib'&&i.nativeSource).id");page.locator('[data-item="'+top+'"]').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
    assert page.locator('#texture-variation option').count()>=2;choice=page.locator('#texture-variation option').nth(1).get_attribute('value');page.locator('.texture-variation-row').nth(1).click();wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.locator('#texture-variation').input_value()==choice and page.locator('#item-panel').is_visible()
    assert page.locator('.inspector').is_visible();assert not errors,errors;page.screenshot(path=str(ART/'static-panel-085.png'));browser.close();print('PASS pinned pieces persist, unpinned pieces replace one another and settings remain open',flush=True)
  finally:http.shutdown();http.server_close()
if __name__=='__main__':run()
