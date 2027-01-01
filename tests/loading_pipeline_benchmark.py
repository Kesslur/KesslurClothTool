"""Comparable local browser timings in a disposable workspace; no user data edits."""
import json,os,pathlib,sys,tempfile,threading,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,stock_assets
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
label=sys.argv[1]
ids=json.loads((ART/'thumbnail-extraction-baseline.json').read_text())['entries'][:6]
with tempfile.TemporaryDirectory() as tmp:
 server.DATA=pathlib.Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
 fixtures=[stock_assets.extract(identity,server.store_asset_file,True)for identity in ids]
 stock_assets.catalog()
 candidate=next(m for m in stock_assets._MODEL_INDEX.values() if m['gender']=='male' and m['component']=='jbib' and len(stock_assets._TEXTURE_INDEX.get((m['asset']['space'],'jbib_diff_'+str(m['drawable']).zfill(3)+'_'),[]))>=4)
 variation=stock_assets.extract(candidate['id'],server.store_asset_file,False)
 http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright() as p:
   options={'headless':True,'args':['--enable-unsafe-swiftshader','--use-angle=swiftshader']}
   if os.environ.get('KCT_TEST_GPU'):options['args']=['--enable-gpu','--use-angle=d3d11','--disable-software-rasterizer']
   if os.environ.get('KCT_TEST_BROWSER'):options['executable_path']=os.environ['KCT_TEST_BROWSER']
   b=p.chromium.launch(**options);page=b.new_page(viewport={'width':1600,'height':1000});errors=[];
   if os.environ.get('KCT_COMPARE_BASELINE'):page.route('**/app/scene-before.js',lambda route:route.fulfill(path=str(pathlib.Path('build/performance-0132/scene.js').resolve()),content_type='text/javascript'))
   if os.environ.get('KCT_BEFORE'):
    for name in ['scene.js','thumbnail.js','main.js']:page.route('**/app/'+name,lambda route,request,name=name:route.fulfill(path=str(pathlib.Path('build/performance-0132',name).resolve()),content_type='text/javascript'))
    page.route('http://127.0.0.1:'+str(http.server_port)+'/',lambda route:route.fulfill(body=pathlib.Path('app/index.html').read_text('utf-8').replace('/app/runtime/main.js','/app/main.js'),content_type='text/html'))
   if os.environ.get('KCT_FRONTEND_BUNDLE'):page.route('http://127.0.0.1:'+str(http.server_port)+'/',lambda route:route.fulfill(body=pathlib.Path('app/index.html').read_text('utf-8').replace('/app/main.js','/app/runtime/main.js'),content_type='text/html'))
   script_requests=[];page.on('request',lambda request:script_requests.append(request.url)if request.resource_type=='script'else None)
   page.on('pageerror',lambda e:errors.append(str(e)))
   packets=[]
   def packet(response):
    if response.url.endswith('/api/native-preview')and response.ok:packets.append({'materialsOnly':bool(response.request.post_data_json.get('materialsOnly')),'bytes':int(response.headers.get('content-length',0))})
   page.on('response',packet)
   started=time.perf_counter();page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180);startup=time.perf_counter()-started
   
   if os.environ.get('KCT_COMPARE_BASELINE'):
    page.evaluate("""async fixtures=>{const {DressingRoom}=await import('/app/scene-before.js'),r=clothroom.room,optimized=r.nativeModel;for(const f of fixtures){const item={model:f.model.id,sourceName:f.model.name,sourceResource:f.model.resourceName,gender:f.entry.gender,component:f.entry.component,nativeTextureSource:f.textures[0]?.id,colour:'#ffffff'},data=await r.prewarmThumbnail(item,f.assets);r.nativeModel=DressingRoom.prototype.nativeModel;const before=await r.thumbnail(item,f.assets,data);r.nativeModel=optimized;const after=await r.thumbnail(item,f.assets,data);if(before!==after)throw Error('Thumbnail pixel parity failed for '+f.entry.id);}window.thumbnailParity=true;}""",fixtures)
   report=page.evaluate("""async({fixtures,variation})=>{
    const r=clothroom.room,ms=async fn=>{const t=performance.now();await fn();return Math.round((performance.now()-t)*10)/10;},make=f=>({id:'bench_'+f.entry.id,model:f.model.id,nativeSource:f.model.id,sourceName:f.model.name,sourceResource:f.model.resourceName,gender:f.entry.gender,component:f.entry.component,nativeTextureSource:f.textures[0]?.id,colour:'#ffffff',fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]}});
    const pixels=[];const cold=await ms(async()=>{for(const f of fixtures){const image=await r.thumbnail(make(f),f.assets);pixels.push(Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(image)))).map(b=>b.toString(16).padStart(2,'0')).join(''));}});
    const warm=await ms(async()=>{for(const f of fixtures)await r.thumbnail(make(f),f.assets);});
    const item=make(variation);await r.addItem(item,variation.assets);const model=r.items.get(item.id).children[0],geometries=[];model.traverse(m=>{if(m.isMesh)geometries.push(m.geometry);});
    const choices=variation.textures.slice(1,4);if(choices.length!==3)throw Error('Need three actual texture variations');let retained=0;const variationMs=[];
    for(const t of choices){item.nativeTextureSource=t.id;variationMs.push(await ms(()=>r.updateTextureVariation?r.updateTextureVariation(item,variation.assets):r.addItem(item,variation.assets)));let index=0,same=true;r.items.get(item.id).children[0].traverse(m=>{if(m.isMesh&&m.geometry!==geometries[index++])same=false;});if(same)retained++;}
    r.removeItem(item.id);const thumbnailResources={batches:r.thumbnailMaterialTail?.length||0,bytes:r.thumbnailMaterialBytes||0,programs:r.thumbnailRenderer.info.programs.length,geometries:r.thumbnailRenderer.info.memory.geometries};if(thumbnailResources.batches>8||thumbnailResources.bytes>32*1024*1024||thumbnailResources.geometries>2)throw Error('Thumbnail resource budget exceeded');const gl=r.renderer.getContext();return {thumbnailResources,thumbnailPixelHashes:pixels,coldThumbnailMs:cold,warmThumbnailMs:warm,thumbnailCount:fixtures.length,variationMs,retainedGeometryChanges:retained,renderer:gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL),timings:window.clothroomPerformance?.snapshot()||null};
   }""",{'fixtures':fixtures,'variation':variation})
   if os.environ.get('KCT_REUSE_PARITY'):
    report['textureReuseParity']=page.evaluate("""async fixtures=>{const r=clothroom.room,original=r.nativeModel;const results=[];for(const f of fixtures){const item={model:f.model.id,sourceName:f.model.name,sourceResource:f.model.resourceName,gender:f.entry.gender,component:f.entry.component,nativeTextureSource:f.textures[0]?.id,colour:'#ffffff'};r.nativeModel=function(data){return original.call(this,data,[]);};let fresh;try{fresh=await r.thumbnail(item,f.assets);}finally{r.nativeModel=original;}const reused=await r.thumbnail(item,f.assets);const concurrent=await Promise.all(Array.from({length:4},()=>r.thumbnail(item,f.assets)));results.push(fresh===reused&&concurrent.every(image=>image===fresh));}if(results.some(x=>!x))throw Error('Texture reuse changed thumbnail pixels: '+JSON.stringify(results));return results;}""",fixtures)
   if os.environ.get('KCT_STRESS'):
    report['resourceStress']=page.evaluate("""async fixtures=>{const r=clothroom.room,snap=()=>({batches:r.thumbnailMaterialTail.length,bytes:r.thumbnailMaterialBytes,textures:r.thumbnailRenderer.info.memory.textures,geometries:r.thumbnailRenderer.info.memory.geometries,programs:r.thumbnailRenderer.info.programs.length});let early;for(let i=0;i<48;i++){const f=fixtures[i%fixtures.length],item={model:f.model.id,sourceName:f.model.name,sourceResource:f.model.resourceName,gender:f.entry.gender,component:f.entry.component,nativeTextureSource:f.textures[0]?.id,colour:'#'+(i*31991%0xffffff).toString(16).padStart(6,'0')};await r.thumbnail(item,f.assets);if(i===15)early=snap();}const late=snap();if(late.batches>8||late.bytes>32*1024*1024||late.geometries>2||late.programs>early.programs+2||late.textures>early.textures+8)throw Error('Thumbnail resources grew beyond their budget');return {renders:48,early,late};}""",fixtures)
   if os.environ.get('KCT_RELOAD'):
    revalidated=[];cdp=page.context.new_cdp_session(page);cdp.send('Network.enable');cdp.on('Network.responseReceivedExtraInfo',lambda event:revalidated.append(event['statusCode'])if event.get('statusCode')==304 else None)
    reload_at=time.perf_counter();page.reload();wait(page,'window.clothroom',180);report['reloadSeconds']=round(time.perf_counter()-reload_at,3);report['revalidatedResponses']=len(revalidated);assert len(revalidated)>=4,'Frontend cache did not revalidate';assert page.evaluate('clothroom.room.isNative')
   assert not errors,errors;report['previewPackets']=packets;report['startupSeconds']=round(startup,3);report['scriptRequests']=len(script_requests);report['label']=label;report['sameContextParity']=page.evaluate('window.thumbnailParity||false');(ART/('loading-pipeline-'+label+'.json')).write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True);b.close()
 finally:http.shutdown();http.server_close()
