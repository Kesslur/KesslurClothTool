import pathlib,tempfile,threading,json,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,stock_assets
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory()as d:
 server.DATA=pathlib.Path(d);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
 entries=stock_assets.listing();fixtures=[]
 for component in ['jbib','lowr','feet','p_head','p_eyes','task','berd']:
  entry=next(e for e in entries if e['gender']=='male'and e['component']==component and e['baseGame']and e['drawable']==({'p_eyes':1,'task':1,'berd':1}.get(component,0)));fixtures.append(stock_assets.extract(entry['id'],server.store_asset_file,True))
 http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1080});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180)
   page.evaluate('''fixtures=>{clothroom.project.items=fixtures.map((f,i)=>({id:'polish_'+i,name:['Everyday tee','Classic denim','Low sneakers','Headphones','Everyday glasses','Fitted vest','Face covering'][i],slot:{jbib:'tops',lowr:'legs',feet:'feet'}[f.entry.component]||'accessories',model:f.model.id,nativeSource:f.model.id,sourceName:f.model.name,sourceResource:f.model.resourceName,gender:f.entry.gender,component:f.entry.component,nativeTextureSource:f.textures[0]?.id,visible:false,colour:'#ffffff',roughness:.8,bound:true,fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]}}));clothroom.project.assets.push(...fixtures.flatMap(f=>f.assets));}''',fixtures)
   page.locator('#search').fill('e');page.locator('#catalog-grid').click();wait(page,'clothroom.project.items.every(i=>i.thumbnail)',180)
   # Check card images against freshly rendered instances, including overlapping workers.
   comparison=page.evaluate("""async()=>{const result=[];for(const item of clothroom.project.items){const record=clothroom.project.assets.find(a=>a.id===item.thumbnail);const stored=await(await fetch('/assets/'+record.id+'/'+record.name)).blob();const fresh=await(await fetch(await clothroom.room.thumbnail(item,clothroom.project.assets))).blob();const digest=async blob=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await blob.arrayBuffer())),n=>n.toString(16).padStart(2,'0')).join('');result.push({name:item.name,component:item.component,source:item.sourceName,same:await digest(stored)===await digest(fresh),thumbnail:item.thumbnail});}return result;}""")
   (ART/'polish-090-thumbnails.json').write_text(json.dumps(comparison,indent=2))
   assert all(entry['same']for entry in comparison),comparison
   print('Thumbnail consistency',[(entry['name'],entry['same'])for entry in comparison],flush=True)
   assert page.locator('.card-edit').count()==0
   page.locator('[data-item="polish_1"]').click();wait(page,"document.getElementById('loading-overlay').hidden",180);page.locator('[data-item="polish_1"] .wear-pin').check();wait(page,"clothroom.project.items.find(i=>i.id==='polish_1').keepEquipped")
   page.locator('[data-item="polish_0"]').click();wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.locator('#outfit-items .outfit-chip').count()==2
   assert page.locator('#settings-textures').get_attribute('open') is not None
   assert page.locator('#texture-swatches button').count()>0;assert not page.locator('#settings-piece').evaluate('(e)=>e.open');assert page.locator('#outfit-strip').evaluate('(e)=>e.parentElement.classList.contains("library")')
   page.screenshot(path=str(ART/'polish-090-clothing.png'))
   # Pin/remove actions preserve the existing equip rules.
   page.locator('[data-outfit-pin="polish_0"]').click();assert page.evaluate("clothroom.project.items.find(i=>i.id==='polish_0').keepEquipped")
   page.locator('[data-outfit-remove="polish_0"]').click();assert not page.evaluate("clothroom.project.items.find(i=>i.id==='polish_0').visible")
   page.locator('[data-tab=character]').click();page.locator('#preview-lighting [data-lighting=neutral]').click();assert page.evaluate('clothroom.room.lightingMode')=='neutral';page.screenshot(path=str(ART/'polish-090-character.png'))
   page.locator('#character-advanced-tools').evaluate('(e)=>e.open=true');page.locator('#settings-animations>summary').click();assert page.locator('#clip-select').is_visible();assert page.locator('#browse-game-animations').is_visible()
   # A delayed model swap keeps the previous canvas and shows a compact progress card.
   page.locator('#preview-lighting [data-lighting=warm]').click();page.locator('#settings-animations>summary').click()
   page.route('**/api/body-character',lambda route:(__import__('time').sleep(.6),route.continue_()));page.locator('[data-gender=female]').click();assert page.locator('#loading-overlay').is_visible();assert page.evaluate('clothroom.room.loading');page.screenshot(path=str(ART/'polish-090-loading.png'));wait(page,"document.getElementById('loading-overlay').hidden&&clothroom.project.gender==='female'",180);page.unroute('**/api/body-character')
   for width in [1440,1100,800]:
    page.set_viewport_size({'width':width,'height':1000});page.wait_for_timeout(250)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
    page.screenshot(path=str(ART/f'polish-090-{width}.png'))
   assert not errors,errors
   print('PASS cleaner cards, larger swatches, outfit pin/remove, grouped settings, neutral lighting, preserved loading preview, responsive layout and no JS errors',flush=True);browser.close()
 finally:http.shutdown();http.server_close()
