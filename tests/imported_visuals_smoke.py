"""Read-only copies of representative user imports: weighted prop and cutout badge."""
import pathlib,sys,tempfile,threading,json,copy
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets as n
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright

def run():
 installed=pathlib.Path('dist/Clothroom-v0.7/workspace');original=json.loads((installed/'projects/9f130761-306f-4180-b3e8-dd18cc345dbb.json').read_text('utf-8'));chosen=[copy.deepcopy(next(i for i in original['items']if i.get('gender')=='female'and i.get('component')==component))for component in ['p_eyes','task']]
 with tempfile.TemporaryDirectory()as directory:
  server.DATA=pathlib.Path(directory);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();records=[]
  for item in chosen:
   source=next(a for a in original['assets']if a['id']==item['nativeSource']and a['name']==item['sourceName']and a.get('resourceName')==item.get('sourceResource'));relevant=[source]+n.companion_textures(source['name'],[a for a in original['assets']if a.get('resourceName')==source.get('resourceName')],True)
   for a in relevant:(server.ASSETS/a['id']).write_bytes((installed/'assets'/a['id']).read_bytes());records.append(a)
   item['visible']=False;item['fit']={'position':[0,0,0],'rotation':[0,0,0],'scale':[1,1,1]};item.pop('thumbnail',None);item.pop('thumbnailKey',None)
  project={'id':'visual-copy','format':'clothroom/1','name':'Visual regression copies','gender':'female','items':chosen,'assets':records};server.atomic_json(server.PROJECTS/'visual-copy.json',project)
  http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright()as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1600,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url+'/?project=visual-copy');wait(page,'window.clothroom',180)
    for item in chosen:
     page.locator('[data-item="'+item['id']+'"]').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
    details=page.evaluate("""()=>[...clothroom.room.items.values()].map(group=>{const meshes=[];group.traverse(m=>{if(m.isMesh)meshes.push({colour:m.material.color.getHexString(),cutout:m.material.alphaTest,hair:m.material.userData.hair,weighted:m.isSkinnedMesh,lod:m.material.userData.sourceLod});});return{component:group.userData.component,onWorld:group.parent===clothroom.room.world,meshes};})""")
    prop=next(x for x in details if x['component']=='p_eyes');badge=next(x for x in details if x['component']=='task');assert prop['onWorld']and any(m['weighted']for m in prop['meshes']),details;assert all(not m['hair']and m['colour']=='ffffff'for m in badge['meshes']),details;assert all(m['cutout']>0 for m in badge['meshes']),details
    page.screenshot(path=str(ART/'imported-materials-and-weights.png'));assert not errors,errors;browser.close();print('PASS genuine imported weighted accessory follows skeleton and cutout badge keeps original colour instead of hair dye',flush=True)
  finally:http.shutdown();http.server_close()
if __name__=='__main__':run()
