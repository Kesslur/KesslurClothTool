import pathlib,sys,tempfile,threading,shutil,json
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets as n
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory()as d:
 server.DATA=pathlib.Path(d);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();folder=server.DATA/'known_male';folder.mkdir();model=next((n.DEFAULTS/'male').glob('jbib_000_*.ydd'));shutil.copy2(model,folder/('mp_m_freemode_01^'+model.name))
 for pattern in ['jbib_diff_000_a_*.ytd','jbib_diff_000_b_*.ytd']:
  f=next((n.DEFAULTS/'male').glob(pattern));shutil.copy2(f,folder/('mp_m_freemode_01^'+f.name))
 http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
 try:
  with sync_playwright()as p:
   b=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=b.new_page(viewport={'width':1700,'height':1080});errors=[];calls=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('response',lambda r:print('TOOL ERROR '+r.text(),flush=True)if '/api/native-tool'in r.url and r.status>=400 else None);page.on('request',lambda req:calls.append(json.loads(req.post_data).get('action'))if '/api/native-tool'in req.url and req.post_data else None);page.goto(url);wait(page,'window.clothroom',180)
   page.locator('#add-button').click()
   with page.expect_file_chooser()as chooser:page.locator('#import-model-folder').click()
   chooser.value.set_files(str(folder));wait(page,"document.getElementById('import-review').open",180)
   assert page.locator('#import-add-all').is_disabled();assert page.locator('#import-attention').is_hidden();assert page.locator('#import-add-all').evaluate('(e)=>getComputedStyle(e).cursor')!='wait';page.locator('#import-review-done').click();page.locator('[data-item]').first.click();wait(page,"document.getElementById('loading-overlay').hidden",180)
   page.locator('#clothing-advanced').evaluate('(e)=>e.open=true')
   for action in ['optimize','atlas']:
    before=len(calls);page.locator('#tool-'+action).click();wait(page,"document.getElementById('native-tool-dialog').open&&document.getElementById('loading-overlay').hidden",180)
    assert page.locator('#tool-apply').is_enabled();assert page.locator('#tool-loading').is_hidden();assert len(calls)==before,calls
    if action=='optimize':page.locator('#tool-budget').fill('500')
    else:page.locator('#tool-size').select_option('512')
    page.route('**/api/native-tool',lambda route:(__import__('time').sleep(.25),route.continue_()));page.locator('#tool-apply').click();assert page.locator('#tool-loading').is_visible();assert page.locator('#tool-apply').is_disabled();page.screenshot(path=str(ART/('tool-'+action+'-loading.png')))
    wait(page,"!document.getElementById('native-tool-dialog').open&&document.getElementById('loading-overlay').hidden",180);page.unroute('**/api/native-tool');assert page.evaluate('clothroom.project.items[0].toolReport.operation')==action,calls;assert calls[before:]==['inspect',action],calls
    print('PASS',action,'opens without inspection, direct Apply shows loader, native changes applied',flush=True)
    page.locator('#clothing-advanced').evaluate('(e)=>e.open=true');page.locator('#tool-undo').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
   # Preview remains optional, and edited settings invalidate its pending result.
   page.locator('#clothing-advanced').evaluate('(e)=>e.open=true');page.locator('#tool-optimize').click();wait(page,"document.getElementById('loading-overlay').hidden",180);page.locator('#tool-budget').fill('800');page.locator('#tool-preview').click();wait(page,"document.getElementById('tool-loading').hidden&&document.getElementById('loading-overlay').hidden",180);assert page.locator('#native-tool-dialog').is_visible();count=calls.count('optimize');page.locator('#tool-budget').fill('400');page.locator('#tool-apply').click();wait(page,"!document.getElementById('native-tool-dialog').open&&document.getElementById('loading-overlay').hidden",180);assert calls.count('optimize')==count+1
   # Invalid settings recover to editable controls with a visible inline message.
   page.locator('#clothing-advanced').evaluate('(e)=>e.open=true');page.locator('#tool-optimize').click();wait(page,"document.getElementById('loading-overlay').hidden",180);page.locator('#tool-budget').fill('0');page.locator('#tool-apply').click();wait(page,"document.getElementById('tool-loading').hidden&&document.getElementById('tool-status').textContent.length>0",180);assert page.locator('#tool-apply').is_enabled();assert not errors,errors;b.close();print('PASS no-decision import, optional preview, changed-setting recompute, error feedback and no JavaScript errors',flush=True)
 finally:http.shutdown();http.server_close()
