"""Launch the actual Windows build headlessly and verify its bundled native pipeline."""
from pathlib import Path
import io,json,socket,subprocess,time,urllib.request,zipfile
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
def run():
 sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close();url='http://127.0.0.1:'+str(port);process=subprocess.Popen([str(ROOT/'dist/Clothroom-v0.4/Clothroom.exe'),'--no-browser','--port',str(port)],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 try:
  for _ in range(100):
   try:
    session=json.load(urllib.request.urlopen(url+'/api/session',timeout=2));break
   except OSError:
    if process.poll()is not None:raise AssertionError('Packaged executable exited before serving requests')
    time.sleep(.15)
  else:raise AssertionError('Packaged executable did not start')
  assert session['version']=='0.4.0'
  with sync_playwright()as p:
   browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1440,'height':1000},accept_downloads=True);errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url)
   deadline=time.monotonic()+120
   while not page.evaluate('()=>!!window.clothroom'):
    if time.monotonic()>deadline:raise AssertionError('Packaged default-character setup failed: '+page.locator('#scene-info').inner_text())
    time.sleep(.2)
   assert page.evaluate('clothroom.room.bones.length')==128
   assert page.evaluate("clothroom.room.motion==='arms'&&clothroom.room.roomName==='Michael’s wardrobe'")
   center=page.evaluate("()=>{const room=clothroom.room;room.environment.updateMatrixWorld(true);const rug=room.environment.getObjectByName('v_44_1_mast_wadeca.ydr').children[4];rug.geometry.computeBoundingBox();return rug.localToWorld(rug.geometry.boundingBox.getCenter(rug.position.clone())).toArray();}")
   assert abs(center[0])<.0001 and abs(center[2])<.0001,center
   print('PASS standalone EXE: detected local GTA, extracted defaults and rendered native character',flush=True)
   page.locator('#add-button').click();page.locator('[data-sample=tops]').click()
   deadline=time.monotonic()+60
   while not page.evaluate('()=>clothroom.project.items.length===1'):
    if time.monotonic()>deadline:raise AssertionError('Bundled native clothing import failed')
    time.sleep(.1)
   page.locator('#export-project').click()
   with page.expect_download(timeout=90000)as download:page.locator('#download-fivem').click()
   with zipfile.ZipFile(io.BytesIO(download.value.path().read_bytes()))as archive:
    assert any(name.endswith('.ymt')for name in archive.namelist());assert 'clothroom_inspector/html/index.html'in archive.namelist()
    assert 'load-order.cfg'in archive.namelist();assert not json.loads(archive.read('pack-report.json'))['errors']
   page.locator('#export-dialog [data-close]').click();page.screenshot(path=str(ROOT/'tests/artifacts/standalone-app.png'),full_page=True)
   assert not errors,errors
   print('PASS standalone EXE: bundled engine compiles a new native FiveM pack',flush=True)
   page.locator('#help-nav').click();page.get_by_role('button',name='Save and close Clothroom').click();process.wait(timeout=15);assert process.returncode==0;browser.close();print('PASS local save-and-close shuts down the standalone process',flush=True)
 finally:
  if process.poll()is None:process.terminate();process.wait(timeout=10)
if __name__=='__main__':run()
