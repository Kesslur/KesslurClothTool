"""Resize the real editor repeatedly, including its menus and export dialogs."""
from pathlib import Path
import os,sys,tempfile,threading,json
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory(dir=ROOT/'build',prefix='resize-audit-')as tmp:
 server.DATA=Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(executable_path=os.environ.get('KCT_TEST_BROWSER','C:/Program Files/BraveSoftware/Brave-Browser/Application/brave.exe'),headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1080});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,"window.clothroom&&document.documentElement.dataset.workspaceRestored==='true'",180)
   page.locator('#background-toggle').click()
   page.locator('#preview-lighting [data-lighting=warm]').click()
   assert page.evaluate("clothroom.room.environment.visible===false && clothroom.room.key.color.getHex()===0xfff2e0 && clothroom.room.roomLights.visible===false")
   page.locator('#preview-lighting [data-lighting=neutral]').click()
   assert page.evaluate("clothroom.room.key.color.getHex()===0xffffff")
   page.locator('#background-toggle').click()
   page.locator('#preview-lighting [data-lighting=warm]').click()
   assert page.evaluate("clothroom.room.environment.visible===true && clothroom.room.roomLights.visible===true")
   focus=page.locator('#camera-auto-focus')
   focus.click();assert focus.get_attribute('aria-pressed')=='true'
   focus.click();assert focus.get_attribute('aria-pressed')=='false'
   failures=[];results=[]
   def inspect(label):
    result=page.evaluate("""()=>{const box=e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right,bottom:r.bottom,cx:(r.left+r.right)/2,cy:(r.top+r.bottom)/2};},visible=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';const header=document.querySelector('.app-header'),bar=document.querySelector('.studio-bar'),panels=[...document.querySelectorAll('.workspace>.library,.workspace>.studio,.workspace>.inspector')].filter(visible),toolbar=[...bar.children].filter(e=>e.matches('.playback-controls,.motion-tabs,.view-actions'));return {width:innerWidth,height:innerHeight,documentWidth:document.documentElement.scrollWidth,header:box(header),headerGroups:[...header.children].map(box),panels:panels.map(box),bar:box(bar),toolbar:toolbar.map(box),motion:box(bar.querySelector('.motion-tabs')),viewport:box(document.getElementById('viewport')),canvas:box(document.querySelector('#viewport canvas'))};}""")
    problems=[]
    if result['documentWidth']>result['width']+1:problems.append('page overflows horizontally')
    if result['header']['h']>72:problems.append('header grows taller')
    for key in ['headerGroups','toolbar']:
     groups=sorted(result[key],key=lambda b:b['x'])
     if any(a['right']>b['x']+1 for a,b in zip(groups,groups[1:])):problems.append(key+' overlap')
    if abs(result['bar']['cx']-result['motion']['cx'])>2:problems.append('animations off center')
    if max(b['cy']for b in result['toolbar'])-min(b['cy']for b in result['toolbar'])>2:problems.append('toolbar rows uneven')
    for panel in result['panels']:
     if panel['right']>result['width']+1 or panel['x']<0:problems.append('panel outside window')
    if result['viewport']['w']<180 or result['viewport']['h']<100:problems.append('preview collapsed')
    if abs(result['canvas']['w']-result['viewport']['w'])>2:problems.append('canvas width stale')
    results.append({'label':label,'metrics':result,'problems':problems});failures.extend((label,problem)for problem in problems)
   for round in range(2):
    for width,height in [(1920,1080),(1580,900),(1280,800),(1024,700),(900,650),(800,600),(1920,1080)]:
     page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(120);inspect(str(round)+'-'+str(width));page.screenshot(path=str(ART/('resize-'+str(width)+'.png')))
     for trigger,menu in [('#camera-tools>summary','#camera-tools .camera-menu'),('.library-actions>summary','.library-bottom')]:
      page.locator(trigger).click();page.wait_for_timeout(50);bounds=page.locator(menu).bounding_box()
      if bounds and(bounds['x']<0 or bounds['x']+bounds['width']>width+1):failures.append((str(width),menu+' outside window',bounds,page.locator(menu).get_attribute('style')))
      page.keyboard.press('Escape');page.locator(trigger).evaluate('(e)=>e.parentElement.open=false')
   # Populated cards, inspector editing, grid/list, and saved panel widths.
   page.evaluate("""()=>{clothroom.project.items=Array.from({length:40},(_,i)=>({id:'resize-'+i,name:'Resize clothing item with a long descriptive name '+i,gender:'male',component:'jbib',slot:'tops',visible:false,fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]},colour:'#ffffff'}));document.dispatchEvent(new Event('clothroom-library'));}""")
   page.locator('#search').fill('Resize');page.locator('#item-list .item-copy').first.click()
   for mode in ['grid','list']:
    page.locator('#catalog-'+mode).click()
    for width,height in [(1920,1080),(1280,800),(1024,700),(900,650),(800,600),(1920,1080)]:
     page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(120);inspect(mode+'-'+str(width))
     outside=page.locator('#item-list .item').first.evaluate("""e=>{const b=e.getBoundingClientRect();return [...e.querySelectorAll('button')].some(button=>{const r=button.getBoundingClientRect();return r.left<b.left-1||r.right>b.right+1||r.bottom>b.bottom+1;});}""")
     if outside:failures.append((str(width),mode+' card buttons outside card'))
     page.screenshot(path=str(ART/('resize-'+mode+'-'+str(width)+'.png')))
   for label in ['Resize library panel','Resize inspector panel']:
    handle=page.get_by_role('separator',name=label,exact=True);handle.focus()
    for _ in range(20):handle.press('ArrowRight')
   for width,height in [(1920,1080),(1280,800),(1024,700),(900,650),(800,600),(1920,1080)]:
    page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(120);inspect('resized-panels-'+str(width))
   page.locator('#workspace-layout').evaluate('(e)=>{e.value="focus";e.dispatchEvent(new Event("change"));}')
   page.wait_for_timeout(120);inspect('focus');page.locator('#workspace-reset').evaluate('(e)=>e.click()');page.wait_for_timeout(120);inspect('reset')
   for width,height in [(1920,1080),(1024,700),(800,600)]:
    page.set_viewport_size({'width':width,'height':height})
    for trigger,dialog in [('#help-nav','#help-dialog'),('#add-button','#add-dialog'),('#open-project','#open-dialog'),('#export-project','#export-dialog')]:
     page.locator(trigger).click();page.locator(dialog).wait_for(state='visible');box=page.locator(dialog).bounding_box()
     if box['x']<0 or box['y']<0 or box['x']+box['width']>width+1 or box['y']+box['height']>height+1:failures.append((str(width),dialog+' outside window'))
     
     if page.locator(dialog).evaluate('(e)=>e.scrollWidth>e.clientWidth+2'):failures.append((str(width),dialog+' content overflows horizontally'))
     close=page.locator(dialog+' > .dialog-close');initial=close.bounding_box();page.locator(dialog).evaluate('(e)=>{e.scrollTop=e.scrollHeight;const s=e.querySelector(".export-scroll");if(s)s.scrollTop=s.scrollHeight;}');after=close.bounding_box()
     if not after or after['y']<box['y'] or after['y']>box['y']+box['height']:failures.append((str(width),dialog+' close not reachable'))
     page.locator(dialog).evaluate('(e)=>e.close()')
   assert not errors,errors
   (ROOT/'build/resize-audit.json').write_text(json.dumps({'results':results,'failures':failures},indent=2));browser.close();print(json.dumps({'checks':len(results),'failures':failures}));assert not failures,failures
 finally:http.shutdown();http.server_close()
