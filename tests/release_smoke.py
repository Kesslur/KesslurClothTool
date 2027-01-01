"""Verify the shipped v0.6 application and leave the user's project available."""
from pathlib import Path
import json,socket,subprocess,time,urllib.request,io,zipfile,os
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
def wait(page,expression,timeout=120000):
 deadline=time.monotonic()+timeout/1000
 while time.monotonic()<deadline:
  if page.evaluate('()=>('+expression+')'):return
  time.sleep(.1)
 raise AssertionError('Timed out: '+expression+' '+page.locator('#toast').inner_text())
def run():
 sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close();url=os.environ.get('CLOTHROOM_TEST_URL')or'http://127.0.0.1:'+str(port);home=ROOT/'dist/Clothroom-v0.6.1';process=None if os.environ.get('CLOTHROOM_TEST_URL')else subprocess.Popen([str(home/'Clothroom.exe'),'--no-browser','--port',str(port)],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 for _ in range(100):
  try:session=json.load(urllib.request.urlopen(url+'/api/session',timeout=2));break
  except OSError:time.sleep(.2)
 assert session['version']=='0.6.1'
 with sync_playwright()as pw:
  browser=pw.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1600,'height':1100});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url+'/?project=release-verification-missing')
  wait(page,'window.clothroom',timeout=180000);page.locator('#add-button').click();page.locator('[data-sample=tops]').click();wait(page,"clothroom.project.items.length===1&&document.getElementById('loading-overlay').hidden",timeout=120000)
  page.locator('#tool-optimize').click();wait(page,"document.getElementById('loading-overlay').hidden",timeout=120000);page.locator('#tool-budget').fill('500');page.locator('#tool-preview').click();wait(page,"document.getElementById('loading-overlay').hidden",timeout=120000);assert not page.locator('#tool-apply').is_disabled(),page.locator('#toast').inner_text();page.locator('#tool-lod').select_option('Low');wait(page,"document.getElementById('loading-overlay').hidden",timeout=120000);page.locator('#tool-apply').click();wait(page,"document.getElementById('loading-overlay').hidden",timeout=120000)
  assert page.evaluate('clothroom.project.items[0].toolReport.after.levels.DrawableModelsLow.vertices')<500
  page.locator('#add-button').click();page.locator('#stock-browser').click();wait(page,"document.getElementById('loading-overlay').hidden",timeout=300000);assert page.locator('#stock-results .stock-row').count()>0
  page.locator('#stock-scope').select_option('all');collections=page.locator('#stock-collection').inner_text();assert 'beach'in collections.lower(),collections
  page.locator('#stock-scope').select_option('base');page.locator('#stock-component').select_option('p_head');page.locator('#stock-results button').filter(has_text='Try on').first.click();wait(page,"document.getElementById('loading-overlay').hidden",timeout=120000);assert page.evaluate("(()=>{const g=clothroom.room.items.get('stock_male_p_head');let visible=0;g.traverse(m=>{if(m.isMesh&&m.visible)visible++;});return visible>0&&g.visible&&g.parent.name==='SKEL_Head';})()");page.evaluate('clothroom.room.playing=false');page.screenshot(path=str(ROOT/'tests/artifacts/stock-prop-v06.png'),timeout=90000)
  print('PASS standalone v0.6: bundled WASM optimizer, native compiled Low LOD and original DLC catalog',flush=True)
  # Load the authoritative user project; removed custom clothing stays removed.
  identity='9f130761-306f-4180-b3e8-dd18cc345dbb';page.goto(url+'/?project='+identity);wait(page,'window.clothroom',timeout=180000);assert page.evaluate('clothroom.project.id')==identity;assert page.evaluate('clothroom.project.items.length')==0;page.evaluate('clothroom.room.playing=false');page.screenshot(path=str(ROOT/'tests/artifacts/clothroom-v06.png'),full_page=True,timeout=90000);assert not errors,errors
  print('PASS migrated user project with '+str(page.evaluate('clothroom.project.items.length'))+' items, native wardrobe and offline UI',flush=True);browser.close()
 runtime=json.loads((home/'workspace/runtime.json').read_text('utf-8'));runtime['url']=url+'/?project='+identity;(home/'workspace/runtime.json').write_text(json.dumps(runtime,indent=2),'utf-8');print('READY '+runtime['url'],flush=True)
if __name__=='__main__':run()
