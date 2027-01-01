"""Headless real-game body choices, hair cutouts, A-pose and carpet clearance."""
import pathlib,sys,tempfile,threading
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright

def run():
 with tempfile.TemporaryDirectory()as folder:
  server.DATA=pathlib.Path(folder);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright()as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1600,'height':1100});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:print(m.text,flush=True)if m.type=='error'else None);page.goto(url);wait(page,'window.clothroom',180);page.locator('[data-tab=character]').click();page.locator('[data-gender=female]').click();wait(page,"clothroom.project.gender==='female'&&document.getElementById('loading-overlay').hidden",180);wait(page,"document.getElementById('body-jbib').options.length>300&&!document.getElementById('body-uppr').disabled&&document.getElementById('body-uppr').value==='15'",180)
    for component,number in [('uppr','15'),('lowr','15'),('feet','5')]:assert page.locator('#body-'+component).input_value()==number
    assert page.locator('#body-hair option').count()>50;assert page.locator('#body-feet option').count()>100
    pose=page.evaluate("""()=>{const r=clothroom.room;return ['L','R'].map(side=>{const a=r.boneMap['SKEL_'+side+'_UpperArm'].getWorldPosition(r.camera.position.clone()),b=r.boneMap['SKEL_'+side+'_Forearm'].getWorldPosition(a.clone()),v=b.sub(a);return Math.atan2(-v.y,Math.hypot(v.x,v.z))*180/Math.PI;});}""");assert all(abs(angle-45)<.5 for angle in pose),pose
    for variant in ('0','5'):
     page.locator('#body-feet').select_option(variant);wait(page,"document.getElementById('loading-overlay').hidden",180)
     clearance=page.evaluate("""()=>{const r=clothroom.room;let bottom=Infinity;r.world.updateMatrixWorld(true);r.character.traverse(m=>{if(m.isMesh&&m.visible&&m.userData.component==='feet')for(let i=0;i<m.geometry.attributes.position.count;i++){const p=r.camera.position.clone();m.getVertexPosition(i,p);m.localToWorld(p);bottom=Math.min(bottom,p.y);}});return bottom;}""");assert clearance>=-.002 and clearance<.1,clearance
    page.locator('#body-hair').select_option('1');wait(page,"document.getElementById('loading-overlay').hidden",180);hair=page.evaluate("""()=>{let out=[];clothroom.room.character.traverse(m=>{if(m.isMesh&&m.userData.component==='hair')out.push({alpha:m.material.alphaTest,coverage:m.material.alphaToCoverage,flip:m.material.map.flipY,vertices:m.geometry.attributes.position.count});});return out;}""");assert hair and all(m['alpha']>=.3 and m['coverage'] and m['flip']for m in hair),hair
    page.locator('#editor-close').click();page.screenshot(path=str(ART/'appearance-hair-base.png'),full_page=True);page.locator('[data-tab=character]').click();dlc=page.locator('#body-hair option').evaluate_all("options=>options.find(o=>o.value.startsWith('stock:')).value");page.locator('#body-hair').select_option(dlc);wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.evaluate('clothroom.project.bodyParts.female.hair').startswith('stock:')
    assert page.locator('#hair-swatches button').count()==48;page.locator('#hair-swatches button').nth(3).click();assert page.evaluate('clothroom.project.hairColours.female')=='#35261c';page.locator('.inspector').evaluate('(e)=>e.scrollTop=0');page.screenshot(path=str(ART/'appearance-drawer.png'),full_page=True);page.locator('#editor-close').click();page.screenshot(path=str(ART/'appearance-female.png'),full_page=True);assert not errors,errors;browser.close();print('PASS female 15/15/5 defaults, 45-degree A-pose, footwear floor clearance, hair cutouts/tint and DLC dropdown selection',flush=True)
  finally:http.shutdown();http.server_close()

if __name__=='__main__':run()
