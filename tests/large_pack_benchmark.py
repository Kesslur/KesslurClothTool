"""Repeatable real-model catalog stress test; all project writes are disposable."""
import argparse,json,os,pathlib,sys,tempfile,threading,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,stock_assets
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
parser=argparse.ArgumentParser();parser.add_argument('--items',type=int,default=1000);parser.add_argument('--label',default='0124');args=parser.parse_args();assert 100<=args.items<=10000
ids=json.loads((ART/'thumbnail-extraction-baseline.json').read_text())['entries'][:6]
with tempfile.TemporaryDirectory()as tmp:
 server.DATA=pathlib.Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();fixtures=[stock_assets.extract(i,server.store_asset_file,True)for i in ids]
 http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   options={'headless':True,'args':['--enable-unsafe-swiftshader','--use-angle=swiftshader']}
   if os.environ.get('KCT_TEST_BROWSER'):options['executable_path']=os.environ['KCT_TEST_BROWSER']
   browser=p.chromium.launch(**options);page=browser.new_page(viewport={'width':1600,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180)
   page.evaluate("""({fixtures,count})=>{const p=clothroom.project;p.name='Disposable large pack';p.assets.push(...fixtures.flatMap(f=>f.assets));p.items=Array.from({length:count},(_,i)=>{const f=fixtures[i%fixtures.length];return {id:'large-'+i,name:'Benchmark '+String(i).padStart(5,'0'),model:f.model.id,nativeSource:f.model.id,sourceName:f.model.name,sourceResource:f.model.resourceName,gender:f.entry.gender,component:f.entry.component,slot:'accessories',nativeTextureSource:f.textures[0]?.id||null,colour:'#'+(0x777777+i).toString(16).padStart(6,'0'),visible:false,fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]}};});window.scrollFrames=[];let last=performance.now();window.sampleFrames=true;function sample(now){if(!sampleFrames)return;scrollFrames.push(now-last);last=now;requestAnimationFrame(sample);}requestAnimationFrame(sample);}""",{'fixtures':fixtures,'count':args.items})
   page.locator('#search').fill('Benchmark');wait(page,"Number(document.getElementById('item-list').dataset.totalMatches)>0");max_nodes=0;started=time.perf_counter()
   for step in range(16):
    page.evaluate("step=>{const list=document.getElementById('item-list');list.scrollTop=(list.scrollHeight-list.clientHeight)*step/15;}",step);page.wait_for_timeout(80);max_nodes=max(max_nodes,page.locator('#item-list [data-item]').count())
   settled=time.perf_counter();wait(page,"(()=>{const list=document.getElementById('item-list'),b=list.getBoundingClientRect(),visible=[...list.querySelectorAll('[data-item]')].filter(e=>{const r=e.getBoundingClientRect();return r.bottom>=b.top&&r.top<=b.bottom;});return visible.length&&visible.every(e=>clothroom.project.items.find(i=>i.id===e.dataset.item)?.thumbnail);})()",180)
   result=page.evaluate("""()=>{sampleFrames=false;const r=clothroom.room,frames=scrollFrames.filter(v=>v>0).sort((a,b)=>a-b),gl=r.renderer.getContext();return {matched:Number(document.getElementById('item-list').dataset.totalMatches),thumbnailErrors:clothroom.project.items.filter(i=>i.thumbnailError).length,preparedThumbnails:clothroom.project.items.filter(i=>i.thumbnail).length,frameGapP95Ms:frames[Math.floor(frames.length*.95)]||0,renderer:gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL),timings:clothroomPerformance.snapshot()};}""")
   result.update(items=args.items,maxRenderedCards=max_nodes,scrollAndSettleSeconds=round(time.perf_counter()-started,3),finalViewportReadySeconds=round(time.perf_counter()-settled,3),label=args.label)
   assert result['matched']==args.items and max_nodes<80,result
   assert result['thumbnailErrors']==0 and result['preparedThumbnails']<args.items//2,result
   assert not errors,errors
   (ART/('large-pack-'+args.label+'.json')).write_text(json.dumps(result,indent=2));page.screenshot(path=str(ART/('large-pack-'+args.label+'.png')));browser.close();print(json.dumps({k:v for k,v in result.items()if k!='timings'}),flush=True)
 finally:http.shutdown();http.server_close()
