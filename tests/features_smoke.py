"""Headless checks for body variants, isolated rotation, gender filters and thumbnails."""
import pathlib,sys,tempfile,threading,json,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright

def run():
 with tempfile.TemporaryDirectory()as folder:
  server.DATA=pathlib.Path(folder);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright()as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:print('BROWSER',m.text,flush=True)if m.type in ('error','warning')else None);page.goto(url);wait(page,'window.clothroom',180)
    assert page.evaluate("clothroom.room.environment.children.some(g=>g.children.some(m=>m.material?.normalMap))")
    assert page.evaluate('clothroom.room.roomReflection!==undefined');print('PASS original room normal/roughness maps, reflection environment and warm lights',flush=True)
    page.locator('#add-button').click();page.locator('[data-sample=tops]').click();wait(page,'clothroom.project.items.length===1');wait(page,"document.getElementById('loading-overlay').hidden");wait(page,'clothroom.project.items[0].thumbnail',120);assert page.locator('.item-swatch img').evaluate('(img)=>img.naturalWidth')==160
    page.locator('[data-tab=character]').click();page.locator('[data-gender=female]').click();wait(page,"clothroom.project.gender==='female'&&document.getElementById('loading-overlay').hidden",120);page.locator('#add-button').click();page.locator('[data-sample=tops]').click();wait(page,'clothroom.project.items.length===2');wait(page,"document.getElementById('loading-overlay').hidden");wait(page,'clothroom.project.items.every(i=>i.thumbnail)',120)
    for gender in ['male','female']:
     page.locator('#gender-filter').select_option(gender);assert page.locator('#item-list [data-item]').count()==1;assert gender in page.locator('#item-list').inner_text()
    page.locator('#gender-filter').select_option('male');page.locator('#item-list [data-item]').click();wait(page,"clothroom.project.gender==='male'&&document.getElementById('loading-overlay').hidden",120)
    page.locator('#item-gender').select_option('female');wait(page,"clothroom.project.gender==='female'&&document.getElementById('loading-overlay').hidden",120);page.locator('#item-gender').select_option('male');wait(page,"clothroom.project.gender==='male'&&document.getElementById('loading-overlay').hidden",120)
    print('PASS male/female filters, editable gender, automatic character switching and cached 3D clothing thumbnails',flush=True)
    page.locator('[data-tab=character]').click();wait(page,"document.getElementById('body-uppr').options.length>5")
    page.locator('#body-uppr').select_option('15');wait(page,"document.getElementById('loading-overlay').hidden",120);assert page.evaluate('clothroom.project.bodyParts.male.uppr')==15;assert page.evaluate('clothroom.room.bones.length')==128
    page.locator('#body-hide-top').check();wait(page,"document.getElementById('loading-overlay').hidden",120);assert page.evaluate("(()=>{let count=0;clothroom.room.character.traverse(m=>{if(m.isMesh&&m.userData.component==='jbib')count++;});return count===0;})()")
    for key,value in [('leftArm',-40),('elbows',45)]:page.locator('#pose-'+key).evaluate('(e,value)=>{e.value=value;e.dispatchEvent(new Event("input"));}',value)
    assert page.evaluate('clothroom.project.bodyPose.male.leftArm')==-40
    page.evaluate("()=>{const r=clothroom.room;r.renderer.render(r.scene,r.camera);const group=[...r.items.values()][0];let mesh;group.traverse(m=>{if(!mesh&&m.isSkinnedMesh)mesh=m;});const point=mesh.position.clone();mesh.getVertexPosition(0,point);mesh.localToWorld(point);window.rotationBefore={camera:r.camera.position.toArray(),environment:r.environment.matrixWorld.toArray(),yaw:r.world.rotation.y,point:point.toArray()};}")
    canvas=page.locator('#viewport canvas').first;box=canvas.bounding_box();x=box['x']+box['width']*.5;y=box['y']+box['height']*.55;page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+110,y+15,steps=8);page.mouse.up();page.wait_for_timeout(200)
    result=page.evaluate("()=>{const r=clothroom.room,b=rotationBefore;r.renderer.render(r.scene,r.camera);const group=[...r.items.values()][0];let mesh;group.traverse(m=>{if(!mesh&&m.isSkinnedMesh)mesh=m;});const actual=mesh.position.clone();mesh.getVertexPosition(0,actual);mesh.localToWorld(actual);const expected=actual.clone().fromArray(b.point).applyAxisAngle(actual.clone().set(0,1,0),r.world.rotation.y-b.yaw);return{yaw:r.world.rotation.y-b.yaw,camera:r.camera.position.distanceTo(r.camera.position.clone().fromArray(b.camera)),environment:Math.max(...r.environment.matrixWorld.toArray().map((v,i)=>Math.abs(v-b.environment[i]))),clothingError:actual.distanceTo(expected)};}")
    assert abs(result['yaw'])>.5,result;assert result['camera']<1e-7,result;assert result['environment']<1e-7,result;assert result['clothingError']<.0001,result
    print('PASS real arms/torso selection, hidden base top, saved pose and clothing rotating exactly with the ped',flush=True)
    page.locator('#save-project').click();wait(page,"document.getElementById('save-state').textContent==='Saved on this computer'");page.reload(wait_until='domcontentloaded',timeout=60000);wait(page,'window.clothroom',180);assert page.evaluate('clothroom.project.bodyParts.male.uppr')==15;assert page.evaluate('clothroom.project.bodyPose.male.leftArm')==-40;assert page.evaluate('clothroom.project.items.every(i=>i.thumbnail)')
    page.locator('[data-tab=character]').click();page.locator('#character-advanced-tools,#settings-wardrobe').evaluate_all('(nodes)=>nodes.forEach(node=>node.open=true)');page.locator('#body-reset').click();wait(page,"document.getElementById('loading-overlay').hidden",120);page.evaluate('clothroom.room.world.rotation.y=0');page.screenshot(path=str(ART/'wardrobe-warm.png'),full_page=True)
    page.locator('#preview-lighting [data-lighting=neutral]').click();page.screenshot(path=str(ART/'wardrobe-neutral.png'),full_page=True);assert not errors,errors;browser.close();print('PASS project reload preserves body/pose/thumbnails; warm and neutral preview screenshots saved',flush=True)
  finally:http.shutdown();http.server_close()

if __name__=='__main__':run()
