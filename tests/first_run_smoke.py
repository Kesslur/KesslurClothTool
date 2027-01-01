"""First-time guidance, explicit equip and unsaved project safeguards."""
from pathlib import Path
import os,sys,tempfile,threading,json
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory(prefix='first-run-',dir=ROOT/'build') as tmp:
 server.DATA=Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright() as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1600,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180)
   assert page.locator('#welcome-import').is_visible(),errors
   assert page.locator('#save-state').inner_text()=='Unsaved'
   assert not list(server.PROJECTS.glob('*.json'))
   for width,height in [(1920,1080),(1600,1000),(1280,900),(1260,800),(1152,800),(1024,768),(960,768),(900,768),(800,700)]:
    page.set_viewport_size({'width':width,'height':height});page.screenshot(path=str(ART/f'first-run-empty-{width}.png'));assert page.locator('#welcome-import-files').is_visible()
    if width>=1024:assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
    assert page.locator('.project-name #workflow-guide').count()==1
    assert page.locator('.app-header').bounding_box()['height']<=92,width
    assert page.evaluate("(()=>{const a=document.querySelector('.header-start').getBoundingClientRect(),b=document.querySelector('.project-name').getBoundingClientRect(),c=document.querySelector('.header-actions').getBoundingClientRect();return b.top>=Math.max(a.bottom,c.bottom)||a.right<=b.left&&b.right<=c.left})()"),width
    assert page.evaluate("document.querySelector('#workflow-guide').getBoundingClientRect().bottom<=document.querySelector('.app-header').getBoundingClientRect().bottom")
    assert page.evaluate("document.querySelector('.library-heading + #save-state')&&document.querySelector('#open-dialog #project-name')&&!document.querySelector('header #project-name')")
   if os.environ.get('KCT_LAYOUT_ONLY'):
    page.set_viewport_size({'width':1600,'height':1000})
    for pane_width in [900,700,560,480,400,350]:
     page.locator('.studio').evaluate('(e,w)=>{e.style.width=w+"px";e.style.minWidth="0";e.style.maxWidth=w+"px";}',pane_width)
     boxes=page.evaluate('''()=>{const bar=document.querySelector('.studio-bar'),rect=e=>{const r=e.getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,centerY:(r.top+r.bottom)/2,centerX:(r.left+r.right)/2};};return {bar:rect(bar),groups:[...bar.children].filter(e=>e.matches('.playback-controls,.motion-tabs,.view-actions')).map(rect),motion:rect(bar.querySelector('.motion-tabs'))};}''')
     assert max(g['centerY'] for g in boxes['groups'])-min(g['centerY'] for g in boxes['groups'])<2,(pane_width,boxes)
     assert abs(boxes['motion']['centerX']-boxes['bar']['centerX'])<2,(pane_width,boxes)
     ordered=sorted(boxes['groups'],key=lambda g:g['left']);assert all(a['right']<=b['left']+1 for a,b in zip(ordered,ordered[1:])),(pane_width,boxes)
     assert ordered[0]['left']>=boxes['bar']['left'] and ordered[-1]['right']<=boxes['bar']['right'],(pane_width,boxes)
     page.screenshot(path=str(ART/f'toolbar-pane-{pane_width}.png'))
    browser.close();print('PASS compact header height, workflow containment, save-status placement and no overlap at six viewport widths');sys.exit(0)
   page.set_viewport_size({'width':1600,'height':1000})
   assert page.locator('#add-button').is_hidden()
   page.locator('#welcome-import-files').click()
   page.locator('#add-dialog').wait_for()
   page.locator('#add-dialog .dialog-close').click()
   fixture=Path(tmp)/'test-top.obj';fixture.write_text('v 0 1 0\nv 1 1 0\nv 0 2 0\nf 1 2 3\n')
   def import_model():
    page.locator('#welcome-import-files:visible, #add-button:visible').click()
    with page.expect_file_chooser() as files:page.locator('#import-model').click()
    files.value.set_files(str(fixture));wait(page,'clothroom.project.items.length===1',120);wait(page,"document.getElementById('loading-overlay').hidden",120)
    for dialog in ['import-review-dialog','import-review']:
     if page.locator('#'+dialog).count() and page.locator('#'+dialog).is_visible():page.locator('#'+dialog).evaluate('(d)=>d.close()')
   import_model()
   page.locator('#welcome-import').wait_for(state='hidden')
   assert not page.locator('#item-advanced-tools').get_attribute('open')
   page.screenshot(path=str(ART/'first-run-imported.png'))
   item=page.evaluate('clothroom.project.items[0].id');row=page.locator('[data-item="'+item+'"]')
   row.locator('.item-copy').click();assert not page.evaluate('clothroom.project.items[0].visible')
   assert page.locator('#item-name').is_visible() and page.locator('#item-gender').is_visible() and page.locator('#item-component').is_visible()
   page.locator('#selected-equip').click();wait(page,'clothroom.project.items[0].visible');row.locator('.item-copy').click();assert page.evaluate('clothroom.project.items[0].visible')
   assert page.locator('#slot-filter').is_visible() and page.locator('#slot-filter option').count()>=21 and page.locator('#tag-filter').count()==0
   page.locator('#save-project').click();wait(page,"document.getElementById('save-state').textContent==='Saved'")
   assert row.evaluate("r=>getComputedStyle(r).opacity==='1'&&r.querySelector('.equipped-indicator').getBoundingClientRect().height<25")
   page.locator('#catalog-list').click();assert row.locator('[data-edit]').count()==0 and row.locator('[data-visibility]').is_visible();page.screenshot(path=str(ART/'first-run-list.png'));page.locator('#catalog-grid').click()
   page.screenshot(path=str(ART/'first-run-edit.png'));original=page.evaluate('clothroom.project.id');page.locator('#item-name').fill('Unsaved edit');assert page.locator('#save-state').inner_text()=='Unsaved'
   page.locator('#open-project').click();page.locator('#new-project').click();page.locator('[data-unsaved-choice=cancel]').click();assert page.evaluate('clothroom.project.id')==original
   page.locator('#new-project').click();page.locator('[data-unsaved-choice=save]').click();wait(page,'clothroom.project.items.length===0');wait(page,"document.getElementById('loading-overlay').hidden",120)
   assert json.loads((server.PROJECTS/(original+'.json')).read_text())['items'][0]['name']=='Unsaved edit'
   assert page.locator('#save-state').inner_text()=='Unsaved'
   page.locator('#add-dialog .dialog-close').click();import_model()
   page.locator('#open-project').click();page.locator('#new-project').click();page.route('**/api/save',lambda route:route.fulfill(status=500,json={'error':'Test save failure'}));page.locator('[data-unsaved-choice=save]').click();wait(page,"document.getElementById('toast').textContent.includes('Test save failure')")
   assert page.locator('#unsaved-project-dialog').is_visible() and page.evaluate('clothroom.project.items.length')==1
   page.locator('[data-unsaved-choice=discard]').click();wait(page,'clothroom.project.items.length===0');wait(page,"document.getElementById('loading-overlay').hidden",120);page.unroute('**/api/save');page.locator('#add-dialog .dialog-close').click()
   assert all('Test save failure' in error for error in errors),errors
   print('PASS first-time guidance, responsive welcome, explicit equip, basic/advanced inspector, saved/unsaved states, cancel/save/discard and failed-save protection',flush=True)
   browser.close()
 finally:http.shutdown();http.server_close()
