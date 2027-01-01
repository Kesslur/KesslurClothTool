"""Verify the actual packaged application without editing clothing entries."""
import pathlib,json,sys,urllib.request,time,os
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
ROOT=pathlib.Path(__file__).resolve().parents[1]
def run():
 runtime=json.loads((ROOT/'dist/Clothroom-v0.7/workspace/runtime.json').read_text('utf-8'));url=runtime['url'].split('/?')[0];before=json.loads((ART/'release-project-before.json').read_text('utf-8'))
 with sync_playwright()as p:
  browser=p.chromium.launch(**({'executable_path':os.environ['KCT_TEST_BROWSER']} if os.environ.get('KCT_TEST_BROWSER') else {}),headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1080});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));print('Opening packaged project',flush=True);page.goto(url+'/?project='+before['id']);wait(page,"window.clothroom&&document.documentElement.dataset.workspaceRestored==='true'",180);print('Packaged character ready',flush=True)
  assert page.evaluate('clothroom.project.items.map(i=>i.id)')==before['items']
  assert page.locator('.version').inner_text()=='v0.12.4 · LOCAL'
  assert page.locator('.startup-stages [data-state=ready]').count()==4
  assert page.evaluate('clothroomPerformance.snapshot().summary.startup.count')==1
  def forward():
   result=page.evaluate("""()=>{const r=clothroom.room,q=r.boneMap.SKEL_ROOT.quaternion,e=r.character.userData.restRootQuaternion;return{root:q.toArray(),dot:e?Math.abs(q.x*e[0]+q.y*e[1]+q.z*e[2]+q.w*e[3]):0};}""")
   assert result['dot']>.9999 and abs(result['root'][2])<.1,result
  assert page.locator('.inspector').is_visible() and page.locator('#editor-close').count()==0
  assert page.locator('.inspector .inspector-tabs').count()==1 and page.locator('.studio-bar .inspector-tabs').count()==0
  assert page.locator('.wear-pin').count()>0
  assert page.locator('#camera-tools').count()==1
  assert page.locator('#wardrobe-open-uppr').count()==1
  assert page.locator('#settings-quick-fit').evaluate('(e)=>!e.parentElement.closest("details")')
  assert page.locator('#settings-placement').count()==1
  forward();page.locator('[data-motion=run]').click();wait(page,"document.getElementById('loading-overlay').hidden&&clothroom.room.action!==null",180);page.locator('[data-motion=arms]').click();wait(page,"document.getElementById('loading-overlay').hidden",180);forward()
  page.locator('[data-tab=item]').click();assert page.locator('#export-texture').is_visible();assert page.locator('#texture-export-format').input_value()=='png'
  page.locator('#clothing-advanced').evaluate('(e)=>e.open=true')
  for operation in ['optimize','atlas']:
   page.locator('#tool-'+operation).click();wait(page,"document.getElementById('native-tool-dialog').open&&document.getElementById('loading-overlay').hidden",180);assert page.locator('#tool-apply').is_enabled()and page.locator('#tool-loading').is_hidden();page.locator('#tool-close').click()
  page.screenshot(path=str(ART/'release-0124.png'))
  assert not errors,errors;browser.close();print('PASS packaged native character, original 469 clothing IDs, forward-facing spawn and Arms out and no JavaScript errors',flush=True)
if __name__=='__main__':run()
