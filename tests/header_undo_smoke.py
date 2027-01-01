"""Header geometry and universal undo across project, clothing, artwork and deletion."""
from pathlib import Path
import io,json,os,sys,tempfile,threading,subprocess,time,urllib.request
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server,native_assets as native
from PIL import Image
from playwright.sync_api import sync_playwright
from native_smoke import wait,ART
with tempfile.TemporaryDirectory(prefix='header-undo-',dir=ROOT/'build')as tmp:
 server.DATA=Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
 source=next((native.DEFAULTS/'male').glob('jbib_000_*.ydd'));model=server.store_asset_file(source.name,source);texture_source=next((native.DEFAULTS/'male').glob('jbib_diff_000_a_*.ytd'));texture=server.store_asset_file(texture_source.name,texture_source)
 image=io.BytesIO();Image.new('RGBA',(16,16),'blue').save(image,'PNG');art=server.store_asset('art.png',image.getvalue())
 item={'id':'shirt','name':'Original shirt','model':model['id'],'nativeSource':model['id'],'sourceName':model['name'],'sourceResource':None,'gender':'male','component':'jbib','slot':'tops','visible':False,'bound':True,'colour':'#ffffff','fit':{'position':[0,0,0],'rotation':[0,0,0],'scale':[1,1,1]},'nativeTextureSource':texture['id']}
 project={'format':'clothroom/1','id':'undo-test','name':'My first pack','gender':'male','assets':[model,texture,art],'items':[item],'tattoos':[{'id':'art','name':'Artwork','image':art['id'],'gender':'male','zone':'ZONE_TORSO','uv':[.5,.5],'scale':[.2,.2],'rotation':0,'visible':False}]};(server.PROJECTS/'undo-test.json').write_text(json.dumps(project))
 process=None;http=None
 if os.environ.get('KCT_TEST_PACKAGED'):
  process=subprocess.Popen([str(ROOT/'dist/Clothroom-v0.7/KesslurClothTool.exe'),'--no-browser','--workspace',str(server.DATA),'--port','0'],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  for attempt in range(300):
   if(server.DATA/'runtime.json').is_file():break
   if process.poll()is not None:raise RuntimeError('Packaged app exited early')
   time.sleep(.1)
  runtime=json.loads((server.DATA/'runtime.json').read_text());assert runtime['version']=='0.12.8';url=runtime['url'].split('/?')[0]
 else:
  http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1080});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url+'/?project=undo-test');wait(page,'window.clothroom',180);page.wait_for_timeout(1200)
   assert page.locator('#global-undo').is_disabled(),'Background previews created an undo entry'
   for width in [1920,1440,1024]:
    page.set_viewport_size({'width':width,'height':1080});page.wait_for_timeout(150)
    bounds=page.evaluate("""()=>{const box=s=>document.querySelector(s).getBoundingClientRect(),title=box('.project-name'),undo=box('#global-undo'),brand=box('.brand'),actions=box('.header-actions');return {center:title.x+title.width/2,centerPane:box('.studio').left+box('.studio').width/2,undoRight:undo.right,brandRight:brand.right,undoLeft:undo.left,titleRight:title.right,actionsLeft:actions.left,titleTop:title.top,actionsBottom:actions.bottom};}""")
    assert abs(bounds['center']-bounds['centerPane'])<2,bounds
    assert bounds['undoLeft']>=bounds['brandRight'],bounds
    assert bounds['titleTop']>=bounds['actionsBottom'] or bounds['undoRight']<bounds['center'] and bounds['titleRight']<bounds['actionsLeft'],bounds
   page.set_viewport_size({'width':1920,'height':1080});page.locator('#open-project').click();page.locator('#project-name').fill('Changed pack');page.locator('#open-dialog [data-close]').click();page.locator('#global-undo').click();wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.locator('#project-name').input_value()=='My first pack'
   page.locator('#project-name').blur();page.keyboard.press('Control+y');wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.locator('#project-name').input_value()=='Changed pack'
   page.locator('#global-undo').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
   page.locator('[data-tab=item]').click();page.locator('#settings-piece').evaluate('(e)=>e.open=true');page.locator('#item-name').fill('Renamed shirt');page.wait_for_timeout(300);page.locator('#global-undo').click();wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.evaluate('clothroom.project.items[0].name')=='Original shirt'
   page.locator('[data-remove=shirt]').click();assert page.evaluate('clothroom.project.items.length')==0;page.locator('#global-undo').click();wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.evaluate('clothroom.project.items[0].id')=='shirt'
   page.locator('#tattoo-studio').evaluate('(e)=>e.click()');page.locator('#tattoo-right').click();assert page.evaluate('clothroom.project.tattoos[0].rotation')==90;page.locator('#global-undo').click();wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.evaluate('clothroom.project.tattoos[0].rotation')==0
   page.locator('[data-favourite=shirt]').click();assert page.locator('#global-undo').is_enabled()
   page.locator('header').screenshot(path=str(ART/'header-universal-undo.png'))
   page.locator('#open-project').click();page.locator('#new-project').click();wait(page,"document.getElementById('loading-overlay').hidden",180);page.locator('#add-dialog [data-close]').click();page.wait_for_timeout(350);assert page.locator('#global-undo').is_disabled(),'Undo crossed the project boundary'
   assert not errors,errors;browser.close();print('PASS centered responsive header, global rename/delete/artwork undo, redo, cache exclusion and project isolation',flush=True)
 finally:
  if http:http.shutdown();http.server_close()
  if process:
   if process.poll()is None:
    try:
     with urllib.request.urlopen(url+'/api/session',timeout=5)as response:session=json.load(response)
     assert Path(session['storage']).resolve()==server.DATA.resolve()and session['version']=='0.12.8'
     request=urllib.request.Request(url+'/api/shutdown',data=b'{}',headers={'Content-Type':'application/json','X-Clothroom-Token':session['token']},method='POST');urllib.request.urlopen(request,timeout=5).close()
    except urllib.error.URLError:pass
   process.wait(timeout=30)

