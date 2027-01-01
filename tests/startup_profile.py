import pathlib,tempfile,threading,time,json,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory()as d:
 server.DATA=pathlib.Path(d);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);times=[]
   for i in range(2):
    page=browser.new_page(viewport={'width':1600,'height':1000});start=time.monotonic();page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180);times.append(round(time.monotonic()-start,3));print(page.evaluate("performance.getEntriesByType('resource').filter(e=>e.name.includes('/api/')||e.name.includes('/assets/')).map(e=>({name:e.name.split('/').slice(-2).join('/'),start:Math.round(e.startTime),duration:Math.round(e.duration),bytes:e.transferSize}))"),flush=True);page.close()
   browser.close();report={'seconds':times};(ART/('startup-'+sys.argv[1]+'.json')).write_text(json.dumps(report));print(report,flush=True)
 finally:http.shutdown();http.server_close()
