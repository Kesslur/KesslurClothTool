"""Real recovered pack checks for the reported hat, category and library regressions."""
from pathlib import Path
import json,os,sys,tempfile,threading,shutil,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
source=ROOT/'workspace/recovered-temp-sessions/Rar$EXa8024.7105'
original=json.loads(next((source/'projects').glob('*.json')).read_text('utf-8'))
with tempfile.TemporaryDirectory(prefix='kct-reported-',dir=ROOT/'build')as tmp:
 server.DATA=Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
 items=[i for i in original['items']if i.get('gender')=='male' and any(i.get('sourceName','').endswith(t)for t in ('^p_head_000.ydd','^p_head_002.ydd'))]
 assert len(items)==2
 project={**original,'id':'reported-issues-test','items':items,'name':'Reported issue verification','tattoos':[]}
 for item in items:item['visible']=False;item.pop('thumbnail',None);item.pop('thumbnailKey',None)
 for asset in project['assets']:
  file=source/'assets'/asset['id']
  if file.is_file() and not(server.ASSETS/asset['id']).exists():os.link(file,server.ASSETS/asset['id'])
 (server.PROJECTS/'reported-issues-test.json').write_text(json.dumps(project))
 http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1080});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:print('BROWSER',m.text,flush=True)if m.type=='error'else None);page.goto(url+'/?project=reported-issues-test');wait(page,'window.clothroom',180)
   assert not errors,errors
   assert page.locator('.library').get_attribute('data-view')=='grid'
   assert page.locator('[data-category=accessories]').count()==0
   assert page.locator('#library-tattoos').count()==1
   assert page.locator('[data-motion] img').count()==4
   assert page.locator('[data-motion=walk] img').get_attribute('src').endswith('male-walk.gif')
   page.locator('[data-tab=item]').click()
   for item in items:
    page.locator('[data-item="'+item['id']+'"] .item-copy').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
    assert page.evaluate('id=>clothroom.project.items.find(i=>i.id===id).visible',item['id'])
    attachment=page.evaluate("id=>{const g=clothroom.room.items.get(id);return {parent:g.parent?.name,bounds:g.children.map(c=>c.name)}}",item['id']);assert attachment['parent']=='SKEL_Head',attachment;print(item['sourceName'],attachment,flush=True)
    if item['sourceName'].endswith('^p_head_000.ydd'):
     materials=page.evaluate("id=>{const result=[];clothroom.room.items.get(id).traverse(m=>{if(m.isMesh)result.push({shader:m.material.userData.shader,transparent:m.material.transparent,alphaTest:m.material.alphaTest});});return result}",item['id']);assert any(m['shader']=='ped_alpha'and m['transparent']and m['alphaTest']==0 for m in materials),materials
   page.screenshot(path=str(ART/'reported-hat-fixed.png'))
   item=items[-1];page.locator('[data-item="'+item['id']+'"] .item-copy').click();assert not page.evaluate('id=>clothroom.project.items.find(i=>i.id===id).visible',item['id'])
   page.locator('[data-item="'+item['id']+'"] .item-copy').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
   page.locator('#settings-piece').evaluate('(e)=>e.open=true');page.locator('#item-component').select_option('p_eyes');wait(page,"document.getElementById('loading-overlay').hidden",180)
   assert page.evaluate('id=>clothroom.project.items.find(i=>i.id===id).component',item['id'])=='p_eyes'
   assert page.locator('#item-component').input_value()=='p_eyes'
   page.locator('#settings-textures').evaluate('(e)=>e.open=false');assert not page.locator('#live-editor').is_visible()
   assert page.locator('[data-remove]').count()==2
   page.locator('[data-remove="'+item['id']+'"]').click();assert page.evaluate('clothroom.project.items.length')==1
   page.locator('#settings-textures').evaluate('(e)=>e.open=true')
   before_assets=page.evaluate('clothroom.project.assets.length')
   def drop(selector):
    page.locator(selector).evaluate("""el=>{const bytes=Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAAANElEQVR4nO3QwQ0AMAgDsdDJ2RzUKfg4C1zkmqRzuHcZd4AAAQIECBAgQIAAAQIECBD4AgsyhwG/OexZJwAAAABJRU5ErkJggg=='),c=>c.charCodeAt(0)),data=new DataTransfer();data.items.add(new File([bytes],'drop-design.png',{type:'image/png'}));el.dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:data}));}""")
   drop('#settings-textures .settings-content');wait(page,"document.getElementById('loading-overlay').hidden",180)
   assert page.evaluate('clothroom.project.assets.length')>before_assets
   assert not page.locator('#toast').inner_text().startswith(('Native asset','cannot','broken','Failed')),page.locator('#toast').inner_text()
   page.locator('#export-dialog').evaluate('(e)=>e.showModal()')
   page.evaluate("""async()=>{document.getElementById('loading-overlay').hidden=false;const p=await import('/app/work_progress.js');p.workProgress('Packing files',3,8);}""")
   assert page.locator('#export-dialog .modal-work-progress').is_visible()
   assert page.locator('#export-dialog progress').get_attribute('value')=='3'
   page.locator('#export-dialog').evaluate('(e)=>e.close()');page.locator('#loading-overlay').evaluate('(e)=>e.hidden=true')
   page.locator('#library-tattoos').click();assert page.locator('#tattoo-library').is_visible();assert page.locator('#tattoo-empty').is_visible();assert page.locator('#tattoo-editor').is_hidden()
   drop('#tattoo-dialog');wait(page,"document.getElementById('loading-overlay').hidden",180)
   assert page.evaluate('clothroom.project.tattoos.length')==1
   assert page.locator('#tattoo-place').is_visible();assert page.locator('#tattoo-right').is_hidden()
   page.locator('#tattoo-advanced>summary').click()
   page.locator('#tattoo-right').click();assert page.evaluate('clothroom.project.tattoos[0].rotation')==90
   page.locator('#tattoo-left').click();assert page.evaluate('clothroom.project.tattoos[0].rotation')==0
   page.locator('[data-tab=character]').click();page.locator('[data-gender=female]').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
   assert page.locator('[data-motion=walk] img').get_attribute('src').endswith('female-walk.gif')
   page.locator('[data-category=all]').click()
   page.evaluate("""()=>{const p=clothroom.project,base=p.items[0];for(let i=0;i<180;i++)p.items.push({...structuredClone(base),id:'scroll-'+i,name:'Scroll fixture '+String(i).padStart(3,'0'),visible:false,keepEquipped:false});document.getElementById('search').dispatchEvent(new Event('input'));}""")
   page.locator('#item-list').evaluate('(e)=>e.scrollTop=1000');page.wait_for_timeout(300)
   scroll_before=page.locator('#item-list').evaluate('(e)=>e.scrollTop')
   page.evaluate("""()=>{const list=document.getElementById('item-list'),r=list.getBoundingClientRect(),button=[...list.querySelectorAll('[data-favourite]')].find(b=>{const a=b.getBoundingClientRect();return a.top>r.top&&a.bottom<r.bottom;});if(!button)throw Error('No visible favourite');button.click();}""")
   page.wait_for_timeout(300);assert abs(page.locator('#item-list').evaluate('(e)=>e.scrollTop')-scroll_before)<2
   before_ids=page.evaluate('clothroom.project.items.map(i=>i.id)')
   page.locator('#add-button').click()
   with page.expect_file_chooser()as chooser:page.locator('#import-archive').click()
   chooser.value.set_files({'name':'broken.zip','mimeType':'application/zip','buffer':b'not a ZIP file'})
   wait(page,"!document.getElementById('import-progress')&&document.getElementById('loading-overlay').hidden",180)
   assert page.evaluate('clothroom.project.items.map(i=>i.id)')==before_ids
   assert 'AbortSignal'not in page.locator('#toast').inner_text(),page.locator('#toast').inner_text()
   print('PASS scroll position after card refresh and malformed ZIP rollback without AbortSignal error',flush=True)
   (ART/'reported-issues-performance.json').write_text(json.dumps(page.evaluate('clothroomPerformance.snapshot()'),indent=2))
   assert not errors,errors
   print('PASS recovered hats, category persistence, equipped toggle, Remove, grid default, collapsed controls and tattoo library',flush=True);browser.close()
 finally:http.shutdown();http.server_close()
