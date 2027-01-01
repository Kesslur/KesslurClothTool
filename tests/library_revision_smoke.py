"""Headless unified original/addon library and compact stage toolbar regression."""
import pathlib,sys,tempfile,threading
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright

def run():
 with tempfile.TemporaryDirectory() as directory:
  server.DATA=pathlib.Path(directory);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
  folder=server.DATA/'models';folder.mkdir();(folder/'test.obj').write_text('v 0 0 0\nv 0 1 0\nv 1 0 0\nf 1 2 3\n')
  http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':2048,'height':1100});errors=[];page.on('pageerror',lambda e:(errors.append(str(e)),print('ERROR',e,flush=True)));page.goto(url);print('Loaded page',flush=True);wait(page,'window.clothroom',180);print('Ready',flush=True)
    assert page.locator('.studio-bar .animation-bar').count()==1
    assert page.locator('.studio-footer').count()==0 and page.locator('#stock-panel').count()==0
    assert page.locator('[data-motion]').evaluate_all('(nodes)=>nodes.map(n=>n.dataset.motion)')==['arms','idle','walk','run']
    assert page.locator('.playback-controls #play-pause').count()==1
    assert not page.locator('#slot-filter').is_visible()
    assert page.locator('.character-card').count()==0
    page.locator('[data-tab=character]').click()
    assert page.locator('#ped-selection #import-ped').is_visible()
    assert 'ped' in page.locator('#import-ped').inner_text()
    assert page.locator('#preview-lighting').is_visible()
    assert page.evaluate("clothroom.project.bodyParts.male.jbib===-1&&clothroom.project.bodyParts.female.jbib===-1")
    page.locator('[data-gender=female]').click();wait(page,"clothroom.project.gender==='female'&&document.getElementById('loading-overlay').hidden",180)
    page.locator('#body-head').select_option('2');wait(page,"document.getElementById('loading-overlay').hidden",180)
    matching=page.evaluate("""()=>{const matches=[];clothroom.room.character.traverse(m=>{if(m.isMesh&&m.userData.component==='uppr')matches.push({matched:m.material.userData.skinMatched,tone:m.material.userData.skinTone});});return matches;}""")
    assert matching and all(m['matched']for m in matching),matching
    print('PASS compact ped selection, default hidden tops, category buttons, motion order and automatic body skin matching',matching,flush=True)
    page.screenshot(path=str(ART/'head-body-matched.png'))
    page.locator('#editor-close').click()
    page.locator('#add-button').click()
    with page.expect_file_chooser() as chooser:page.locator('#import-model-folder').click()
    chooser.value.set_files(str(folder));wait(page,"clothroom.project.items.length===1&&document.getElementById('loading-overlay').hidden",180)
    print('Toggling GTA',flush=True);page.locator('#import-review-done').click() if page.locator('#import-review').is_visible() else None;page.locator('#gta-library-toggle').click();wait(page,"document.querySelectorAll('[data-stock]').length>0&&document.querySelectorAll('[data-stock]').length<100&&document.getElementById('loading-overlay').hidden",180)
    print('GTA loaded',flush=True);assert page.locator('#item-list [data-item]').count()<=1
    assert page.evaluate('clothroom.project.items.length')==1
    page.locator('#item-list').evaluate('(e)=>e.scrollTop=e.scrollHeight');page.wait_for_timeout(100);assert page.locator('[data-stock]').count()<100
    page.locator('#stock-scope').select_option('base');assert 0<page.locator('[data-stock]').count()<100
    page.locator('#gender-filter').select_option('female');page.locator('[data-category=feet]').click()
    assert page.locator('[data-stock]').count()>0
    assert all('female' in x for x in page.locator('[data-stock] small').all_text_contents())
    assert set(page.locator('[data-stock] .source-badge').all_text_contents())=={'GTA base'}
    page.locator('#stock-scope').select_option('dlc');assert set(page.locator('[data-stock] .source-badge').all_text_contents())=={'GTA DLC'}
    page.locator('#stock-scope').select_option('base');page.locator('#search').fill('Shoes 5');assert page.locator('[data-stock]').count()>0
    row=page.locator('[data-stock]').first;identity=row.get_attribute('data-stock');row.click();wait(page,"document.getElementById('loading-overlay').hidden&&clothroom.project.stockOutfits?.female?.feet",180)
    assert page.evaluate('clothroom.project.items.length')==1
    page.locator('[data-stock="'+identity+'"] .card-edit').click();wait(page,"clothroom.project.items.length===2&&document.getElementById('loading-overlay').hidden",180)
    assert page.evaluate('clothroom.project.items[1].forceNew&&!!clothroom.project.items[1].nativeSource')
    page.locator('#editor-close').click();page.locator('#search').fill('');page.locator('#gender-filter').select_option('all');page.locator('[data-category=all]').click();page.locator('#stock-scope').select_option('all')
    page.locator('[data-motion=walk]').click();assert page.evaluate('clothroom.room.action!==null');page.locator('[data-motion=arms]').click()
    wait(page,"!!document.querySelector('[data-stock] .item-swatch img')",180)
    assert not page.evaluate("clothroom.project.assets.some(a=>a.name.startsWith('gta-'))")
    page.screenshot(path=str(ART/'unified-library-wide.png'))
    page.set_viewport_size({'width':1280,'height':900});page.screenshot(path=str(ART/'unified-library-compact.png'))
    assert page.locator('#speed').is_visible() and page.locator('#play-pause').is_visible()
    box=page.locator('#viewport').bounding_box();assert abs(box['y']+box['height']-900)<3,box
    print('Toggling GTA',flush=True);page.locator('#gta-library-toggle').click();wait(page,"document.querySelectorAll('[data-stock]').length===0")
    assert page.locator('[data-item]').count()==2 and page.evaluate('clothroom.project.items.length')==2
    assert not errors,errors
    browser.close();print('PASS unified catalog, source/gender/search/category filters, pagination, preview vs editable copy, lazy thumbnails, toolbar and full-height viewport',flush=True)
  finally:http.shutdown();http.server_close()
if __name__=='__main__':run()
