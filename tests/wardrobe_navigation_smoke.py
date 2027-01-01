"""Real wardrobe clipping, camera limits, vertical drag and recursive folder intake."""
import pathlib,sys,tempfile,threading,json
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets as n
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright

def run():
 with tempfile.TemporaryDirectory()as directory:
  server.DATA=pathlib.Path(directory);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();folder=server.DATA/'models';(folder/'nested').mkdir(parents=True)
  for path in [folder/'one.obj',folder/'nested/two.obj']:path.write_text('v 0 0 0\nv 0 1 0\nv 1 0 0\nf 1 2 3\n')
  http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright()as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1600,'height':1100});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:print(m.text,flush=True)if m.type=='error'else None);page.goto(url);wait(page,'window.clothroom',180)
    stats=page.evaluate('clothroom.room.roomGeometryStats');assert stats['closedDoor']and stats['afterTriangles']<stats['beforeTriangles'],stats
    extent=page.evaluate("""()=>{let p=[];clothroom.room.environment.traverse(m=>{if(m.isMesh)for(let i=0;i<m.geometry.attributes.position.count;i++)p.push(m.geometry.attributes.position.getX(i),m.geometry.attributes.position.getY(i),m.geometry.attributes.position.getZ(i));});return [0,1,2].map(axis=>{const values=p.filter((_,i)=>i%3===axis);return [Math.min(...values),Math.max(...values)];});}""");assert extent[0][0]>-1.81 and extent[0][1]<1.81 and extent[2][1]<1.73,extent
    page.evaluate("document.body.dataset.layout='focus';clothroom.room.resize()");canvas=page.locator('#viewport canvas').first;bounds=canvas.bounding_box();x=bounds['x']+bounds['width']*.5;y=bounds['y']+bounds['height']*.5;page.mouse.move(x,y)
    for i in range(8):page.mouse.wheel(0,2000);page.wait_for_timeout(80)
    assert page.evaluate('clothroom.room.camera.position.distanceTo(clothroom.room.controls.target)')<=3.1001
    before=page.evaluate('({camera:clothroom.room.camera.position.toArray(),target:clothroom.room.controls.target.toArray(),yaw:clothroom.room.world.rotation.y})');page.mouse.down(button='right');page.mouse.move(x+150,y,steps=5);page.mouse.move(x+150,y+100,steps=5);page.mouse.up(button='right');after=page.evaluate('({camera:clothroom.room.camera.position.toArray(),target:clothroom.room.controls.target.toArray()})')
    for axis in (0,2):assert abs(before['camera'][axis]-after['camera'][axis])<1e-7 and abs(before['target'][axis]-after['target'][axis])<1e-7,(before,after)
    assert after['target'][1]>before['target'][1]
    camera=page.evaluate('clothroom.room.camera.position.toArray()');page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+100,y,steps=5);page.mouse.up();assert page.evaluate('clothroom.room.world.rotation.y')!=before['yaw'];assert max(abs(a-b)for a,b in zip(page.evaluate('clothroom.room.camera.position.toArray()'),camera))<1e-7
    page.evaluate('clothroom.room.world.rotation.y=0;clothroom.room.frame()');page.mouse.move(x,y);page.mouse.wheel(0,4000);page.wait_for_timeout(200);page.set_viewport_size({'width':2048,'height':1000});page.screenshot(path=str(ART/'wardrobe-enclosed.png'),full_page=True,timeout=60000);page.set_viewport_size({'width':1600,'height':1100})
    page.evaluate("document.body.dataset.layout='standard';clothroom.room.resize()");page.locator('#add-button').click();assert page.locator('#add-dialog [data-sample]').count()==0;assert page.locator('#gta-library-toggle').is_visible();page.screenshot(path=str(ART/'import-simplified.png'))
    with page.expect_file_chooser()as chooser:page.locator('#import-model-folder').click()
    chooser.value.set_files(str(folder));wait(page,"clothroom.project.items.length===2&&document.getElementById('loading-overlay').hidden",180);assert page.locator('#add-dialog').is_hidden();assert page.evaluate("clothroom.project.assets.some(a=>a.sourcePath?.includes('nested'))");assert not errors,errors;browser.close();print('PASS wardrobe-only geometry, original closed door, zoom boundary, vertical-only pan, model rotation, simplified Add dialog and recursive folder import',flush=True)
  finally:http.shutdown();http.server_close()

if __name__=='__main__':run()
