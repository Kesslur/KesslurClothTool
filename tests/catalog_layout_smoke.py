"""Headless catalog/drawer interaction with a disposable 400-item project."""
import pathlib,sys,tempfile,threading
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright

def run():
 with tempfile.TemporaryDirectory()as folder:
  server.DATA=pathlib.Path(folder);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright()as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1600,'height':1100});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:print(m.text,flush=True)if m.type=='error'else None);page.goto(url);wait(page,'window.clothroom',180)
    assert page.locator('.inspector').is_hidden();page.locator('#add-button').click();page.locator('[data-sample=tops]').click();wait(page,"clothroom.project.items.length===1&&document.getElementById('loading-overlay').hidden",180);wait(page,'clothroom.project.items[0].thumbnail',120)
    page.evaluate("""()=>{const p=clothroom.project,base=p.items[0];for(let i=1;i<400;i++){const item=structuredClone(base);item.id='catalog_'+i;item.name=(i%2?'Summer tee ':'Uniform top ')+String(i).padStart(3,'0');item.gender=i%2?'male':'female';item.visible=false;item.tags=[i%2?'Summer':'Uniform'];p.items.push(item);}}""")
    page.locator('#search').fill(' ');page.locator('#search').fill('');assert page.locator('#item-list [data-item]').count()==400
    boxes=page.evaluate("""()=>{const list=document.getElementById('item-list').getBoundingClientRect(),library=document.querySelector('.library').getBoundingClientRect();return {width:library.width,height:list.height,view:innerHeight,scroll:document.getElementById('item-list').scrollHeight};}""");assert boxes['width']>=600 and boxes['height']>boxes['view']*.65 and boxes['scroll']>boxes['height']*5,boxes
    page.locator('#item-list').evaluate('(e)=>e.scrollTop=e.scrollHeight');assert page.locator('#item-list').evaluate('(e)=>e.scrollTop')>1000
    page.locator('#gender-filter').select_option('male');assert page.locator('#item-list [data-item]').count()==201;page.locator('#search').fill('Summer tee 399');assert page.locator('#item-list [data-item]').count()==1;page.locator('#item-list [data-item]').click();wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.locator('.inspector').is_hidden()
    page.locator('[data-edit]').click();wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.locator('.inspector').is_visible();assert page.locator('#selected-name').inner_text()=='Summer tee 399';page.locator('#editor-close').click();assert page.locator('.inspector').is_hidden()
    page.locator('#search').fill('');page.locator('#gender-filter').select_option('all');page.locator('#catalog-list').click();assert page.locator('.library').get_attribute('data-view')=='list';page.locator('#catalog-grid').click();assert page.locator('.library').get_attribute('data-view')=='grid';page.locator('#item-list').evaluate('(e)=>e.scrollTop=0')
    page.locator('[data-tab=character]').click();assert page.locator('#character-panel').is_visible();page.locator('#editor-close').click();page.locator('[data-tab=tattoos]').click();assert page.locator('#tattoo-dialog').is_visible();page.keyboard.press('Escape');assert page.locator('.inspector').is_hidden()
    page.locator('.library-actions summary').click();assert page.locator('#project-tools').is_visible();page.locator('#project-tools').click();page.locator('#workspace-tools').wait_for(state='visible');page.locator('#workspace-tools .dialog-close').click()
    for width in (1024,1600):
     page.set_viewport_size({'width':width,'height':1100});assert page.locator('#viewport').bounding_box()['width']>400;assert page.locator('#item-list').bounding_box()['height']>650
    assert page.locator('#item-list .item').first.evaluate('(e)=>e.querySelector(".card-edit").getBoundingClientRect().bottom<=e.getBoundingClientRect().bottom');page.screenshot(path=str(ART/'catalog-400.png'),full_page=True);page.locator('[data-tab=character]').click();page.screenshot(path=str(ART/'catalog-drawer.png'),full_page=True);assert not errors,errors;browser.close();print('PASS 400-card catalog, expanded scroll area, gender/search filters, grid/list, preview selection, edit drawer, tabs and library tools',flush=True)
  finally:http.shutdown();http.server_close()

if __name__=='__main__':run()
