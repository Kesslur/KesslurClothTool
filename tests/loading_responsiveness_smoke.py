"""Real variation parity plus foreground loading/scroll-cancellation regressions."""
import json,os,pathlib,sys,tempfile,threading,io
from PIL import Image
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,stock_assets
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
label=sys.argv[1]if len(sys.argv)>1 else '0123'
with tempfile.TemporaryDirectory() as tmp:
 server.DATA=pathlib.Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
 stock_assets.catalog();candidate=next(m for m in stock_assets._MODEL_INDEX.values()if m['gender']=='male'and m['component']=='jbib'and len(stock_assets._TEXTURE_INDEX.get((m['asset']['space'],'jbib_diff_'+str(m['drawable']).zfill(3)+'_'),[]))>=4)
 fixture=stock_assets.extract(candidate['id'],server.store_asset_file,False)
 replacements=[]
 for name,colour in [('a','red'),('b','blue')]:
  image=io.BytesIO();Image.new('RGBA',(32,32),colour).save(image,'PNG');replacements.append(server.store_asset('replacement-'+name+'.png',image.getvalue()))
 http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   options={'headless':True,'args':['--enable-unsafe-swiftshader','--use-angle=swiftshader']}
   if os.environ.get('KCT_TEST_BROWSER'):options['executable_path']=os.environ['KCT_TEST_BROWSER']
   browser=p.chromium.launch(**options);page=browser.new_page(viewport={'width':1600,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));held=[]
   page.route('**/api/dressing-room',lambda route:held.append(route))
   page.goto('http://127.0.0.1:'+str(http.server_port),wait_until='domcontentloaded')
   wait(page,'window.clothroom',180)
   assert page.locator('#startup-loading').is_hidden()
   assert not held and not page.evaluate('!!clothroom.room.environment')
   assert page.evaluate('clothroom.room.scene.background===clothroom.room.studioBackdrop')
   assert page.locator('.startup-stages [data-state=ready]').count()==3
   page.locator('#background-toggle').click()
   until=__import__('time').monotonic()+10
   while not held and __import__('time').monotonic()<until:page.wait_for_timeout(50)
   assert held
   held.pop().continue_()
   wait(page,"clothroom.room.environment?.visible",180)
   page.evaluate("clothroom.room.setLighting('neutral');clothroom.room.setLighting('warm')")
   page.evaluate("""async f=>{const item={id:'variation-fixture',name:'Variation fixture',slot:'tops',model:f.model.id,nativeSource:f.model.id,sourceName:f.model.name,sourceResource:f.model.resourceName,gender:'male',component:'jbib',nativeTextureSource:f.textures[0].id,colour:'#ffffff',visible:false,bound:true,fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]}};clothroom.project.items=[item];clothroom.project.assets.push(...f.assets);await clothroom.room.addItem(item,clothroom.project.assets);document.dispatchEvent(new Event('clothroom-library'));}""",fixture)
   page.locator('#search').fill('Variation fixture');page.locator('[data-item=variation-fixture] .item-copy').click();wait(page,"document.getElementById('loading-overlay').hidden")
   page.evaluate("""()=>{const model=clothroom.room.items.get('variation-fixture').children[0];window.keptModel=model;window.keptSkeleton=model.nativeSkeleton;window.keptGeometry=[];model.traverse(m=>{if(m.isMesh)keptGeometry.push(m.geometry);});}""")
   page.locator('[data-tab=item]').click()
   page.locator('.texture-variation-row').nth(page.locator('#texture-variation option').evaluate_all('(options)=>options.map(option=>option.value)').index(fixture['textures'][1]['id'])).click();wait(page,"document.getElementById('loading-overlay').hidden",120)
   parity=page.evaluate("""async()=>{const r=clothroom.room,item=clothroom.project.items[0],model=r.items.get(item.id).children[0];if(model!==keptModel||model.nativeSkeleton!==keptSkeleton)throw Error('Model/skeleton rebuilt');let i=0;model.traverse(m=>{if(m.isMesh&&m.geometry!==keptGeometry[i++])throw Error('Geometry rebuilt');});r.playing=false;r.syncBaseOutfit([item]);r.renderer.render(r.scene,r.camera);const first=r.renderer.domElement.toDataURL();await r.addItem(item,clothroom.project.assets);r.syncBaseOutfit([item]);r.renderer.render(r.scene,r.camera);const second=r.renderer.domElement.toDataURL();if(first!==second)throw Error('Material-only update differs from complete rebuild');return {retainedGeometry:i,pixelsMatch:true};}""")
   assert page.locator('.inspector').is_visible();print('PASS loading stages, lazy fallback lighting and real texture-variation pixel parity',parity,flush=True)
   textures=page.evaluate("""async replacements=>{const r=clothroom.room,model=r.items.get('variation-fixture'),mesh=model.children[0].children.find(m=>m.isMesh),base=mesh.material.map;let freed=0,sourceFreed=0;base.addEventListener('dispose',()=>sourceFreed++);await r.setTexture('variation-fixture',replacements[0]);const red=mesh.material.map;red.addEventListener('dispose',()=>freed++);await r.setTexture('variation-fixture',replacements[1]);await r.setTexture('variation-fixture',null);if(freed!==1||sourceFreed!==0||mesh.material.map!==base)throw Error('Replacement texture lifetime is incorrect');return {obsoleteFreed:freed,sourceRetained:!sourceFreed,clearedToOriginal:mesh.material.map===base};}""",replacements)
   print('PASS repeated texture replacements release obsolete resources and clear to original',textures,flush=True)
   # Make a source geometry change: the optimized path must rebuild rather than hide it.
   fallback=page.evaluate("""async()=>{const r=clothroom.room,item=clothroom.project.items[0],old=r.items.get(item.id),load=r.nativeData.bind(r);r.nativeData=async(...args)=>{const data=structuredClone(await load(...args));if(data.format==='clothroom-materials/1')data.geometryKey='changed';else data.meshes[0].positions[0]+=.01;return data;};await r.updateTextureVariation(item,clothroom.project.assets);r.nativeData=load;return r.items.get(item.id)!==old;}""");assert fallback
   # Delay thumbnail preparation so scrolling can interrupt real queue jobs deterministically.
   page.evaluate("""()=>{const r=clothroom.room;for(const id of [...r.items.keys()])r.removeItem(id);window.queueEvents=[];window.releaseQueue=false;r.prewarmSelection=async(item)=>{queueEvents.push({kind:'selection',id:item.id});};r.prewarmThumbnail=(item,assets,signal)=>new Promise((resolve,reject)=>{queueEvents.push({kind:'start',id:item.id});const timer=window.releaseQueue?setTimeout(()=>resolve(item.id),650):null;signal.addEventListener('abort',()=>{clearTimeout(timer);queueEvents.push({kind:'cancel',id:item.id});reject(new DOMException('No longer visible','AbortError'));},{once:true});});r.thumbnail=async(item,assets,prepared,{signal})=>{signal.throwIfAborted();queueEvents.push({kind:'render',id:item.id});const c=document.createElement('canvas');c.width=160;c.height=192;return c.toDataURL();};clothroom.project.items=Array.from({length:200},(_,i)=>({id:'queue-'+i,name:'Queue '+String(i).padStart(3,'0'),slot:'tops',model:clothroom.project.assets.find(a=>a.name.endsWith('.ydd')).id,colour:'#'+i.toString(16).padStart(6,'0'),visible:false}));}""")
   page.locator('#search').fill('Queue');wait(page,"queueEvents.some(e=>e.kind==='start')")
   old=page.evaluate("queueEvents.filter(e=>e.kind==='start').map(e=>e.id)")
   page.evaluate("window.releaseQueue=true;document.getElementById('item-list').scrollTop=9000");wait(page,"queueEvents.some(e=>e.kind==='cancel')")
   wait(page,"queueEvents.some(e=>e.kind==='render'&&!e.id.startsWith('queue-0'))",30)
   wait(page,"queueEvents.some(e=>e.kind==='selection')",30)
   queue=page.evaluate("""()=>{const list=document.getElementById('item-list'),b=list.getBoundingClientRect(),rows=[...list.querySelectorAll('[data-item]')],visible=rows.filter(e=>{const r=e.getBoundingClientRect();return r.bottom>=b.top&&r.top<=b.bottom;}).map(e=>e.dataset.item),below=rows.filter(e=>e.getBoundingClientRect().top>b.bottom).map(e=>e.dataset.item);return {events:queueEvents,visible,below,errors:clothroom.project.items.filter(i=>i.thumbnailError).length,visibleReady:visible.every(id=>clothroom.project.items.find(i=>i.id===id).thumbnail)};}""")
   assert any(e['kind']=='cancel'and e['id']in old for e in queue['events']),queue
   assert not any(e['kind']=='render'and e['id']in old for e in queue['events']),queue
   assert queue['visibleReady'] and queue['errors']==0,queue
   assert any(e['kind']=='start'and e['id']in queue['below']for e in queue['events']),'Idle next row not prepared'
   assert any(e['kind']=='selection'and e['id']in queue['visible']for e in queue['events']),'Idle selection was not prepared'
   timings=page.evaluate('clothroomPerformance.snapshot()');assert timings['summary']['startup']['count']==1 and timings['summary']['clothing.texture-change']['count']>=1
   assert not errors,errors;page.screenshot(path=str(ART/('responsive-library-'+label+'.png')));(ART/('loading-responsiveness-'+label+'.json')).write_text(json.dumps({'parity':parity,'queue':queue,'timings':timings},indent=2));print('PASS obsolete thumbnails cancelled, visible rows finish first, idle next row prepared, safe geometry fallback and local timings',flush=True);browser.close()
 finally:http.shutdown();http.server_close()
