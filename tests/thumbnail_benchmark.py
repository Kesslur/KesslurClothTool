"""Same-model end-to-end cold thumbnail benchmark; no user project mutations."""
import pathlib,tempfile,sys,threading,json,time,argparse
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright

def run(label,parallel):
 ids=json.loads((ART/'thumbnail-extraction-baseline.json').read_text())['entries']
 with tempfile.TemporaryDirectory()as directory:
  server.DATA=pathlib.Path(directory);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright()as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1280,'height':900});page.goto(url);wait(page,'window.clothroom',180)
    report=page.evaluate("""async({ids,parallel})=>{const token=(await(await fetch('/api/session')).json()).token;const api=async(path,body)=>{const response=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-Clothroom-Token':token},body:JSON.stringify(body)});if(!response.ok)throw Error(await response.text());return response.json();};const started=performance.now(),done=[];let next=0;const worker=async()=>{while(next<ids.length){const id=ids[next++],result=await api('stock-thumbnail-source',{id,prepare:parallel>1}),item={id,model:result.model.id,nativeSource:result.model.id,sourceName:result.model.name,sourceResource:result.model.resourceName,gender:result.entry.gender,component:result.entry.component,nativeTextureSource:result.textures[0]?.id,colour:'#ffffff',fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]}};const png=await clothroom.room.thumbnail(item,result.assets,result.preview);await api('assets',{name:'bench.png',data:png.split(',')[1]});done.push((performance.now()-started)/1000);}};await Promise.all(Array.from({length:parallel},worker));return {seconds:(performance.now()-started)/1000,first:done[0],count:done.length};}""",{'ids':ids,'parallel':parallel});browser.close();report.update(label=label,parallel=parallel);(ART/('thumbnail-benchmark-'+label+'.json')).write_text(json.dumps(report,indent=2));print(report,flush=True)
  finally:http.shutdown();http.server_close()
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('label');parser.add_argument('--parallel',type=int,default=1);args=parser.parse_args();run(args.label,args.parallel)
