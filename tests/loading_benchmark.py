import pathlib,tempfile,threading,time,json,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,stock_assets
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
ids=json.loads((ART/'thumbnail-extraction-baseline.json').read_text())['entries']
with tempfile.TemporaryDirectory()as d:
 server.DATA=pathlib.Path(d);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
 fixtures=[stock_assets.extract(identity,server.store_asset_file,True)for identity in ids]
 http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page();page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180)
   report=page.evaluate('''async(fixtures)=>{const room=clothroom.room,items=fixtures.map(f=>({id:f.entry.id,model:f.model.id,sourceName:f.model.name,sourceResource:f.model.resourceName,gender:f.entry.gender,component:f.entry.component,nativeTextureSource:f.textures[0]?.id,colour:'#ffffff'}));const result={count:items.length};for(const mode of ['thumbnail','model'])for(const pass of ['cold','repeat']){let next=0;const start=performance.now();await Promise.all(Array.from({length:mode==='thumbnail'?4:1},async()=>{while(next<items.length){const i=next++;if(mode==='thumbnail')await room.thumbnail(items[i],fixtures[i].assets);else{const model=await room.loadModel(fixtures[i].model,fixtures[i].assets,items[i]);room.dispose(model);}}}));result[mode+'_'+pass]=(performance.now()-start)/1000;}return result;}''',fixtures)
   browser.close();(ART/('loading-'+sys.argv[1]+'.json')).write_text(json.dumps(report,indent=2));print(report,flush=True)
 finally:http.shutdown();http.server_close()
