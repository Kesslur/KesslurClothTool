import pathlib,sys,tempfile,threading
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory()as d:
 server.DATA=pathlib.Path(d);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   b=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=b.new_page(viewport={'width':1920,'height':1080});page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180)
   result=page.evaluate("""async()=>{const {VirtualCatalog}=await import('/app/catalog.js'),host=document.createElement('div');host.className='library';host.style.cssText='position:fixed;inset:100px 500px 100px 100px;z-index:1000;background:#142033';const el=document.createElement('div');el.id='scroll-test';el.className='item-list';el.style.cssText='height:500px;overflow:auto;row-gap:7px';host.append(el);document.body.append(host);const catalog=new VirtualCatalog(el),rows=Array.from({length:1600},(_,i)=>({id:'piece-'+i})),card=e=>{const node=document.createElement('div');node.className='item';node.dataset.item=e.id;node.textContent=e.id;return node;};let checks=0;for(const mode of ['list','grid']){host.dataset.view=mode;catalog.setImported(rows,card,'all');for(const top of [0,200,1200,7000,20000,40000]){el.scrollTop=top;catalog.paint();const before=el.scrollTop;for(let i=0;i<12;i++){catalog.schedule();await new Promise(r=>requestAnimationFrame(r));}if(Math.abs(el.scrollTop-before)>1)throw Error('Scroll jumped '+mode+' '+before+' -> '+el.scrollTop);catalog.setImported([...rows],card,'all');if(Math.abs(el.scrollTop-before)>1)throw Error('Refresh jumped');if(el.querySelectorAll('[data-item]').length>100)throw Error('Unbounded DOM');checks++;}}host.remove();return checks;}""");assert result==12;print('PASS 1,600-item list/grid stable through 144 scroll paints, refreshes and bounded DOM',flush=True);b.close()
 finally:http.shutdown();http.server_close()
