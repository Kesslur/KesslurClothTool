import pathlib,sys,tempfile,threading
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory()as d:
 server.DATA=pathlib.Path(d);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(headless=True);page=browser.new_page();page.goto('http://127.0.0.1:'+str(http.server_port)+'/app/experience.css');page.set_content('<script type="importmap">{"imports":{"three":"/vendor/three.module.js"}}</script>')
   result=page.evaluate('''async()=>{const T=await import('three'),{findProtrusions,originalItem}=await import('/app/intersections.js'),g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute([0,0,.005,.1,0,-.005,0,.2,.04],3));const body=new T.Mesh(g,new T.MeshBasicMaterial()),cloth=new T.Mesh(new T.PlaneGeometry(1,1),new T.MeshBasicMaterial());const result=await findProtrusions([body],[cloth]),original=originalItem({model:'edited',nativeSource:'edited',nativeTarget:'source',sourceName:'edited.ydd',targetName:'original.ydd',texture:'paint',meshEdits:[[1,2,3]],fit:{scale:[2,2,2]}});return {points:result.points.length,sampled:result.sampled,model:original.model,texture:original.texture,edits:original.meshEdits,scale:original.fit.scale};}''')
   assert result=={'points':1,'sampled':3,'model':'source','texture':None,'edits':None,'scale':[1,1,1]},result;print('PASS sampled protrusions distinguish outside, inside and distant skin; original comparison strips edits',flush=True);browser.close()
 finally:http.shutdown();http.server_close()
