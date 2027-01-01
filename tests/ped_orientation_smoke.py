"""Headless character-only stock wardrobe and screenshot appearance defaults."""
import pathlib,sys,tempfile,threading,json
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets as n
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright

def run():
 with tempfile.TemporaryDirectory()as directory:
  server.DATA=pathlib.Path(directory);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright()as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1080});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url);wait(page,'window.clothroom',180)
    assert page.locator('#gta-library-toggle').count()==0 and page.locator('#gta-library-filters').count()==0
    assert page.locator('[data-stock]').count()==0
    assert page.locator('#library-source').count()==0
    page.locator('[data-tab=character]').click()
    for gender in ['male','female']:
     page.locator('[data-gender='+gender+']').click();wait(page,"clothroom.project.gender==='"+gender+"'&&document.getElementById('loading-overlay').hidden",180)
     wait(page,"document.getElementById('body-lowr').options.length>100&&!document.getElementById('body-lowr').disabled",180)
     expected=json.loads((n.DEFAULTS/gender/'character.json').read_text('utf-8'));idle=next(c for c in expected['animations']if 'idle'in c['name'].lower());quaternion=next(t for t in idle['tracks']if t['tag']==0 and t['kind']==1)['values'][:4]
     def check_facing():
      result=page.evaluate("""expected=>{const r=clothroom.room,q=r.boneMap.SKEL_ROOT.quaternion,dot=Math.abs(q.x*expected[0]+q.y*expected[1]+q.z*expected[2]+q.w*expected[3]);return{dot,yaw:r.world.rotation.y,root:q.toArray()};}""",quaternion)
      assert result['dot']>.9999,result
     check_facing()
     page.locator('[data-motion=idle]').click();wait(page,"document.getElementById('loading-overlay').hidden&&clothroom.room.action!==null",180)
     page.locator('[data-motion=arms]').click();wait(page,"document.getElementById('loading-overlay').hidden",180);check_facing()
     print('PASS',gender,'forward-facing before and after deferred animation loading',flush=True)
     options=n.body_options(gender)
     for component in (*n.BODY_COMPONENTS,*n.BODY_PROPS):
      selector=page.locator('#body-'+component);assert selector.is_visible(),component
      actual=selector.locator('option').evaluate_all('(opts)=>opts.map(o=>o.value)');assert all(str(option['value'])in actual for option in options[component]),component
      assert len(actual)==len(set(actual)),component
     defaults=n.appearance_defaults()[gender];assert page.evaluate('clothroom.project.bodyParts.'+gender)==defaults
     for component in ['uppr','lowr','feet','head','hair','jbib']:assert page.locator('#body-'+component).input_value()==str(defaults[component])
     for component,expected in [('lowr','valentines_02'),('feet','apt01')]:assert expected in page.locator('#body-'+component+' option:checked').inner_text()
     page.locator('#editor-close').click();page.screenshot(path=str(ART/('character-default-'+gender+'.png')));page.locator('[data-tab=character]').click()
     print('PASS',gender,'screenshot defaults and all 17 base/DLC component and prop dropdowns',flush=True)
    assert not errors,errors;browser.close();print('PASS both default ped orientations and unchanged wardrobe controls',flush=True)
  finally:http.shutdown();http.server_close()
if __name__=='__main__':run()
