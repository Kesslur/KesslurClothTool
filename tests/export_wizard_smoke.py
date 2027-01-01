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
  process=subprocess.Popen([str(Path(os.environ.get('KCT_TEST_DIST',ROOT/'dist/Clothroom-v0.7'))/'KesslurClothTool.exe'),'--no-browser','--workspace',str(data),'--port','0'],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  for attempt in range(300):
   if(data/'runtime.json').is_file():break
   if process.poll()is not None:raise RuntimeError('Packaged server exited early')
   time.sleep(.1)
  runtime=json.loads((data/'runtime.json').read_text());assert runtime['version']==(ROOT/'VERSION').read_text(encoding='ascii').strip();url=runtime['url'].split('/?')[0]
 else:
  http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1200});errors=[];page.on('pageerror',lambda e:errors.append(e.stack));page.on('console',lambda m:print('BROWSER',m.text,flush=True)if m.type=='error'else None);page.goto(url+'/?project=repair-test');wait(page,'window.clothroom',180)
   print('STARTUP ERRORS',errors,flush=True)
   viewer=page.locator('#viewport > canvas')
   viewer.focus()
   viewer.press('ArrowLeft')
   assert page.locator('.keyboard-preview-hint').is_visible()
   viewer.hover()
   assert page.locator('.view-hints').is_visible()
   assert page.locator('.keyboard-preview-hint').is_hidden()
   for width in (1920,1440,1024):
    page.set_viewport_size({'width':width,'height':1200});page.wait_for_timeout(100)
    bounds=page.evaluate("""()=>{const b=s=>{const r=document.querySelector(s).getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,center:r.left+r.width/2}};return {bar:b('.studio-bar'),motion:b('.studio-bar>.motion-tabs'),play:b('.studio-bar>.playback-controls'),view:b('.studio-bar>.view-actions')}}""")
    assert abs(bounds['motion']['center']-bounds['bar']['center'])<2,bounds
    assert 3<=bounds['play']['left']-bounds['bar']['left']<=14,bounds
    assert 3<=bounds['bar']['right']-bounds['view']['right']<=14,bounds
    if bounds['motion']['bottom']>bounds['play']['top']:assert bounds['play']['right']<=bounds['motion']['left']and bounds['motion']['right']<=bounds['view']['left'],bounds
   page.set_viewport_size({'width':1920,'height':1200})
   # Identical texture contents must still export using distinct selected slot names.
   page.evaluate("()=>{const a=clothroom.project.assets.find(a=>a.name.endsWith('.ytd'));clothroom.project.assets.push({...a,name:a.name.replace('_a_','_b_')});}")
   page.locator('#search').fill('Repair example one');page.locator('[data-item=repair-one] .item-copy').click();wait(page,"document.getElementById('loading-overlay').hidden",120)
   page.evaluate("window.retainedTile=document.querySelector('[data-item=repair-one]')")
   equip=page.locator('[data-item=repair-one] [data-visibility]')
   equip.click();wait(page,"clothroom.room.items.get('repair-one')?.visible&&document.getElementById('loading-overlay').hidden",120)
   assert page.evaluate("document.querySelector('[data-item=repair-one]')===window.retainedTile")
   equip.click();wait(page,"!clothroom.room.items.get('repair-one')?.visible",120)
   assert page.evaluate("document.querySelector('[data-item=repair-one]')===window.retainedTile")
   page.locator('[data-tab=item]').click();names=[]
   rows=page.locator('.texture-variation-row')
   assert rows.count()==2 and page.locator('#texture-variation').is_hidden()
   assert 'jbib_diff_000_a_' in rows.first.locator('.texture-row-name').inner_text()
   assert rows.first.locator('.texture-row-size').inner_text()
   wait(page,"document.querySelector('.texture-row-preview img')?.naturalWidth > 0",60)
   page.locator('#settings-textures > summary').click()
   for slot in [0,1]:
    page.locator('.texture-variation-row').nth(slot).click();wait(page,"document.getElementById('loading-overlay').hidden",120)
    assert rows.nth(slot).get_attribute('aria-pressed')=='true'
    wait(page,"document.querySelector('#texture-preview img')?.naturalWidth > 0",60)
    with page.expect_download()as downloaded:page.locator('#export-texture').click()
    names.append(downloaded.value.suggested_filename)
   assert names[0].endswith('-A-01.png')and names[1].endswith('-B-02.png'),names
   page.locator('#search').fill('')
   page.route('**/api/pack-review',lambda route:route.fulfill(status=500,json={'error':'Simulated review failure'}))
   page.locator('#export-project').click()
   retry=page.get_by_role('button',name='Retry pack check')
   retry.wait_for()
   assert 'Simulated review failure' in page.locator('#export-review-issues').inner_text()
   assert page.locator('#export-next').is_hidden() and page.locator('#export-skip').is_hidden()
   page.unroute('**/api/pack-review')
   page.evaluate("""()=>{
    window.inspectionRequests={active:0,peak:0,total:0};
    const original=window.fetch;
    window.fetch=async function(input,...args){
     if(!String(input).endsWith('/pack-review-model'))return original.call(this,input,...args);
     const stats=window.inspectionRequests;
     stats.total++;stats.peak=Math.max(stats.peak,++stats.active);
     try{return await original.call(this,input,...args);}finally{stats.active--;}
    };
   }""")
   retry.click();wait(page,"document.getElementById('loading-overlay').hidden",180)
   assert page.evaluate('window.inspectionRequests.peak')==2
   page.locator('#export-deep-check').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
   assert page.evaluate('window.inspectionRequests.total')==2,'Recheck requested already cached models'
   assert 'Missing 2 detail levels' in page.locator('#export-review-issues').inner_text()
   assert '2 items with automatic fixes' in page.locator('#export-fix-counts').inner_text()
   card=page.locator('[data-repair-item=repair-one]')
   details=card.locator('.issue-details')
   assert details.is_hidden()
   assert card.locator('.issue-actions button').all_text_contents()==['Review & fix','Ignore','More details']
   card.get_by_role('button',name='More details').click()
   assert details.is_visible() and details.locator('p').count()>1
   card.get_by_role('button',name='Fewer details').click()
   assert details.is_hidden()
   assert page.locator('#export-final').is_hidden()
   assert page.locator('#download-fivem').is_hidden()
   assert page.locator('#export-review-issues .export-issue-card img').count()==2
   page.locator('#export-review-issues .export-issue-card img').first.wait_for(state='visible',timeout=60000)
   wait(page,"document.querySelector('#export-review-issues .export-issue-card img')?.naturalWidth===320",60)
   assert page.locator('#export-review-issues .export-issue-card img').first.evaluate('(image)=>image.naturalHeight')==384
   page.screenshot(path=str(ART/'export-wizard-review.png'))
   page.locator('#export-review-issues .issue-actions button').filter(has_text='Ignore').first.click()
   assert 'ignored'in page.locator('#export-review-status').inner_text()
   page.locator('[data-issue-group=ignored]').click();assert page.locator('#export-review-issues').inner_text().count('Repair example one')==1
   page.locator('#export-review-issues button').filter(has_text='Restore issue').click();page.locator('[data-issue-group=all]').click()
   page.locator('#export-skip').click();wait(page,"!document.getElementById('export-final').hidden",60)
   assert page.locator('#export-game-version').is_visible()
   assert page.locator('#export-advanced').evaluate('(e)=>!e.open')
   assert page.locator('#download-fivem').is_disabled()
   hint=page.locator('#export-final-actions #export-blocking-summary')
   assert 'Choose a FiveM game version' in hint.inner_text()
   assert page.locator('#export-dialog').bounding_box()['height']<750,page.locator('#export-dialog').bounding_box()
   page.set_viewport_size({'width':850,'height':600})
   assert page.locator('#download-fivem').is_visible()
   assert page.locator('#export-dialog').bounding_box()['height']<=600
   page.set_viewport_size({'width':1920,'height':1200})
   page.locator('#export-game-version').select_option('legacy-3889');assert page.locator('#build-drawables').input_value()=='128';assert page.locator('#build-size').input_value()=='512'
   page.screenshot(path=str(ART/'export-wizard-final.png'))
   page.locator('#export-game-version').select_option('legacy-1604');assert page.locator('#build-size').input_value()=='256'
   page.locator('[data-export-format=zip]').click();assert page.locator('#export-target').is_hidden();assert page.locator('#download-project').is_visible();assert hint.is_hidden()
   page.locator('[data-export-format=fivem]').click();page.locator('#export-game-version').select_option('legacy-3889')
   page.locator('#export-back').click();page.locator('#export-review-issues button').filter(has_text='Review & fix').first.click();wait(page,"document.getElementById('loading-overlay').hidden",240)
   assert page.locator('#export-dialog').evaluate('(e)=>e.open')
   assert page.locator('#repair-original-view canvas').count()==1 and page.locator('#repair-fixed-view canvas').count()==1
   for side in ('original','fixed'):
    preview=Image.open(io.BytesIO(page.locator(f'#repair-{side}-view canvas').screenshot())).convert('RGB')
    red,green,blue=preview.getpixel((20,20))
    assert red<green<blue<180,(side,(red,green,blue))
   back=page.locator('#repair-back')
   assert back.is_visible() and page.locator('#export-dialog > .dialog-close').is_hidden()
   assert page.locator('.repair-options').evaluate('(node)=>!node.open')
   top=back.bounding_box()['y']
   page.locator('.export-scroll').evaluate('(node)=>node.scrollTop=node.scrollHeight')
   assert back.bounding_box()['y']==top
   back.click()
   assert page.locator('#export-dialog').evaluate('(node)=>node.open')
   assert page.locator('#guided-export').is_visible()
   page.locator('#export-review-issues button').filter(has_text='Review & fix').first.click();wait(page,"document.getElementById('loading-overlay').hidden",240)
   assert page.locator('#repair-apply').is_enabled(),page.locator('#repair-result').inner_text()
   assert page.evaluate("clothroom.project.items[0].nativeSource")==model['id'],'Proposal mutated the pack'
   assert '4096×32'in page.locator('#repair-original-stats').inner_text()
   # 4096x32 must shrink to 2048x16, retaining its original 128:1 aspect.
   assert '2048×16'in page.locator('#repair-fixed-stats').inner_text()
   reviewed=page.locator('#repair-name').inner_text();reviewed_id=page.evaluate('name=>clothroom.project.items.find(i=>i.name===name).id',reviewed)
   page.screenshot(path=str(ART/'export-repair-comparison.png'))
   page.locator('#repair-apply').click();wait(page,"document.getElementById('loading-overlay').hidden",240)
   assert page.evaluate('id=>clothroom.project.items.find(i=>i.id===id).nativeSource',reviewed_id)!=model['id'],page.locator('#repair-result').inner_text()
   remaining=page.locator('[data-repair-item="'+reviewed_id+'"]').inner_text()if page.locator('[data-repair-item="'+reviewed_id+'"]').count()else '';assert 'Missing medium and low detail'not in remaining,'Resolved LOD finding stayed in issue cards'
   assert page.locator('#export-dialog').evaluate('(e)=>e.open')
   before_cancel=page.evaluate('clothroom.project.items.map(item=>item.nativeSource)')
   held_repairs=[]
   def hold_repair(route):held_repairs.append(route)
   page.route('**/api/native-tool',hold_repair)
   page.locator('#repair-apply-all').click()
   for attempt in range(100):
    if held_repairs:break
    page.wait_for_timeout(50)
   assert held_repairs,'Batch never started a native repair'
   cancel=page.locator('#export-dialog .progress-action')
   assert page.locator('#guided-export').is_visible()
   cancel.click()
   assert cancel.is_disabled() and 'Canceling' in cancel.inner_text()
   for route in held_repairs:route.continue_()
   page.unroute('**/api/native-tool',hold_repair)
   wait(page,"document.getElementById('loading-overlay').hidden",240)
   assert page.evaluate('clothroom.project.items.map(item=>item.nativeSource)')==before_cancel
   assert page.locator('#export-dialog').evaluate('(node)=>node.open')
   page.locator('[data-issue-group=geometry]').click()
   geometry_tab=page.locator('[data-issue-group=geometry]')
   previous_count=int(geometry_tab.inner_text().split('(')[-1].rstrip(')'))
   held_final=[]
   def hold_final_review(route):
    payload=route.request.post_data_json
    if all(i['nativeSource']!=model['id'] for i in payload['project']['items']):held_final.append(route)
    else:route.continue_()
   page.route('**/api/pack-review',hold_final_review)
   page.locator('#export-fix-safe').click()
   wait(page,f"parseInt(document.querySelector('[data-issue-group=geometry]').textContent.split('(').at(-1)) < {previous_count}",240)
   assert page.evaluate('clothroom.project.items.map(item=>item.nativeSource)')==before_cancel
   assert 'Missing 2 detail levels' not in page.locator('#export-review-issues').inner_text()
   for attempt in range(100):
    if held_final:break
    page.wait_for_timeout(50)
   assert held_final,'Batch finished without a final pack recheck'
   for route in held_final:route.continue_()
   page.unroute('**/api/pack-review',hold_final_review)
   wait(page,"document.getElementById('loading-overlay').hidden",240)
   assert page.evaluate("clothroom.project.items.every(i=>i.nativeSource!=="+json.dumps(model['id'])+")")
   assert page.locator('#export-repair-summary').is_visible()
   assert 'Missing medium and low detail'not in page.locator('#export-review-issues').inner_text()
   # Protected authored normal/specular maps can legitimately retain a mip
   # finding. Verify every remaining embedded defect belongs to a protected
   # role rather than hiding unresolved findings after Apply All.
   for item in page.evaluate('clothroom.project.items'):
    check=data/('verified-'+item['id']);check.mkdir();encoded=check/'model.ydd';encoded.write_bytes(server.asset_path(item['nativeSource']).read_bytes());native.bridge('decode',encoded,check)
    decoded=next(check.glob('*.ydd.xml'))
    for tex in ET.parse(decoded).getroot().findall('.//TextureDictionary/Item'):
     width=native.integer(tex,'Width');height=native.integer(tex,'Height');mips=native.integer(tex,'MipLevels')
     if max(width,height)>2048 or 0<mips<max(width,height).bit_length():
      name=tex.findtext('Name','').lower()
      assert tex.findtext('Usage')!='DIFFUSE'or any(t in name for t in ('pall','palette','lookup','lut','blend','mask','normal','spec'))
   assert page.locator('#export-review-issues').inner_text().count('Texture size or mipmaps need fixing')<=2
   page.locator('#export-fix-undo').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
   assert page.evaluate("clothroom.project.items.every(i=>i.nativeSource==="+json.dumps(model['id'])+")")
   assert page.evaluate("clothroom.project.items.find(i=>i.id==='repair-one').texture")==replacement['id']
   page.locator('#export-next:visible, #export-skip:visible').click();wait(page,"!document.getElementById('export-final').hidden",60)
   page.locator('#export-game-version').select_option('legacy-3889')
   with page.expect_download()as exported:page.locator('#download-fivem').click()
   exported.value.save_as(str(ART/'wizard-fivem-export.zip'));wait(page,"document.getElementById('loading-overlay').hidden",180)
   import zipfile
   with zipfile.ZipFile(ART/'wizard-fivem-export.zip')as pack:
    assert '3889'in pack.read('target-game-build.txt').decode()
    dictionaries=[Path(name).name for name in pack.namelist()if name.endswith('.ytd')]
    assert any('_diff_000_a_'in name for name in dictionaries)and any('_diff_000_b_'in name for name in dictionaries),dictionaries
   page.locator('#export-finished').wait_for(state='visible');assert 'server.cfg' in page.locator('#finished-instructions').inner_text();page.locator('#export-finished>.dialog-close').click()
   page.locator('#export-back').click()
   page.locator('[data-issue-group=all]').click()
   # Batch repair keeps missing assets visible and continues with other garments.
   missing_asset=server.store_asset('mp_m_freemode_01^jbib_999_u.ydd',b'placeholder source that will go missing')
   page.evaluate("""asset=>{const p=clothroom.project,base=structuredClone(p.items[0]);p.assets.push(asset);p.items.push({...base,id:'missing-source',name:'Missing source example',model:asset.id,nativeSource:asset.id,sourceName:asset.name,sourceResource:null,visible:false});}""",missing_asset)
   page.evaluate('clothroom.save()');server.asset_path(missing_asset['id']).unlink()
   page.evaluate("""()=>{
    window.repairRequests={active:0,peak:0};
    const original=window.fetch;
    window.fetch=async function(input,...args){
     if(!String(input).endsWith('/native-tool'))return original.call(this,input,...args);
     const stats=window.repairRequests;
     stats.peak=Math.max(stats.peak,++stats.active);
     try{return await original.call(this,input,...args);}finally{stats.active--;}
    };
   }""")
   page.evaluate("""()=>{const fetchOriginal=window.fetch;window.fetch=async function(input,...args){if(String(input).endsWith('/pack-review-model')&&!window.releaseInspection)await new Promise(resolve=>{window.releaseInspection=resolve});return fetchOriginal.call(this,input,...args);};}""")
   page.locator('#export-deep-check').click();wait(page,"typeof window.releaseInspection==='function'",60)
   fix_button=page.locator('#export-fix-safe')
   fix_button.click()
   assert fix_button.is_disabled() and 'queued' in fix_button.inner_text().lower()
   assert page.evaluate("clothroom.project.items[0].nativeSource")==model['id']
   page.evaluate('window.releaseInspection()')
   wait(page,"clothroom.project.items.filter(i=>i.id!=='missing-source').every(i=>i.nativeSource!=="+json.dumps(model['id'])+")",240)
   wait(page,"document.getElementById('loading-overlay').hidden",240)
   assert page.evaluate('window.repairRequests.peak')>=2
   assert page.evaluate("clothroom.project.items.filter(i=>i.id!=='missing-source').every(i=>i.nativeSource!=="+json.dumps(model['id'])+")")
   assert page.evaluate("clothroom.project.items.some(i=>i.id==='missing-source')")
   assert 'local file is missing'in page.locator('#export-review-issues').inner_text(),{'issues':page.locator('#export-review-issues').inner_text(),'status':page.locator('#export-review-status').inner_text(),'summary':page.locator('#export-repair-summary').inner_text(),'error':page.locator('#repair-result').inner_text()}
   assert 'Missing source example'in page.locator('#export-repair-summary').inner_text()
   page.locator('#export-fix-undo').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
   page.locator('[data-issue-group=all]').click();page.locator('[data-repair-item=repair-one] button').filter(has_text='Ignore').click();page.locator('#export-fix-safe').click();wait(page,"document.getElementById('loading-overlay').hidden",240)
   assert page.evaluate("clothroom.project.items.find(i=>i.id==='repair-one').nativeSource")==model['id'],'Apply All modified an ignored item'
   assert page.evaluate("clothroom.project.items.find(i=>i.id==='repair-two').nativeSource")!=model['id']
   assert page.locator('[data-repair-item=repair-one]').count()==0
   page.locator('#export-dialog > .dialog-close').click()
   held=[];page.route('**/api/pack-review-model',lambda route:held.append(route))
   page.locator('#export-project').click()
   for attempt in range(100):
    if held:break
    page.wait_for_timeout(50)
   assert held,'Auto inspection did not start'
   page.locator('#export-skip').click();wait(page,"!document.getElementById('export-final').hidden&&document.getElementById('loading-overlay').hidden",10)
   for route in held:
    try:route.abort()
    except Exception:pass
   page.unroute('**/api/pack-review-model')
   page.locator('#export-dialog > .dialog-close').click()
   page.locator('[data-tab=character]').click()
   imported_pack=fixture/'toolbar-import.zip'
   other_pack=fixture/'second-import.zip'
   imported_name='mp_m_freemode_01^jbib_018_u.ydd'
   other_name='mp_m_freemode_01^jbib_019_u.ydd'
   with zipfile.ZipFile(imported_pack,'w',zipfile.ZIP_DEFLATED)as pack:pack.write(source,imported_name)
   with zipfile.ZipFile(other_pack,'w',zipfile.ZIP_DEFLATED)as pack:pack.write(source,other_name)
   held_imports=[]
   def hold_import(route):
    if held_imports:route.continue_()
    else:held_imports.append(route)
   page.route('**/api/import-archive',hold_import)
   page.locator('#add-button').click()
   with page.expect_file_chooser()as chooser:page.locator('#import-archive').click()
   chooser.value.set_files([str(imported_pack),str(other_pack)])
   for attempt in range(100):
    if held_imports:break
    page.wait_for_timeout(100)
   assert held_imports and page.locator('#import-progress').is_visible()
   male_ped=page.evaluate('clothroom.room.characterAssetID')
   page.evaluate('()=>{clothroom.project.bodyParts.female.head=-999;}')
   for gender in ('female','male'):
    page.locator('[data-gender='+gender+']').click()
    wait(page,"document.getElementById('ped-label').textContent.includes("+json.dumps(gender.capitalize()+" freemode")+")",60)
    assert page.locator('#import-progress').is_visible()
    ped=page.evaluate('()=>({id:clothroom.room.characterAssetID,gender:clothroom.room.defaultPedGender})')
    assert ped['gender']==gender and (ped['id']==male_ped)==(gender=='male'),ped
   page.locator('[data-motion=walk]').click()
   wait(page,"document.querySelector('[data-motion=walk]').classList.contains('selected')",60)
   assert page.locator('#import-progress').is_visible()
   page.locator('[data-motion=arms]').click()
   assert page.locator('[data-motion=arms]').evaluate("button=>button.classList.contains('selected')")
   page.locator('#camera-tools > summary').click()
   assert page.locator('#camera-tools').evaluate('(node)=>node.open')
   page.locator('[data-camera-view=left]').click()
   page.locator('#play-pause').click()
   held_imports[0].continue_()
   page.unroute('**/api/import-archive',hold_import)
   wait(page,'clothroom.project.items.some(item=>item.sourceName==='+json.dumps(imported_name)+')&&!document.getElementById("import-progress")',90)
   assert page.evaluate('name=>clothroom.project.items.some(item=>item.sourceName===name)',other_name)
   if page.locator('#import-review').is_visible():page.locator('#import-review-done').click()
   models=[]
   for index in (1,2):
    model_file=fixture/f'loose-{index}.obj'
    model_file.write_text(f'v 0 0 0\nv {index} 0 0\nv 0 1 0\nf 1 2 3\n')
    models.append(str(model_file))
   page.locator('#add-button').click()
   with page.expect_file_chooser()as chooser:page.locator('#import-model').click()
   chooser.value.set_files(models)
   wait(page,"clothroom.project.items.filter(item=>item.sourceName?.startsWith('loose-')).length===2",60)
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

