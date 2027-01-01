"""Exercise the offline editing screens against real freemode clothing."""
import io,json,pathlib,sys,tempfile,threading,zipfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
from PIL import Image

def run():
 with tempfile.TemporaryDirectory()as folder:
  server.DATA=pathlib.Path(folder);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
  http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright()as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);context=browser.new_context(viewport={'width':1600,'height':1100},accept_downloads=True);page=context.new_page();errors=[];external=[];page.set_default_timeout(20000);page.on('console',lambda m:print('BROWSER',m.text,flush=True)if m.type=='error'else None);page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:external.append(r.url)if not r.url.startswith((url,'blob:','data:'))else None)
    page.goto(url);wait(page,'window.clothroom',180)
    page.locator('#add-button').click();page.locator('[data-sample=tops]').click();wait(page,'clothroom.project.items.length===1');idle=lambda:wait(page,"document.getElementById('loading-overlay').hidden",180);idle()
    page.locator('#texture-studio').click();page.locator('#texture-studio-dialog').wait_for(state='visible');page.locator('#layer-fabric').click();idle();page.locator('#layer-pattern').select_option('denim');page.locator('#layer-text').click();idle();page.locator('#layer-content').fill('LOCAL STUDIO');page.locator('#layer-content').dispatch_event('change');page.locator('#layer-paint').click();idle();page.locator('#layer-canvas').click(position={'x':100,'y':100});page.locator('#layer-undo').click();page.locator('#layer-patch').click();idle()
    with page.expect_download(timeout=90000)as download:page.locator('#layer-psd').click()
    assert Image.open(download.value.path()).size==(1024,1024);idle();page.locator('#layer-save').click();page.locator('#texture-studio-dialog').wait_for(state='hidden');idle();wait(page,'clothroom.project.items[0].textureStudios');assert page.evaluate('Object.values(clothroom.project.items[0].textureStudios)[0].layers.length')==4
    page.locator('#texture-studio').click();page.locator('#texture-studio-dialog').wait_for(state='visible');assert page.locator('#layer-list option').count()==4;page.locator('#texture-studio-dialog .dialog-close').click();idle();print('PASS layered fabric, text, paint and patch edits, PSD export and design reopening',flush=True)
    page.locator('#material-editor').click();page.locator('#materials-dialog').wait_for(state='visible');assert page.locator('#material-list').inner_text();page.locator('#map-normal').click();idle();assert page.locator('#embedded-list').inner_text();page.locator('#materials-dialog .dialog-close').click();idle();assert page.evaluate('clothroom.project.items[0].nativeTarget');print('PASS material inspection and compiled surface map through the editing UI',flush=True)
    page.locator('#project-tools').click();page.locator('#workspace-tools').wait_for(state='visible');page.locator('#bulk-tags').fill('Summer, Local');page.locator('#bulk-tag').click();idle();assert page.evaluate("clothroom.project.items[0].tags.includes('Local')");page.locator('#bulk-duplicate').click();idle();assert page.evaluate('clothroom.project.items.length')==2;page.locator('#bulk-undo').click();idle();wait(page,'clothroom.project.items.length===1');page.locator('#bulk-redo').click();idle();wait(page,'clothroom.project.items.length===2');page.locator('#workspace-tools .dialog-close').click();idle();print('PASS bulk metadata, duplication, general undo and redo',flush=True)
    page.locator('#save-project').click();wait(page,"document.getElementById('save-state').textContent==='Saved on this computer'");page.reload();wait(page,'window.clothroom',180);assert page.evaluate('clothroom.project.items.length')==2;assert page.evaluate('!!clothroom.project.items[0].textureStudios');page.locator('#project-history').click();page.locator('#history-dialog').wait_for(state='visible');assert page.locator('#history-list button').count()>0;page.locator('#history-dialog .dialog-close').click();print('PASS expanded project save, reload and persistent restore point listing',flush=True)
    page.locator('#outfit-settings').evaluate('(e)=>e.open=true');page.locator('#outfit-name').fill('Local outfit');page.locator('#outfit-save').click();assert page.evaluate('clothroom.project.outfits.length')==1
    other=page.evaluate('clothroom.project.items[1].id');page.locator('#outfit-variants').select_option([other]);page.locator('#outfit-pair-save').click();assert page.evaluate('clothroom.project.items[0].metadata.variantItems.length')==1
    page.locator('#export-project').click()
    with page.expect_download(timeout=120000)as built:page.locator('#download-fivem').click()
    with zipfile.ZipFile(built.value.path())as archive:
     outfits=json.loads(archive.read('clothroom_inspector/outfits.json'));catalog=json.loads(archive.read('clothroom_inspector/catalog.json'));assert len(outfits)==1 and len(catalog)==2;assert all(i.get('id')for i in catalog);labels=[json.loads(archive.read(k))for k in archive.namelist()if k.endswith('/labels.json')];assert labels and len(labels[0])==len(set(labels[0]));assert any(k.startswith('clothroom_inspector/thumbnails/')for k in archive.namelist())
    page.locator('#export-dialog [data-close]').click();idle();print('PASS saved outfits, alternate garments, unique shop labels and thumbnail menu export',flush=True)
    page.locator('#project-tools').click()
    with context.expect_page()as popup:page.locator('#detach-preview').click()
    viewer=popup.value;viewer.wait_for_load_state();wait(viewer,"document.getElementById('viewer-status').textContent.includes('Updates locally')",180);viewer.close();page.locator('#workspace-tools .dialog-close').click();assert not errors,errors;assert not external,external;page.screenshot(path=str(ART/'expanded-studio.png'),full_page=True);browser.close();print('PASS linked detached preview, no browser errors and no external requests',flush=True)
  finally:http.shutdown();http.server_close()

if __name__=='__main__':run()
