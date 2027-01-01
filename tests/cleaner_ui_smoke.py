"""Check simplified card selection and category-specific metadata controls."""
from pathlib import Path
import os,sys,tempfile,threading
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory(dir=ROOT/'build',prefix='cleaner-ui-')as tmp:
 server.DATA=Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(executable_path=os.environ.get('KCT_TEST_BROWSER','C:/Program Files/BraveSoftware/Brave-Browser/Application/brave.exe'),headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1600,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180)
   assert page.locator('#welcome-open-project').count()==0 and page.locator('#open-project').is_visible()
   page.locator('#open-project').click();page.locator('#open-dialog').wait_for(state='visible');page.locator('#open-dialog .dialog-close').click()
   page.screenshot(path=str(ART/'cleaner-welcome.png'))
   page.evaluate("""()=>{clothroom.project.items=['jbib','feet','p_head'].map((component,i)=>({id:'clean-'+i,name:['Everyday shirt','Heeled shoes','Uniform hat'][i],gender:'male',component,slot:component==='feet'?'feet':component==='jbib'?'tops':'accessories',visible:false,thumbnailError:'Test placeholder',metadata:i===1?{heelHeight:5}:i===2?{haircut:.4}:{},fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]},colour:'#ffffff'}));document.dispatchEvent(new Event('clothroom-library'));}""")
   page.locator('#search').fill(' ');page.locator('#search').fill('');page.locator('#item-list [data-item]').first.wait_for()
   for mode in ['grid','list']:
    page.locator('#catalog-'+mode).click();assert page.locator('#item-list [data-edit]').count()==0
    assert page.locator('#item-list [data-visibility]').count()==3 and page.locator('#item-list [data-remove]').count()==3
    for index in range(3):
     row=page.locator('[data-item="clean-'+str(index)+'"]')
     if index==2:row.focus();row.press('Enter')
     else:row.locator('.item-copy').click()
     assert page.locator('#item-name').input_value()==['Everyday shirt','Heeled shoes','Uniform hat'][index]
     assert page.evaluate('clothroom.project.items.every(i=>!i.visible)')
     page.locator('#game-metadata').evaluate('(e)=>{for(let p=e;p;p=p.parentElement)if(p.tagName==="DETAILS")p.open=true;}')
     assert page.locator('#meta-heels').evaluate('(e)=>e.closest("label").hidden')==(index!=1)
     assert page.locator('#meta-haircut').evaluate('(e)=>e.closest("label").hidden')==(index!=2)
     assert page.locator('#meta-props').evaluate('(e)=>e.closest("label").hidden')==(index!=2)
     if index==1:assert page.locator('#meta-heels').input_value()=='5'
     if index==2:assert page.locator('#meta-haircut').input_value()=='0.4'
     page.locator('#metadata-save').click()
     meta=page.evaluate('id=>clothroom.project.items.find(i=>i.id===id).metadata','clean-'+str(index))
     assert ('heelHeight'in meta)==(index==1) and ('haircut'in meta)==(index==2),meta
    assert page.locator('#editor-title').is_hidden() and page.locator('#item-panel .eyebrow').is_hidden()
    page.screenshot(path=str(ART/('cleaner-cards-'+mode+'.png')))
   page.locator('[data-item="clean-1"] .item-copy').click()
   duplicate=page.locator('#duplicate-gender')
   duplicate.evaluate('(e)=>{for(let p=e;p;p=p.parentElement)if(p.tagName==="DETAILS")p.open=true;}')
   duplicate.click()
   assert page.evaluate("()=>{const original=clothroom.project.items.find(i=>i.id==='clean-1'),copy=clothroom.project.items.find(i=>i.id!==original.id&&i.name==='Heeled shoes · Female');return original.gender==='male'&&copy?.gender==='female'&&copy.forceNew&&!copy.visible&&copy.metadata.heelHeight===5;}")
   assert duplicate.inner_text()=='Duplicate for male'
   duplicate.evaluate('(e)=>{for(let p=e;p;p=p.parentElement)if(p.tagName==="DETAILS")p.open=true;}')
   duplicate.click()
   assert page.evaluate("clothroom.project.items.some(i=>i.name==='Heeled shoes · Female · Male'&&i.gender==='male')")
   # Keep the library stationary and verify items outside the virtual rows are prepared.
   page.evaluate('''()=> {
    clothroom.room.prewarmThumbnail=async()=>null;
    clothroom.room.thumbnail=async()=>{const canvas=document.createElement('canvas');canvas.width=160;canvas.height=192;return canvas.toDataURL();};
    const base=clothroom.project.items[0];
    clothroom.project.items=Array.from({length:30},(_,i)=>({...base,id:'queue-'+i,
     name:'Queue '+String(i).padStart(2,'0'),model:i.toString(16).padStart(64,'0'),
     thumbnail:null,thumbnailKey:null,thumbnailError:null,visible:false}));
   }''')
   page.locator('#catalog-grid').click()
   page.locator('#search').fill('Queue')
   assert page.locator('[data-item="queue-29"]').count()==0
   wait(page,'clothroom.project.items.every(item=>item.thumbnail)',90)
   assert page.locator('#item-list').evaluate('(e)=>e.scrollTop')==0
   assert not errors,errors;browser.close();print('PASS single Open action, card/keyboard editing without equipping, preserved Equip/Remove, relevant shoe/hat settings and hidden-field data preservation')
 finally:http.shutdown();http.server_close()
