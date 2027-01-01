"""Import user-reported archives in a disposable packaged workspace, without saving user projects."""
from pathlib import Path
import os,sys,json,time,tempfile,subprocess,urllib.request
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
from playwright.sync_api import sync_playwright
from native_smoke import wait,ART
packs=[Path(p)for p in sys.argv[1:]]
with tempfile.TemporaryDirectory(prefix='actual-archive-',dir=ROOT/'build')as tmp:
 data=Path(tmp);process=subprocess.Popen([str(ROOT/'dist/Clothroom-v0.7/KesslurClothTool.exe'),'--no-browser','--workspace',str(data),'--port','0'],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));results=[]
 try:
  for _ in range(600):
   if(data/'runtime.json').is_file():break
   if process.poll()is not None:raise RuntimeError('Packaged app exited')
   time.sleep(.1)
  url=json.loads((data/'runtime.json').read_text())['url'].split('/?')[0].rstrip('/')
  with sync_playwright()as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-gpu','--use-angle=d3d11','--disable-software-rasterizer']);context=browser.new_context(viewport={'width':1800,'height':1100});page=context.new_page();errors=[];failed=[];page.on('pageerror',lambda e:errors.append(e.stack));page.on('requestfailed',lambda r:failed.append({'url':r.url.split('/api/')[-1],'error':r.failure,'time':time.time()}));page.goto(url);wait(page,'window.clothroom',180)
   for file in packs:
    assert file.is_file();stat=file.stat();started=time.perf_counter();before=page.evaluate('clothroom.project.items.length');print('START',file.name,round(stat.st_size/1048576,1),'MiB',flush=True)
    page.locator('#add-button').click()
    with page.expect_file_chooser()as chooser:page.locator('#import-archive').click()
    chooser.value.set_files(str(file));last='';peak=0
    for tick in range(3600):
     page.wait_for_timeout(1000)
     state=page.evaluate("()=>({progress:document.getElementById('import-progress-text')?.textContent,review:document.getElementById('import-review')?.open,toast:document.getElementById('toast').textContent,items:clothroom.project.items.length,bytes:performance.memory?.usedJSHeapSize})")
     peak=max(peak,state.get('bytes')or 0)
     if tick%15==0:print('PROGRESS',file.name,state,flush=True)
     if state['review'] and not state.get('progress'):break
     if not state.get('progress')and tick>3:raise AssertionError({'file':file.name,'state':state,'requests':failed[-5:],'errors':errors})
     if process.poll()is not None:raise RuntimeError('App exited during import')
    else:raise TimeoutError('Import exceeded one hour')
    assert state['items']>before,state
    assert page.locator('#import-attention').is_hidden(),'Already assigned clothing appeared in gender decision panel'
    assert page.locator('#import-add-all').is_disabled()
    page.locator('#import-review-done').click();assert file.stat().st_size==stat.st_size and file.stat().st_mtime_ns==stat.st_mtime_ns
    result={'archive':file.name,'compressedBytes':stat.st_size,'addedModels':state['items']-before,'seconds':round(time.perf_counter()-started,2),'peakJSHeapMiB':round(peak/1048576,1),'failedRequests':failed.copy(),'errors':errors.copy()};results.append(result);print('PASS',result,flush=True);page.screenshot(path=str(ART/(file.stem+'-import.png')))
   assert not errors,errors;assert not [f for f in failed if 'ABORTED'not in(f['error']or'')],failed
   (ART/'actual-archive-import.json').write_text(json.dumps(results,indent=2));browser.close()
 finally:
  if(data/'app.log').is_file():(ART/'actual-archive-server.log').write_bytes((data/'app.log').read_bytes())
  if process.poll()is None:
   try:
    with urllib.request.urlopen(url+'/api/session',timeout=5)as response:session=json.load(response)
    request=urllib.request.Request(url+'/api/shutdown',data=b'{}',headers={'Content-Type':'application/json','X-Clothroom-Token':session['token']},method='POST');urllib.request.urlopen(request,timeout=5).close();process.wait(timeout=60)
   except Exception:process.terminate();process.wait(timeout=30)
