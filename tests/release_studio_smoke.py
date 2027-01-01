"""Check new native studio dependencies inside the shipped executable."""
import io,json,pathlib,sys,zipfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from native_smoke import wait
from playwright.sync_api import sync_playwright
ROOT=pathlib.Path(__file__).resolve().parents[1]

def run():
 runtime=ROOT/'dist/Clothroom-v0.6.1/workspace/runtime.json';info=json.loads(runtime.read_text('utf-8'));url=info['url'].split('/?')[0]
 with sync_playwright()as p:
  browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1600,'height':1100});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url+'/?project=release-studio-missing');wait(page,'window.clothroom',180);page.locator('#add-button').click();page.locator('[data-sample=tops]').click();wait(page,"clothroom.project.items.length===1&&document.getElementById('loading-overlay').hidden",180)
  result=page.evaluate('''async()=>{const session=await(await fetch('/api/session')).json();async function call(body){const response=await fetch('/api/native-tool',{method:'POST',headers:{'Content-Type':'application/json','X-Clothroom-Token':session.token},body:JSON.stringify(body)});const result=await response.json();if(!response.ok)throw Error(result.error);return result;}const project=structuredClone(clothroom.project),item=project.items[0].id;const inspection=await call({project,item,action:'inspect-materials'});const rig=await call({project,item,action:'auto-rig'});project.assets.push(...rig.assets);project.items=[rig.item];project.buildSettings={edition:'enhanced'};const response=await fetch('/api/build',{method:'POST',headers:{'Content-Type':'application/json','X-Clothroom-Token':session.token},body:JSON.stringify(project)});if(!response.ok)throw Error((await response.json()).error);const buffer=await response.arrayBuffer();return {materials:inspection.materials.length,rig:!!rig.item.nativeTarget,zip:Array.from(new Uint8Array(buffer))};}''')
  assert result['materials']and result['rig'];archive=zipfile.ZipFile(io.BytesIO(bytes(result['zip'])));ydd=next(archive.read(k)for k in archive.namelist()if k.endswith('.ydd'));assert int.from_bytes(ydd[4:8],'little')==159;assert not errors,errors;browser.close();print('PASS shipped material editor, NumPy rigging and Enhanced native build',flush=True)
 # Keep the launch shortcut directed at the user's actual project.
 info['url']=url+'/?project=9f130761-306f-4180-b3e8-dd18cc345dbb';runtime.write_text(json.dumps(info,indent=2),'utf-8')

if __name__=='__main__':run()
