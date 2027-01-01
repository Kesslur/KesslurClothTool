"""Verify the actual packaged application without editing clothing entries."""
import pathlib,json,sys,urllib.request,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
ROOT=pathlib.Path(__file__).resolve().parents[1]
def run():
 runtime=json.loads((ROOT/'dist/Clothroom-v0.7/workspace/runtime.json').read_text('utf-8'));url=runtime['url'].split('/?')[0];before=json.loads((ART/'release-project-before.json').read_text('utf-8'))
 with sync_playwright()as p:
  browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1080});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));print('Opening packaged project',flush=True);page.goto(url+'/?project='+before['id']);wait(page,'window.clothroom',180);print('Packaged character ready',flush=True)
  assert page.evaluate('clothroom.project.items.map(i=>i.id)')==before['items']
  assert page.evaluate('clothroom.room.bones.length')==128
  assert page.locator('.version').inner_text()=='v0.8.3 · LOCAL'
  assert page.locator('[data-motion]').evaluate_all('(nodes)=>nodes.map(n=>n.dataset.motion)')==['arms','idle','walk','run']
  assert page.locator('.playback-controls #play-pause').is_visible()
  assert not page.locator('#slot-filter').is_visible()
  assert page.locator('.character-card').count()==0
  assert page.locator('#library-source').count()==0
  assert page.locator('#startup-loading').is_hidden()
  assert page.locator('#gta-library-toggle').count()==0 and page.locator('#gta-library-filters').count()==0 and page.locator('[data-stock]').count()==0
  page.locator('[data-tab=character]').click();assert page.locator('#ped-selection #import-ped').is_visible();assert page.locator('#preview-lighting').is_visible();assert page.evaluate('clothroom.project.bodyParts.male.jbib===-1&&clothroom.project.bodyParts.female.jbib===-1')
  wait(page,"document.querySelector('#body-lowr').options.length>100&&!document.querySelector('#body-lowr').disabled",180)
  for component in ['head','berd','hair','uppr','lowr','hand','feet','teef','accs','task','decl','jbib','p_head','p_eyes','p_ears','p_lwrist','p_rwrist']:assert page.locator('#body-'+component).is_visible(),component
  for component,word in [('lowr','valentines_02'),('feet','apt01')]:assert word in page.locator('#body-'+component+' option:checked').inner_text()
  assert page.locator('#reset-ped').inner_text()=='Return the ped to default'
  edge=page.locator('.inspector').bounding_box()['x']
  for control in ['#motion-tabs','#play-pause','#speed','#reset-camera','#background-toggle']:
   box=page.locator(control).bounding_box();assert box['x']+box['width']<=edge+1,(control,box,edge)
  print('Checking packaged animation browser',flush=True);page.locator('#browse-game-animations').click();wait(page,"document.querySelector('#animation-dictionary').options.length>1",180)
  page.locator('#animation-search').fill('move_f@multiplayer');value=page.locator('#animation-dictionary option').nth(1).get_attribute('value');page.locator('#animation-dictionary').select_option(value);wait(page,"document.querySelector('#game-animation-clip').options.length>10",180);page.locator('#game-animation-clip').select_option('walk');wait(page,"document.getElementById('loading-overlay').hidden&&clothroom.room.action!==null",180)
  page.locator('[data-motion=run]').click();wait(page,"document.getElementById('loading-overlay').hidden&&clothroom.room.action!==null",180);page.locator('[data-motion=arms]').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
  page.locator('#editor-close').click();page.screenshot(path=str(ART/'release-083.png'))
  session=json.load(urllib.request.urlopen(url+'/api/session'));assert session['version']=='0.8.3'and session['storage'].startswith(str(ROOT))
  assert not errors,errors;browser.close();print('PASS packaged native character, original 469 clothing IDs, compact controls, category buttons, ped panel and no JavaScript errors',flush=True)
if __name__=='__main__':run()
