import pathlib,tempfile,threading,time,json,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,stock_assets
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
ids=json.loads((ART/'thumbnail-extraction-baseline.json').read_text())['entries']
for parallel in ([int(x)for x in sys.argv[1:]]or[1,3]):
 with tempfile.TemporaryDirectory()as d:
  server.DATA=pathlib.Path(d);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();fixtures=[stock_assets.extract(identity,server.store_asset_file,True)for identity in ids];http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
  try:
   with sync_playwright()as p:
    b=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=b.new_page();page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180)
    result=page.evaluate("""async({fixtures,parallel})=>{let next=0;const start=performance.now();await Promise.all(Array.from({length:parallel},async()=>{while(next<fixtures.length){const f=fixtures[next++],item={id:f.entry.id,model:f.model.id,nativeSource:f.model.id,sourceName:f.model.name,sourceResource:f.model.resourceName,gender:f.entry.gender,component:f.entry.component,nativeTextureSource:f.textures[0]?.id,colour:'#ffffff'};await clothroom.room.thumbnail(item,f.assets);}}));return (performance.now()-start)/1000;}""",{'fixtures':fixtures,'parallel':parallel});b.close();print(parallel,round(result,3),flush=True);(ART/('imported-thumbnail-'+str(parallel)+'.json')).write_text(json.dumps({'parallel':parallel,'seconds':result,'count':len(ids)}))
  finally:http.shutdown();http.server_close()
