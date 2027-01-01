"""Exercise actual native original/fixed proposals, apply, batch repair and undo."""
from pathlib import Path
import copy,json,os,sys,tempfile,threading,xml.etree.ElementTree as ET,io,subprocess,time,urllib.request
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server,native_assets as native
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
from PIL import Image
with tempfile.TemporaryDirectory(prefix='repair-review-',dir=ROOT/'build')as tmp:
 data=Path(tmp);server.DATA=data;server.ASSETS=data/'assets';server.PROJECTS=data/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();fixture=data/'fixture';fixture.mkdir()
 source=next((native.DEFAULTS/'male').glob('jbib_000_*.ydd'));native.bridge('decode',source,fixture);xml=fixture/(source.name+'.xml');tree=ET.parse(xml)
 for drawable in tree.getroot().findall('Item'):
  for level in ('DrawableModelsMedium','DrawableModelsLow'):
   node=drawable.find(level)
   if node is not None:drawable.remove(node)
 tree.write(xml,encoding='utf-8',xml_declaration=True);native.bridge('encode',xml,fixture/'compiled')
 model=server.store_asset_file('mp_m_freemode_01^jbib_000_u.ydd',fixture/'compiled'/source.name)
 texture_source=next((native.DEFAULTS/'male').glob('jbib_diff_000_a_*.ytd'));texture=server.store_asset_file('mp_m_freemode_01^'+texture_source.name,texture_source)
 image=io.BytesIO();Image.new('RGBA',(4096,32),(140,45,80,255)).save(image,'PNG');replacement=server.store_asset('wide-replacement.png',image.getvalue())
 base={'id':'repair-one','name':'Repair example one','model':model['id'],'nativeSource':model['id'],'sourceName':model['name'],'sourceResource':None,'gender':'male','component':'jbib','slot':'tops','visible':False,'bound':True,'colour':'#ffffff','fit':{'position':[0,0,0],'rotation':[0,0,0],'scale':[1,1,1]},'nativeTextureSource':texture['id'],'texture':replacement['id']}
 second={**copy.deepcopy(base),'id':'repair-two','name':'Repair example two'};second.pop('texture')
 project={'format':'clothroom/1','id':'repair-test','name':'Repair review','gender':'male','assets':[model,texture,replacement],'items':[base,second]};(server.PROJECTS/'repair-test.json').write_text(json.dumps(project))
 packaged=bool(os.environ.get('KCT_TEST_PACKAGED'));process=None;http=None
 if packaged:
  process=subprocess.Popen([str(Path(os.environ.get('KCT_TEST_DIST',ROOT/'dist/KesslurClothTool-v0.13.30'))/'KesslurClothTool.exe'),'--no-browser','--workspace',str(data),'--port','0'],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  for attempt in range(300):
   if(data/'runtime.json').is_file():break
   if process.poll()is not None:raise RuntimeError('Packaged server exited early')
   time.sleep(.1)
  runtime=json.loads((data/'runtime.json').read_text());assert runtime['version']==(ROOT/'VERSION').read_text(encoding='ascii').strip();url=runtime['url'].split('/?')[0]
 else:
  http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1200});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:print('BROWSER',m.text,flush=True)if m.type=='error'else None);page.goto(url+'/?project=repair-test');wait(page,'window.clothroom',180)
   page.locator('#export-project').click();wait(page,"document.getElementById('loading-overlay').hidden",180);page.locator('#export-deep-check').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
   page.get_by_text('Missing 2 detail levels',exact=False).first.wait_for()
   page.locator('#export-review-issues button').first.click();wait(page,"document.getElementById('loading-overlay').hidden",240)
   assert page.locator('#export-dialog').evaluate('(e)=>e.open')
   assert page.locator('#repair-original-view canvas').count()==1 and page.locator('#repair-fixed-view canvas').count()==1
   assert page.locator('#repair-apply').is_enabled(),page.locator('#repair-result').inner_text()
   assert page.evaluate("clothroom.project.items[0].nativeSource")==model['id'],'Proposal mutated the pack'
   assert '4096×32'in page.locator('#repair-original-stats').inner_text()
   assert '2048×16'in page.locator('#repair-fixed-stats').inner_text()
   reviewed=page.locator('#repair-name').inner_text();reviewed_id=page.evaluate('name=>clothroom.project.items.find(i=>i.name===name).id',reviewed)
   page.screenshot(path=str(ART/'export-repair-comparison.png'))
   page.locator('#repair-apply').click();wait(page,"document.getElementById('loading-overlay').hidden",240)
   assert page.evaluate('id=>clothroom.project.items.find(i=>i.id===id).nativeSource',reviewed_id)!=model['id'],page.locator('#repair-result').inner_text()
   assert page.locator('#export-dialog').evaluate('(e)=>e.open')
   page.locator('#repair-apply-all').click();wait(page,"document.getElementById('loading-overlay').hidden",240)
   assert page.evaluate("clothroom.project.items.every(i=>i.nativeSource!=="+json.dumps(model['id'])+")")
   assert page.locator('#export-repair-summary').is_visible()
   assert 'Missing 2 detail levels'not in page.locator('#export-review-issues').inner_text()
   assert 'replacement texture exceeds' not in page.locator('#export-review-issues').inner_text()
   page.locator('#export-fix-undo').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
   assert page.evaluate("clothroom.project.items.every(i=>i.nativeSource==="+json.dumps(model['id'])+")")
   assert page.evaluate("clothroom.project.items.find(i=>i.id==='repair-one').texture")==replacement['id']
   # Batch repair keeps missing assets visible and continues with other garments.
   missing_asset=server.store_asset('mp_m_freemode_01^jbib_999_u.ydd',b'placeholder source that will go missing')
   page.evaluate("""asset=>{const p=clothroom.project,base=structuredClone(p.items[0]);p.assets.push(asset);p.items.push({...base,id:'missing-source',name:'Missing source example',model:asset.id,nativeSource:asset.id,sourceName:asset.name,sourceResource:null,visible:false});}""",missing_asset)
   page.evaluate('clothroom.save()');server.asset_path(missing_asset['id']).unlink()
   page.locator('[data-issue-group="textures"]').click()
   page.locator('#export-fix-all').click();wait(page,"document.getElementById('loading-overlay').hidden",240)
   assert page.evaluate("clothroom.project.items.filter(i=>i.id!=='missing-source').every(i=>i.nativeSource!=="+json.dumps(model['id'])+")")
   assert page.evaluate("clothroom.project.items.some(i=>i.id==='missing-source')")
   page.locator('[data-issue-group="files"]').click()
   assert 'missing' in page.locator('#export-review-issues').inner_text().lower()
   assert 'Missing source example' in page.locator('#export-repair-details').text_content()
   assert not errors,errors
   print('PASS original/fixed native previews, combined LOD/texture repair, no proposal mutation, Apply, Apply All, recheck and pack undo',flush=True);browser.close()
 finally:
  if http:http.shutdown();http.server_close()
  if process:
   if process.poll()is None:
    try:
     with urllib.request.urlopen(url+'/api/session',timeout=5)as response:session=json.load(response)
     assert Path(session['storage']).resolve()==data.resolve()and session['version']==(ROOT/'VERSION').read_text(encoding='ascii').strip()
     request=urllib.request.Request(url+'/api/shutdown',data=b'{}',headers={'Content-Type':'application/json','X-Clothroom-Token':session['token']},method='POST')
     urllib.request.urlopen(request,timeout=5).close()
    except urllib.error.URLError:pass
   process.wait(timeout=30)

