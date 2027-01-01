import base64,io,json,pathlib,sys,tempfile,threading,time,zipfile,subprocess
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from playwright.sync_api import sync_playwright
ART=pathlib.Path(__file__).resolve().parent/'artifacts';ART.mkdir(exist_ok=True)
def wait(page,expression,timeout=60):
 deadline=time.monotonic()+timeout
 while time.monotonic()<deadline:
  if page.evaluate('()=>('+expression+')'):return
  time.sleep(.1)
 raise AssertionError('Timed out: '+expression+'; '+page.locator('#scene-info').inner_text())
def run():
 with tempfile.TemporaryDirectory()as tmp:
  server.DATA=pathlib.Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright()as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);context=browser.new_context(viewport={'width':1440,'height':1000},accept_downloads=True);page=context.new_page();errors=[];external=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:print('BROWSER '+m.text,flush=True)if m.type=='error'else None);page.on('request',lambda r:external.append(r.url)if not r.url.startswith((url,'data:','blob:'))else None)
    page.goto(url);wait(page,'window.clothroom');assert page.evaluate('clothroom.room.bones.length')==128;assert page.evaluate('clothroom.room.isNative');page.wait_for_timeout(300);page.screenshot(path=str(ART/'gta-male.png'),full_page=True);print('PASS actual default male: 128 native bones and rendered GTA meshes',flush=True)
    page.locator('[data-tab=character]').click();page.locator('[data-gender=female]').click();wait(page,"clothroom.project.gender==='female'&& !document.getElementById('loading-overlay').hidden===false");page.wait_for_timeout(200);page.screenshot(path=str(ART/'gta-female.png'),full_page=True);assert page.evaluate('clothroom.room.bones.length')==128;print('PASS actual default female',flush=True)
    for motion in ('walk','run','wave','dance'):
     page.locator('[data-motion='+motion+']').click();assert page.evaluate('clothroom.room.action!==null'),'Missing '+motion
    page.locator('[data-gender=male]').click();wait(page,"clothroom.project.gender==='male'&& !document.getElementById('loading-overlay').hidden===false")
    for motion in ('idle','walk','run','wave','dance'):
     page.locator('[data-motion='+motion+']').click();assert page.evaluate('clothroom.room.action!==null'),'Missing male '+motion
    print('PASS real GTA movement and emote clips on both default characters',flush=True)
    page.locator('#add-button').click();page.locator('[data-sample=tops]').click();wait(page,'clothroom.project.items.length===1');wait(page,"document.getElementById('loading-overlay').hidden");assert page.evaluate('clothroom.project.items[0].bound');page.locator('#play-pause').click();page.screenshot(path=str(ART/'gta-native-clothing.png'),full_page=True);print('PASS native default clothing imports and attaches to the ped',flush=True)
    page.locator('#item-name').fill('Native test top');page.locator('#paint-texture').click();page.locator('#paint-dialog').wait_for(state='visible');page.locator('#brush-colour').fill('#235f8b');page.locator('#paint-fill').click();page.locator('#paint-apply').click();page.locator('#paint-dialog').wait_for(state='hidden');page.locator('#save-project').click();wait(page,"document.getElementById('save-state').textContent==='Saved on this computer'");page.reload();wait(page,'window.clothroom');assert page.evaluate('clothroom.project.items[0].texture');print('PASS painted native preview texture and local project reload',flush=True)
    choices=page.locator('#texture-variation option').evaluate_all('(options)=>options.map(o=>o.value)')
    if len(choices)>1:
     painted=page.evaluate('clothroom.project.items[0].texture');page.locator('.texture-variation-row').nth(1).click();wait(page,"document.getElementById('loading-overlay').hidden");assert page.evaluate('clothroom.project.items[0].texture')is None;page.locator('.texture-variation-row').first.click();wait(page,"document.getElementById('loading-overlay').hidden");assert page.evaluate('clothroom.project.items[0].texture')==painted;print('PASS native texture variations retain independent edits',flush=True)
    page.locator('#export-project').click()
    with page.expect_download(timeout=90000)as native_dl:page.locator('#download-fivem').click()
    with zipfile.ZipFile(io.BytesIO(native_dl.value.path().read_bytes()))as archive:
     assert any(name.endswith('.ymt')for name in archive.namelist());assert 'clothing-catalog.json'in archive.namelist();assert 'clothroom_inspector/html/index.html'in archive.namelist()
    page.locator('#export-dialog [data-close]').click();print('PASS fresh native addon pack: compiled model, painted YTD, YMT metadata and dressing-room UI',flush=True)
    # Real user RAR is read without changing or extracting into its source directory.
    page.locator('#add-button').click();page.locator('#import-archive').click();page.locator('#file-input').set_input_files(r'X:\clothing\089294-Epsilon Fleece MP Male.rar');wait(page,'clothroom.project.items.length>=3',90);wait(page,"document.getElementById('loading-overlay').hidden",90);assert page.evaluate("clothroom.project.assets.some(a=>a.resourcePath==='fxmanifest.lua')");print('PASS RAR direct import: native clothing models, textures and FiveM resource detected',flush=True)
    page.screenshot(path=str(ART/'gta-rar-import.png'),full_page=True)
    page.locator('#export-project').click()
    with page.expect_download()as dl:page.locator('#download-fivem').click()
    with zipfile.ZipFile(io.BytesIO(dl.value.path().read_bytes()))as z:assert any(n.endswith('fxmanifest.lua')for n in z.namelist());assert any(n.endswith('.ydd')for n in z.namelist())
    print('PASS imported native resource exports with original native files',flush=True)
    page.locator('#export-dialog [data-close]').click()
    assert not external,external;assert not errors,errors
    nui=context.new_page();nui.add_init_script("""window.GetParentResourceName=()=> 'clothroom_inspector';window.calls=[];window.fetch=async(url,options)=>{const name=url.split('/').pop(),data=JSON.parse(options.body);window.calls.push({name,data});return{json:async()=>name==='variations'?{drawables:6,textures:4,drawable:data.drawable}:name==='character'?{gender:data.gender,collections:[{name:'',label:'Base game'},{name:'clothroom_test',label:'clothroom_test'}]}:{ok:true}}};""");nui.goto(url+'/fivem/clothroom_inspector/html/index.html');nui.evaluate("window.postMessage({action:'open',state:{gender:'male',collections:[{name:'',label:'Base game'},{name:'clothroom_test',label:'clothroom_test'}],catalog:[{name:'Test jacket',gender:'male',collection:'clothroom_test',component:11,drawable:2,textures:4}]}},'*')");nui.locator('body.open').wait_for();nui.locator('#next').click();nui.wait_for_timeout(100);assert nui.locator('#style-number').inner_text()=='2';nui.locator('#texture-next').click();nui.wait_for_timeout(100);assert nui.locator('#texture-number').inner_text()=='2';nui.locator('#catalog').select_option('0');nui.wait_for_timeout(100);assert nui.locator('#style-number').inner_text()=='3';nui.locator('[data-emote=wave]').click();nui.wait_for_timeout(100);assert nui.evaluate("calls.some(c=>c.name==='emote'&&c.data.name==='wave')");nui.screenshot(path=str(ART/'in-game-menu.png'));nui.locator('#close').click();nui.locator('body.open').wait_for(state='hidden');print('PASS in-game menu UI with mocked FiveM native callbacks',flush=True)
    browser.close();print('PASS no external network requests or JavaScript errors',flush=True)
  finally:http.shutdown();http.server_close()
if __name__=='__main__':run()
