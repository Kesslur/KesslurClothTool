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
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1920,'height':1080});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.route('**/api/dressing-room',lambda route:(__import__('time').sleep(.4),route.continue_()));page.goto(url);assert page.locator('#startup-loading').is_visible();wait(page,'window.clothroom',180);assert not page.locator('#startup-loading').is_visible()
    assert page.locator('#gta-library-toggle').count()==0 and page.locator('#gta-library-filters').count()==0
    assert page.locator('[data-stock]').count()==0
    assert page.locator('#library-source option[value=base]').count()==0 and page.locator('#library-source option[value=dlc]').count()==0
    assert page.locator('#library-source').count()==0
    page.locator('[data-tab=character]').click()
    assert page.locator('#reset-ped').inner_text()=='Return the ped to default'
    for tab in ['character','item','tattoos']:
     page.locator('[data-tab='+tab+']').click();edge=page.locator('.inspector').bounding_box()['x']
     for selector in ['#motion-tabs','#play-pause','#speed','#reset-camera','#background-toggle']:
      box=page.locator(selector).bounding_box();assert box and box['x']+box['width']<=edge+1,(tab,selector,box,edge)
    page.locator('[data-tab=character]').click()
    for motion in ['idle','walk','run']:
     page.locator('[data-motion='+motion+']').click();wait(page,"document.getElementById('loading-overlay').hidden&&clothroom.room.action!==null",180)
    page.locator('[data-motion=arms]').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
    labels=page.locator('#clip-select option').all_text_contents();assert len(labels)==len(set(labels)),labels
    page.locator('#browse-game-animations').click();wait(page,"document.querySelector('#animation-dictionary').options.length>1",180)
    page.locator('#animation-search').fill('move_f@multiplayer');assert page.locator('#animation-dictionary option').count()==2
    value=page.locator('#animation-dictionary option').nth(1).get_attribute('value');page.locator('#animation-dictionary').select_option(value);wait(page,"document.querySelector('#game-animation-clip').options.length>10",180)
    page.locator('#game-animation-clip').select_option('walk');wait(page,"document.getElementById('loading-overlay').hidden&&clothroom.room.action?.getClip().name==='walk'",180)
    assert page.locator('[data-motion]').evaluate_all('(nodes)=>nodes.map(n=>n.dataset.motion)')==['arms','idle','walk','run']
    page.locator('[data-motion=arms]').click()
    page.set_viewport_size({'width':1280,'height':900});edge=page.locator('.inspector').bounding_box()['x']
    for selector in ['#play-pause','#speed','#reset-camera','#background-toggle']:
     box=page.locator(selector).bounding_box();assert box and box['x']+box['width']<=edge+1,(selector,box,edge)
    page.set_viewport_size({'width':1920,'height':1080})
    print('PASS startup message, removed source menu, drawer toolbar at two widths, unique animation options and lazy full-game animation playback',flush=True)
    for gender in ['male','female']:
     page.locator('[data-gender='+gender+']').click();wait(page,"clothroom.project.gender==='"+gender+"'&&document.getElementById('loading-overlay').hidden",180)
     wait(page,"document.getElementById('body-lowr').options.length>100&&!document.getElementById('body-lowr').disabled",180)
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
    # Exercise a newly restored garment dropdown, hide it, and a prop dropdown.
    page.locator('#body-jbib').select_option('0');wait(page,"document.getElementById('loading-overlay').hidden",180);assert not page.locator('#body-hide-top').is_checked()
    page.locator('#body-jbib').select_option('-1');wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.locator('#body-hide-top').is_checked()
    page.locator('#body-p_head').select_option('0');wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.evaluate('!!clothroom.project.stockOutfits.female.p_head')
    page.locator('#body-p_head').select_option('-1');wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.evaluate('!clothroom.project.stockOutfits.female.p_head')
    # Later appearance edits survive reload; Reset restores the screenshot preset.
    page.locator('#body-lowr').select_option('0');wait(page,"document.getElementById('loading-overlay').hidden",180);page.locator('#save-project').click();wait(page,"document.getElementById('save-state').textContent==='Saved on this computer'",180);page.reload();wait(page,'window.clothroom',180);assert page.evaluate('clothroom.project.bodyParts.female.lowr')==0
    page.locator('[data-tab=character]').click();page.locator('#character-advanced-tools,#settings-wardrobe').evaluate_all('(nodes)=>nodes.forEach(node=>node.open=true)');page.locator('#body-reset').click();wait(page,"document.getElementById('loading-overlay').hidden",180);assert page.evaluate('clothroom.project.bodyParts.female')==n.appearance_defaults()['female']
    assert page.locator('[data-stock]').count()==0;assert not errors,errors;browser.close();print('PASS garment/prop selection, hide top synchronization, persistence, reset and no stock library rows or JavaScript errors',flush=True)
  finally:http.shutdown();http.server_close()
if __name__=='__main__':run()
