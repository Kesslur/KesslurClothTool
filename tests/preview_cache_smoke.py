"""Exercise browser preview reuse, memory limits and failed-load recovery."""
import functools,http.server,json,os,pathlib,sys,threading,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import preview_packet
from playwright.sync_api import sync_playwright
ROOT=pathlib.Path(__file__).resolve().parents[1]
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
http=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT)))
threading.Thread(target=http.serve_forever,daemon=True).start()
try:
 with sync_playwright() as p:
  options={'headless':True}
  if os.environ.get('KCT_TEST_BROWSER'):options['executable_path']=os.environ['KCT_TEST_BROWSER']
  browser=p.chromium.launch(**options);page=browser.new_page();page.goto('http://127.0.0.1:'+str(http.server_port)+'/tests/')
  result=page.evaluate("""async()=>{
   const {PreviewCache,previewBytes}=await import('/app/preview_cache.js'),assert=(ok,msg)=>{if(!ok)throw Error(msg);};
   const {hasLooseAsset,findPreviewAsset,replaceNativeAsset}=await import('/app/preview_companions.js');
   const record={id:'same',name:'preview.png'},assets=[{...record,resourcePath:'stream/preview.png'}];
   assert(!hasLooseAsset(assets,record),'Imported asset blocked a loose record');
   assets.push(record);
   assert(hasLooseAsset(assets,record),'Append-only index missed a loose asset');
   assert(!hasLooseAsset(assets,{...record,resourceName:'another'}),'Lookup crossed resource scopes');
   const native={id:'old',name:'jbib_000_u.ydd',resourceName:'wardrobe',resourcePath:'stream/jbib_000_u.ydd'};
   const worn={model:'old',nativeSource:'old',sourceName:native.name,sourceResource:'wardrobe',meshEdits:[[1]]};
   const edited={nativeSource:'edited',sourceResource:'edit:copy',nativeTarget:'old',targetName:native.name,targetResource:'wardrobe'};
   const unrelated={...worn,sourceResource:'another'};
   const project={assets:[native],items:[worn,edited,unrelated]};
   assert(findPreviewAsset(project.assets,'old')===native,'Index setup failed');
   replaceNativeAsset(project,0,{...native,id:'new'});
   assert(worn.model==='new'&&worn.nativeSource==='new'&&worn.meshEdits===null,'Worn item kept obsolete model');
   assert(edited.nativeTarget==='new'&&edited.nativeSource==='edited','Edited copy lost original target');
   assert(unrelated.model==='old'&&findPreviewAsset(project.assets,'new')?.id==='new','Replacement leaked across scopes or left a stale index');
   const data={positions:new Float32Array(128)},size=previewBytes(data),cache=new PreviewCache(size*2,4);let calls=0;
   const load=async()=>{calls++;await new Promise(r=>setTimeout(r,5));return data;};
   const [a,b]=await Promise.all([cache.get('a',load),cache.get('a',load)]);assert(a===b&&calls===1,'Concurrent requests duplicate work');
   await cache.get('b',load);await cache.get('a',load);await cache.get('c',load);assert(cache.entries.has('a')&&!cache.entries.has('b'),'Recently used entry evicted');
   assert(cache.bytes<=cache.limit,'Byte budget exceeded');
   await cache.get('oversized',()=>({positions:new Float32Array(4096)}));assert(!cache.entries.has('oversized')&&cache.bytes<=cache.limit,'Oversized model retained');
   let failed=false;try{await cache.get('retry',()=>{throw Error('temporary');});}catch{failed=true;}
   assert(failed&&!cache.pending.has('retry'),'Failure remained cached');await cache.get('retry',load);
   const counted=new PreviewCache(100000,2);for(let i=0;i<5;i++)await counted.get(i,()=>data);assert(counted.entries.size===2,'Entry limit exceeded');
   const shared=new Float32Array(4096);assert(previewBytes({a:shared,b:shared.subarray(1)})<shared.byteLength+512,'Shared buffers counted twice');
   assert(cache.pending.size===0,'Settled requests retained');return {concurrentLoads:1,byteBudget:cache.limit,retainedBytes:cache.bytes,retry:true,lru:true};
  }""")
  packet=preview_packet.encode({'positions':[1.,2.,3.]},lambda *args:None);calls={}
  def respond(route):
   key=route.request.url.split('?',1)[0].rsplit('/',1)[-1];calls[key]=calls.get(key,0)+1
   if key=='retry' and calls[key]==1:route.fulfill(status=503,json={'error':'temporary'});return
   time.sleep(.02);route.fulfill(body=packet,content_type='application/vnd.kesslur.preview')
  page.route('**/api/preview-assets/*',respond)
  page.evaluate("""async()=>{const {loadNativeAsset}=await import('/app/preview_packet.js');const [a,b]=await Promise.all([loadNativeAsset({id:'same'}),loadNativeAsset({id:'same'})]);if(a!==b||a.positions[1]!==2)throw Error('Decoded model not reused');await loadNativeAsset({id:'same'});try{await loadNativeAsset({id:'retry'});}catch{}await loadNativeAsset({id:'retry'});}""")
  assert calls=={'same':1,'retry':2},calls
  manifest=page.evaluate("""async()=>{const {previewCompanions}=await import('/app/preview_companions.js'),model={name:'mp_m^jbib_024_u.ydd',resourceName:'pack'},assets=Array.from({length:32000},(_,i)=>({id:'other-'+i,name:'mp_m^lowr_diff_'+String(i).padStart(4,'0')+'_a.ytd',resourceName:'pack'}));assets.push({id:'base',name:'mp_m^jbib_diff_024_a.ytd',resourceName:'pack'},{id:'selected',name:'mp_m^jbib_diff_024_b.ytd',resourceName:'pack'},{id:'cloth',name:'linked.yld',resourceName:'pack'},{id:'wrong-resource',name:'mp_m^jbib_diff_024_c.ytd',resourceName:'other'});const kept=previewCompanions(model,{nativeTextureSource:'selected'},assets);if(kept.length!==2||kept.some(a=>a.id==='wrong-resource'))throw Error('Whole manifest or wrong resource was retained');return {assetRecords:assets.length,previewRecords:kept.length};}""")
  print('PASS large pack companion filtering',manifest,flush=True)
  page.evaluate('''async()=>{
   const {previewTextureVariations,invalidatePreviewCompanions}=await import('/app/preview_companions.js');
   const model={id:'model',name:'mp_m^jbib_001_u.ydd',resourceName:'pack'};
   const record=letter=>({id:letter,name:`mp_m^jbib_diff_001_${letter}.ytd`,resourceName:'pack'});
   const assets=[model,record('b')];
   const first=previewTextureVariations(model,assets);
   assets.push({id:'thumbnail',name:'thumbnail.png'});
   if(previewTextureVariations(model,assets)!==first)throw Error('Saving a thumbnail rebuilt the variation list');
   assets.push(record('a'));
   const updated=previewTextureVariations(model,assets);
   if(updated.map(a=>a.id).join()!=='a,b')throw Error('Appended texture was missing or unsorted');
   assets[1]=record('c');
   invalidatePreviewCompanions(assets);
   if(previewTextureVariations(model,assets).map(a=>a.id).join()!=='a,c')throw Error('Replaced texture was stale');
  }''')
  print('PASS variation lookup survives thumbnail saves and refreshes after texture changes',flush=True)
  page.add_script_tag(type='importmap',content=json.dumps({'imports':{'three':'/vendor/three.module.js','three/addons/':'/vendor/addons/'}}))
  handoff=page.evaluate("""async()=>{const {DressingRoom}=await import('/app/scene.js');let attempts=0;const view={characterAssetID:'rig',nativeData:DressingRoom.prototype.nativeData,nativePreview:async(asset,item,assets,{signal,materialsOnly})=>{attempts++;signal?.throwIfAborted();await new Promise((resolve,reject)=>{const timer=setTimeout(resolve,30);signal?.addEventListener('abort',()=>{clearTimeout(timer);reject(new DOMException('Cancelled','AbortError'));},{once:true});});return {format:materialsOnly?'materials':'full'};}};const asset={id:'model',name:'model.ydd'},item={gender:'male'},controller=new AbortController(),warm=view.nativeData(asset,[],item,controller.signal);await Promise.resolve();controller.abort();const foreground=view.nativeData(asset,[],item),results=await Promise.allSettled([warm,foreground]);if(results[0].status!=='rejected'||results[1].value?.format!=='full')throw Error('Idle cancellation broke foreground selection');const partial=await view.nativeData(asset,[],item,undefined,true);if(partial.format!=='materials')throw Error('Material/full cache modes collided');return {foregroundRecovered:true,independentModes:true,attempts};}""")
  print('PASS idle-to-foreground request handoff',handoff,flush=True)
  browser.close();print('PASS browser model cache:',json.dumps(result),'packet requests:',calls,flush=True)
finally:http.shutdown();http.server_close()
