"""Exercise preview keyboard/button navigation without loading game assets."""
from pathlib import Path
import os,sys,threading
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import server
from playwright.sync_api import sync_playwright
http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start()
try:
 with sync_playwright()as p:
  browser=p.chromium.launch(executable_path=os.environ.get('KCT_TEST_BROWSER','C:/Program Files/BraveSoftware/Brave-Browser/Application/brave.exe'),headless=True)
  page=browser.new_page();page.goto('http://127.0.0.1:'+str(http.server_port)+'/app/view_navigation.js')
  page.set_content('<div id="viewport"><canvas></canvas></div><input id="name">')
  page.evaluate("""async()=>{const {Vector3}=await import('/vendor/three.module.js'),{installViewNavigation}=await import('/app/view_navigation.js');window.room={element:document.querySelector('#viewport'),renderer:{domElement:document.querySelector('canvas')},world:{rotation:{y:0}},camera:{position:new Vector3(0,1,3)},controls:{enabled:true,target:new Vector3(0,1,0),minDistance:.045,maxDistance:15,update(){},dispatchEvent(){window.changes=(window.changes||0)+1;}},transform:{},constrainCamera(){}};installViewNavigation(room);room.renderer.domElement.addEventListener('pointerdown',e=>{e.preventDefault();e.stopImmediatePropagation();},true);}""")
  canvas=page.locator('canvas');canvas.click();assert canvas.evaluate('(e)=>e===document.activeElement');page.keyboard.press('ArrowLeft');assert page.evaluate('room.world.rotation.y')<0
  page.keyboard.press('ArrowRight');assert abs(page.evaluate('room.world.rotation.y'))<1e-9
  page.keyboard.press('ArrowUp');assert page.evaluate('room.controls.target.y')>1
  page.keyboard.press('ArrowDown');assert abs(page.evaluate('room.controls.target.y')-1)<1e-9
  page.keyboard.press('=');assert page.evaluate('room.camera.position.distanceTo(room.controls.target)')<3
  page.keyboard.press('-');assert abs(page.evaluate('room.camera.position.distanceTo(room.controls.target)')-3)<1e-9
  page.keyboard.press('+');assert page.evaluate('room.camera.position.distanceTo(room.controls.target)')<3
  assert page.locator('.view-navigation').count()==0
  before=page.evaluate('changes');page.locator('#name').fill('Hat');page.keyboard.press('ArrowLeft');page.keyboard.press('-');assert page.evaluate('changes')==before
  canvas.focus();page.evaluate('room.texturePainting=true');before=page.evaluate('changes');page.keyboard.press('ArrowLeft');assert page.evaluate('changes')==before
  page.evaluate('room.texturePainting=false;room.camera.position.copy(room.controls.target).add(new (room.camera.position.constructor)(0,0,.045))');page.keyboard.press('+');assert abs(page.evaluate('room.camera.position.distanceTo(room.controls.target)')-.045)<1e-9
  browser.close();print('PASS preview arrows, laptop +/= and minus, no button clutter, typing isolation, painting guard and zoom limit')
finally:http.shutdown();http.server_close()
