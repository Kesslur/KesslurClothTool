import pathlib,tempfile,threading,json,sys,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,stock_assets
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
ids=json.loads((ART/'thumbnail-extraction-baseline.json').read_text())['entries'][:6]
with tempfile.TemporaryDirectory()as d:
 server.DATA=pathlib.Path(d);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
 fixtures=[stock_assets.extract(identity,server.store_asset_file,True)for identity in ids]
 http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1500});page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180)
   native_responses=[];page.on('response',lambda r:native_responses.append(r.json())if r.url.endswith('/api/native-render')and r.status==200 else None);errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
   page.evaluate('''fixtures=>{window.thumbnailCalls=0;const room=clothroom.room,original=room.thumbnail.bind(room);room.thumbnail=(...args)=>{window.thumbnailCalls++;return original(...args);};clothroom.project.items=fixtures.map((f,i)=>({id:'perf_'+i,name:'Loading fixture '+i,model:f.model.id,sourceName:f.model.name,sourceResource:f.model.resourceName,gender:f.entry.gender,component:f.entry.component,nativeTextureSource:f.textures[0]?.id,visible:false,colour:'#ffffff'}));clothroom.project.assets.push(...fixtures.flatMap(f=>f.assets));}''',fixtures)
   start=time.perf_counter();page.locator('#search').fill('Loading fixture');wait(page,'clothroom.project.items.every(i=>i.thumbnail)',180);cold=time.perf_counter()-start
   calls=page.evaluate('thumbnailCalls');assert calls==len(fixtures),(calls,len(fixtures))
   page.evaluate("()=>{window.thumbnailCalls=0;clothroom.project.items.forEach(i=>{i.id+='copy';delete i.thumbnail;delete i.thumbnailKey;});}")
   start=time.perf_counter();page.locator('#search').fill('Loading');wait(page,'clothroom.project.items.every(i=>i.thumbnail)',60);cached=time.perf_counter()-start
   assert page.evaluate('thumbnailCalls')==0,'Cached thumbnails were rendered again'
   # Edited visual inputs must miss the persistent cache.
   page.evaluate("()=>{const item=clothroom.project.items[0];item.colour='#ff5533';delete item.thumbnailKey;}");page.locator('#search').fill('Loading fixture');wait(page,'thumbnailCalls===1&&clothroom.project.items.every(i=>i.thumbnailKey)',60)
   # A bounded set of hidden garments cannot evict the visible or pinned model.
   memory=page.evaluate('''async()=>{const T=await import('three'),r=clothroom.room;for(let i=0;i<30;i++){const g=new T.Group();g.visible=i===29;r.items.set('memory_'+i,g);}r.trimHiddenItems('memory_29');const hidden=[...r.items.values()].filter(g=>!g.visible).length;return {hidden,active:r.items.has('memory_29')};}''')
   assert memory['hidden']<=6 and memory['active'],memory
   assert len(native_responses)>=6 and all(r.get('backend')=='DirectX 11'for r in native_responses),native_responses
   assert page.evaluate('!clothroom.room.thumbnailRenderer'),'Native thumbnails allocated a browser renderer'
   assert not errors,errors
   report={'native_render_responses':len(native_responses),'browser_thumbnail_renderer':False,'count':len(fixtures),'first_generation_seconds':round(cold,3),'disk_cache_seconds':round(cached,3),'speedup':round(cold/cached,2),'cached_render_calls':0,'visual_edit_rebuilt':True,'hidden_model_limit':6};print(report,flush=True);(ART/('loading-cache-'+(sys.argv[1]if len(sys.argv)>1 else '089')+'.json')).write_text(json.dumps(report,indent=2));page.screenshot(path=str(ART/('loading-cache-'+(sys.argv[1]if len(sys.argv)>1 else '089')+'.png')));browser.close()
 finally:http.shutdown();http.server_close()
