import pathlib,sys,tempfile,threading
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from native_smoke import wait
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory()as d:
 server.DATA=pathlib.Path(d);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   b=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=b.new_page(viewport={'width':1700,'height':1000});page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,"window.clothroom&&document.documentElement.dataset.workspaceRestored==='true'",180)
   page.locator('#workspace-layout').evaluate('(e)=>{e.value="focus";e.dispatchEvent(new Event("change"));}');page.wait_for_timeout(100);assert page.evaluate('document.querySelector(".studio").clientWidth>=document.querySelector(".workspace").clientWidth-2');assert page.locator('.inspector').is_hidden();assert page.locator('.library').is_hidden();page.locator('#workspace-reset').click();assert page.evaluate('document.body.dataset.layout')=='standard';assert page.locator('.inspector').is_visible();assert page.locator('#settings-quick-fit').evaluate('(e)=>!e.parentElement.closest("details")');assert page.locator('#settings-placement').count()==1;b.close();print('PASS focus/standard layout restoration and independent Fit/Placement sections',flush=True)
 finally:http.shutdown();http.server_close()
