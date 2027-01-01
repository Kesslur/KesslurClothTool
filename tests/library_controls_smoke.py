"""Category completeness, reduced-motion silhouettes and stable scrolling layout."""
from pathlib import Path
import os,sys,tempfile,threading,re
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory(prefix='library-controls-',dir=ROOT/'build') as tmp:
 server.DATA=Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright() as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1080},reduced_motion='reduce');errors=[];page.on('pageerror',lambda error:errors.append(str(error)));page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180)
   wait(page,"[...document.querySelectorAll('.motion-tabs img')].length===4&&[...document.querySelectorAll('.motion-tabs img')].every(i=>i.complete&&i.naturalWidth>0&&i.src.endsWith('.png')&&getComputedStyle(i).visibility==='visible')")
   page.evaluate("()=>{const components=['head','hair','uppr','jbib','lowr','feet','berd','hand','teef','accs','task','decl','p_head','p_eyes','p_ears','p_lwrist','p_rwrist'];clothroom.project.items=Array.from({length:170},(_,i)=>({id:'fixture-'+i,name:components[i%17]+' example '+i,component:components[i%17],slot:({jbib:'tops',uppr:'tops',lowr:'legs',feet:'feet'})[components[i%17]]||'accessories',gender:'male',model:null,visible:false,colour:'#ffffff',thumbnailError:'fixture',favourite:i===0,fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]}}));document.dispatchEvent(new Event('clothroom-library'));}")
   page.locator('#search').fill('example');assert page.locator('#tag-filter').count()==0 and page.locator('#more-categories').count()==0 and page.locator('#library-shortcuts').is_hidden()
   labels=[re.sub(r' \([\d,]+\)$','',label) for label in page.locator('#slot-filter option').all_text_contents()];assert set(['All clothing','Favorites','Tops','Pants','Shoes','Hair','Head','Masks','Arms / torso','Bags','Neck','Undershirts','Vests','Decals','Hats','Glasses','Earrings','Watches','Bracelets','Accessories','Tattoos'])<=set(labels),labels
   for category,component in [('Hats','p_head'),('Vests','task'),('Decals','decl'),('Earrings','p_ears'),('Bracelets','p_rwrist'),('Masks','berd')]:
    page.locator('#slot-filter').select_option('component:'+component);assert page.locator('#item-list').get_attribute('data-imported-matches')=='10';assert page.locator('#item-list .item-copy b').first.inner_text().startswith(component+' example')
   page.locator('#slot-filter').select_option('favorites');assert page.locator('#item-list').get_attribute('data-imported-matches')=='1'
   page.locator('#slot-filter').select_option('tattoos');assert page.locator('#tattoo-library').is_visible() and page.locator('#item-list').is_hidden()
   page.locator('#slot-filter').select_option('all');assert page.locator('#tattoo-library').is_hidden() and page.locator('#item-list').is_visible()
   geometry=page.evaluate("()=>{const list=document.getElementById('item-list'),before=list.getBoundingClientRect();list.scrollTop=2000;return {top:before.top,height:before.height,scroll:list.scrollTop};}")
   page.evaluate("()=>{for(const detail of [{ready:0,total:8,unavailable:0},{ready:8,total:8,unavailable:0},{ready:0,total:12,unavailable:0}])document.dispatchEvent(new CustomEvent('clothroom-preview-progress',{detail}));}")
   page.wait_for_timeout(150);after=page.evaluate("()=>{const list=document.getElementById('item-list'),r=list.getBoundingClientRect();return {top:r.top,height:r.height,scroll:list.scrollTop};}");assert geometry==after,(geometry,after);assert page.locator('#preview-preparation progress').count()==0
   page.evaluate("()=>{clothroom.project.gender='female';document.dispatchEvent(new Event('clothroom-character'));}");wait(page,"[...document.querySelectorAll('.motion-tabs img')].every(i=>i.complete&&i.naturalWidth>0&&i.src.includes('female-')&&i.src.endsWith('.png'))")
   page.screenshot(path=str(ART/'library-controls-reduced-motion.png'));page.emulate_media(reduced_motion='no-preference');wait(page,"[...document.querySelectorAll('.motion-tabs img')].every(i=>i.complete&&i.naturalWidth>0&&i.src.endsWith('.gif'))")
   for width in [1920,1280,1024]:
    page.set_viewport_size({'width':width,'height':900});page.wait_for_timeout(100);bounds=page.locator('.studio-bar').evaluate("bar=>{const a=bar.getBoundingClientRect(),b=bar.querySelector('.motion-tabs').getBoundingClientRect();return Math.abs((a.left+a.width/2)-(b.left+b.width/2));}");assert bounds<2,bounds
   page.evaluate("()=>{const p=clothroom.project;p.items=p.items.filter(i=>i.component==='p_head').slice(0,5).concat(p.items.filter(i=>i.component==='jbib').slice(0,2));p.items[0].favourite=true;document.dispatchEvent(new Event('clothroom-library'));}")
   page.locator('#search').fill('example');wait(page,"document.querySelector('#slot-filter option[value=\"component:p_head\"]').textContent==='Hats (5)'")
   options=page.locator('#slot-filter option').evaluate_all('(nodes)=>nodes.map(o=>({value:o.value,text:o.textContent,count:Number(o.dataset.count)}))');seen_empty=False
   for option in options[1:]:
    if option['count']==0:seen_empty=True
    else:assert not seen_empty,options
   assert options[0]['text']=='All clothing (7)',options
   page.locator('#slot-filter').select_option('component:p_head');page.locator('#gender-filter').select_option('female');wait(page,"document.querySelector('#slot-filter option[value=\"component:p_head\"]').textContent==='Hats'");assert page.locator('#slot-filter').input_value()=='component:p_head'
   page.locator('#gender-filter').select_option('all');wait(page,"document.querySelector('#slot-filter option[value=\"component:p_head\"]').textContent==='Hats (5)'");assert page.locator('#slot-filter').input_value()=='component:p_head'
   page.screenshot(path=str(ART/'library-controls-1024.png'));assert not errors,errors;print('PASS all 21 categories, favorites/tattoos, no tag filter, no progress layout shift, visible reduced-motion posters and animated gender-specific icons',flush=True);browser.close()
 finally:http.shutdown();http.server_close()
