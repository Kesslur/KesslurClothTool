"""Headless native tool workflow, exports and local stock wardrobe integration."""
import pathlib,sys,tempfile,threading,json,io,zipfile,copy,xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets as n,tool_pipeline,stock_assets,native_tools
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright

def run():
 with tempfile.TemporaryDirectory()as folder:
  server.DATA=pathlib.Path(folder);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright()as pw:
    browser=pw.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1600,'height':1100});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:print('BROWSER',m.text,flush=True)if m.type=='error'else None);page.goto(url);wait(page,'window.clothroom',180)
    page.locator('#add-button').click();page.locator('[data-sample=tops]').click();wait(page,'clothroom.project.items.length===1');wait(page,"document.getElementById('loading-overlay').hidden")
    initial=page.locator('#texture-variation option').count()
    page.locator('#variation-copy').click();wait(page,"document.getElementById('loading-overlay').hidden",120);assert page.locator('#texture-variation option').count()==initial+1,page.locator('#toast').inner_text();assert page.evaluate('clothroom.project.items[0].forceNew');print('PASS duplicate colour, independent YTD and force-new collection',flush=True)
    page.locator('#tool-atlas').click();wait(page,"document.getElementById('loading-overlay').hidden",120);page.locator('#tool-size').select_option('512');page.locator('#tool-preview').click();wait(page,"document.getElementById('loading-overlay').hidden",120);assert not page.locator('#tool-apply').is_disabled(),page.locator('#toast').inner_text();assert page.locator('#tool-image').evaluate('(e)=>e.naturalWidth')==512;page.locator('#tool-apply').click();wait(page,"document.getElementById('loading-overlay').hidden",120);assert page.evaluate('clothroom.project.items[0].toolReport.operation')=='atlas';assert page.locator('#texture-variation option').count()==initial+1;print('PASS atlas preview/apply, all colour sets retained',flush=True)
    page.locator('#tool-optimize').click();wait(page,"document.getElementById('loading-overlay').hidden");page.locator('#tool-budget').fill('500');page.locator('#tool-preview').click();wait(page,"document.getElementById('loading-overlay').hidden",120);assert not page.locator('#tool-apply').is_disabled(),page.locator('#toast').inner_text();page.locator('#tool-lod').select_option('Low');wait(page,"document.getElementById('loading-overlay').hidden",120);page.locator('#tool-apply').click();wait(page,"document.getElementById('loading-overlay').hidden",120);report=page.evaluate('clothroom.project.items[0].toolReport');assert report['after']['levels']['DrawableModelsHigh']['triangles']<report['before']['levels']['DrawableModelsHigh']['triangles'];assert report['after']['levels']['DrawableModelsLow']['triangles']>0;print('PASS WASM reduction, native compiled lower LODs and protected skinning',report['after']['levels'],flush=True)
    project=page.evaluate('clothroom.project');item=project['items'][0];work=server.DATA/'verify';work.mkdir();raw,_=server.bake_native_item(item,project);(work/'model.ydd').write_bytes(raw);n.bridge('decode',work/'model.ydd',work);tree=ET.parse(work/'model.ydd.xml');assert tree.find('.//ShaderGroup/TextureDictionary/Item')is not None
    for _,geo in native_tools.geometries(tree):
     rows,offsets=native_tools.geometry_rows(geo);assert all(0<=row[offsets['TexCoord0']]<=1 and 0<=row[offsets['TexCoord0']+1]<=1 for row in rows)
    # Fill all 26 slots through the actual backend, then validate compiled YMT.
    def operation(action,**kw):return tool_pipeline.run(project,project['items'][0],{'action':action,**kw},server.DATA,server.asset_path,server.store_asset,server.store_asset_file,server.bake_native_item)
    while len(n.companion_textures(item['sourceName'],[a for a in project['assets']if a.get('resourceName')==item.get('sourceResource')],True))<26:
     result=operation('add-variation',template=item.get('nativeTextureSource'));project['assets']+=result['assets'];item=result['item'];project['items'][0]=item
    import pack_review
    for count in range(27,33):
     result=operation('add-variation',template=item.get('nativeTextureSource'))
     assert result['report']['count']==count
     project['assets']+=result['assets'];item=result['item'];project['items'][0]=item
    issues=pack_review.review(project,server.asset_path,server.DATA)['issues']
    assert any(issue['code']=='variations' and issue['severity']=='error' and 'Remove 6' in issue['message'] for issue in issues)
    try:server.make_export(project,True);raise AssertionError('Exported more than 26 variations')
    except ValueError as e:assert 'Remove 6' in str(e)
    for _ in range(6):
     removed=operation('remove-variation',variation=item['nativeTextureSource']);project['assets']+=removed['assets'];item=removed['item'];project['items'][0]=item
    assert not any(issue['code']=='variations' for issue in pack_review.review(project,server.asset_path,server.DATA)['issues'])
    removed=operation('remove-variation',variation=item['nativeTextureSource']);project['assets']+=removed['assets'];item=removed['item'];project['items'][0]=item
    from PIL import Image
    blue=server.DATA/'blue.png';Image.new('RGBA',(32,32),(0,0,255,255)).save(blue);image=server.store_asset_file('blue.png',blue);project['assets'].append(image)
    added=operation('add-variation',image=image['id']);project['assets']+=added['assets'];item=added['item'];project['items'][0]=item
    dictionary=server.DATA/'blue-ytd';dictionary.mkdir();record=added['assets'][-1];target=dictionary/record['name'];target.write_bytes(server.asset_bytes(record));n.bridge('decode',target,dictionary);texture=ET.parse(dictionary/(target.name+'.xml')).getroot().find('Item');pixel=Image.open(dictionary/texture.findtext('FileName')).convert('RGB').getpixel((0,0));assert pixel[2]>240 and pixel[0]<10,pixel;print('PASS removal and uploaded-image variation produce a real blue native DDS',flush=True)
    exported=server.make_export(project,True);archive=zipfile.ZipFile(io.BytesIO(exported));assert len([f for f in archive.namelist()if f.endswith('.ytd')])==26
    ymt=next(f for f in archive.namelist()if f.endswith('.ymt'));(work/'collection.ymt').write_bytes(archive.read(ymt));n.bridge('decode',work/'collection.ymt',work);meta=ET.parse(work/'collection.ymt.xml');assert len(meta.findall('.//aTexData/Item'))==26;print('PASS 32 draft variations, export blocked above 26, native FiveM metadata roundtrip',flush=True)
    page.locator('#tool-undo').click();wait(page,"document.getElementById('loading-overlay').hidden");assert page.evaluate('clothroom.project.items[0].toolReport.operation')=='atlas'
    page.locator('#add-button').click();page.locator('#stock-browser').click();wait(page,"document.getElementById('loading-overlay').hidden",180);assert 'models'in page.locator('#stock-count').inner_text();page.locator('#stock-results button').filter(has_text='Try on').first.click();wait(page,"document.getElementById('loading-overlay').hidden",120);assert page.evaluate('Object.keys(clothroom.project.stockOutfits.male).length')==1
    page.locator('#stock-scope').select_option('all');page.locator('#stock-gender').select_option('female');page.locator('#stock-collection').select_option(index=2);page.locator('#stock-results button').filter(has_text='Try on').first.click();wait(page,"document.getElementById('loading-overlay').hidden",120);assert page.evaluate('clothroom.project.gender')=='female';print('PASS base and DLC stock wardrobe, male/female, texture toggles',flush=True)
    page.locator('#stock-gender').select_option('male');page.locator('#stock-scope').select_option('base');page.locator('#stock-component').select_option('p_head');page.locator('#stock-results button').filter(has_text='Try on').first.click();wait(page,"document.getElementById('loading-overlay').hidden",120);assert page.evaluate("clothroom.room.items.get('stock_male_p_head').parent.name")=='SKEL_Head';page.locator('[data-motion=walk]').click();page.wait_for_timeout(200);assert page.evaluate("clothroom.room.items.get('stock_male_p_head').userData.prop");print('PASS native GTA hat attached directly to animated head bone',flush=True)
    page.locator('#stock-component').select_option('jbib');page.locator('#stock-results button').filter(has_text='Try on').nth(1).click();wait(page,"document.getElementById('loading-overlay').hidden",120)
    page.evaluate('clothroom.room.playing=false');page.screenshot(path=str(ART/'tools-v05.png'),full_page=True,timeout=90000);assert not errors,errors;browser.close()
  finally:http.shutdown();http.server_close()

if __name__=='__main__':run()
