import pathlib,sys,tempfile,threading
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from native_smoke import wait
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory()as d:
 server.DATA=pathlib.Path(d);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
 try:
  with sync_playwright()as p:
   b=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=b.new_page(viewport={'width':1600,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url);wait(page,'window.clothroom',180)
   def upload(name,count=1):
    folder=server.DATA/name;folder.mkdir()
    for i in range(count):(folder/(name+str(i)+'.obj')).write_text('v 0 0 0\nv 0 1 0\nv 1 0 0\nf 1 2 3\n')
    page.locator('#add-button').click()
    with page.expect_file_chooser()as chooser:page.locator('#import-model-folder').click()
    chooser.value.set_files(str(folder));wait(page,"document.getElementById('import-review').open&&!document.getElementById('review-choose-male').disabled",180)
   for gender in ['male','female','both']:
    name='completion_'+gender;upload(name);wait(page,"[...document.querySelectorAll('#import-review .native-material-preview')].length===2&&[...document.querySelectorAll('#import-review .native-material-preview')].every(e=>e.complete&&e.naturalWidth>0&&e.style.display==='block')",90);page.locator('#review-choose-'+gender).click();wait(page,"!document.getElementById('import-review').open",10)
    items=page.evaluate('clothroom.project.items').copy();items=[i for i in items if i.get('sourceName','').startswith(name)];assert len(items)==(2 if gender=='both'else 1)
    assert {i['gender']for i in items}==({'male','female'}if gender=='both'else{gender});assert all(i['genderConfirmed']for i in items)
    print('PASS final',gender,'assignment closes review and keeps the assigned item(s)',flush=True)
   upload('multi_completion_',2);page.locator('#review-choose-male').click();assert page.locator('#import-review').is_visible();wait(page,"document.getElementById('review-counter').textContent==='Item 2 of 2'&&!document.getElementById('review-choose-female').disabled",180);page.locator('#review-choose-female').click();wait(page,"!document.getElementById('import-review').open",10)
   count=page.evaluate('clothroom.project.items.length');page.locator('#save-project').click();wait(page,"document.getElementById('save-state').textContent==='Saved on this computer'",180);page.reload();wait(page,'window.clothroom',180);assert page.evaluate('clothroom.project.items.length')==count;assert not errors,errors;b.close();print('PASS earlier items advance, final item finishes, choices persist after reload, no JavaScript errors',flush=True)
 finally:http.shutdown();http.server_close()
