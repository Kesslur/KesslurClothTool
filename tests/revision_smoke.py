"""Headless regressions for folder batches, pose, facial skinning and pack tools."""
import base64,json,pathlib,sys,tempfile,threading
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets
from playwright.sync_api import sync_playwright
from native_smoke import wait,ART

def run():
 with tempfile.TemporaryDirectory()as tmp:
  server.DATA=pathlib.Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
  http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
  try:
   with sync_playwright()as p:
    browser=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',120)
    assert page.evaluate("clothroom.room.motion==='arms'&&clothroom.room.roomName=== 'Michael’s wardrobe'")
    for gender in ['male','female']:
     page.locator('[data-tab=character]').click();page.locator('[data-gender='+gender+']').click();wait(page,"document.getElementById('loading-overlay').hidden")
     for motion in ['idle','walk','run','wave','dance','arms']:
      report=page.evaluate('''motion=>{const r=clothroom.room;r.playing=false;const result=r.setMotion(motion);const samples=[];for(const t of [0,.3,.8]){if(r.action)r.mixer.setTime(t);r.character.updateMatrixWorld(true);r.skeleton.update();let lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];r.character.traverse(m=>{if(!m.isSkinnedMesh||m.userData.component!=='head')return;const point=m.position.clone();for(let i=0;i<m.geometry.attributes.position.count;i++){m.getVertexPosition(i,point);for(let a=0;a<3;a++){lo[a]=Math.min(lo[a],point.getComponent(a));hi[a]=Math.max(hi[a],point.getComponent(a));}}});samples.push(hi.map((v,i)=>v-lo[i]));}const bones={};for(const name of ['SKEL_ROOT','SKEL_L_UpperArm','SKEL_L_Forearm','SKEL_L_Hand','SKEL_R_UpperArm','SKEL_R_Forearm','SKEL_R_Hand']){const b=r.boneMap[name];bones[name]=b.getWorldPosition(b.position.clone()).toArray();}return{result,samples,bones};}''',motion)
      assert report['result']is not False,(gender,motion)
      assert all(max(size)<.65 for size in report['samples']),(gender,motion,report['samples'])
      if motion=='arms':
       for side in ['L','R']:
        shoulder=report['bones']['SKEL_'+side+'_UpperArm'];hand=report['bones']['SKEL_'+side+'_Hand'];self_test=abs(hand[0])>abs(shoulder[0])+.45 and abs(hand[1]-shoulder[1])<.01;assert self_test,report['bones']
     page.screenshot(path=str(ART/('fixed-'+gender+'.png')))
    print('PASS both genders: static Arms out, real wardrobe, compact facial bounds across five moving clips',flush=True)
    page.locator('[data-gender=male]').click();wait(page,"document.getElementById('loading-overlay').hidden")
    folder=pathlib.Path(tmp)/'folder';(folder/'z_base'/'stream').mkdir(parents=True);(folder/'a_outfit'/'stream').mkdir(parents=True)
    for name in ['z_base','a_outfit']:
     (folder/name/'fxmanifest.lua').write_text("fx_version 'cerulean'\ngame 'gta5'\n"+("dependency 'z_base'"if name=='a_outfit'else''))
     source=native_assets.DEFAULTS/'male'
     for file in ['jbib_000_u.ydd','jbib_diff_000_a_uni.ytd']:(folder/name/'stream'/file).write_bytes((source/file).read_bytes())
    page.locator('#folder-input').set_input_files(str(folder));wait(page,'clothroom.project.items.length===2');wait(page,"document.getElementById('loading-overlay').hidden")
    assert page.evaluate("clothroom.project.items.every(i=>i.component==='jbib'&&i.slot==='tops')")
    assert page.evaluate("new Set(clothroom.project.items.map(i=>i.sourceResource)).size===2")
    page.locator('#check-pack').click();page.locator('#checks-dialog').wait_for(state='visible');assert page.locator('#checks-results').inner_text().index('z_base')<page.locator('#checks-results').inner_text().rindex('a_outfit');page.locator('#checks-dialog .dialog-close').click()
    print('PASS entire folder picker: nested resources, same-byte identities, categories and dependency order',flush=True)
    # Browser directory readers return at most 100 entries per batch. Exercise all batches.
    page.evaluate('''()=>{
     const viewport=document.getElementById('viewport'),overlay=document.getElementById('drop-overlay');
     const text=new DataTransfer();text.setData('text/plain','Toolbar label');
     viewport.dispatchEvent(new DragEvent('dragenter',{bubbles:true,cancelable:true,dataTransfer:text}));
     if(overlay.classList.contains('visible'))throw Error('Text drag opened the import overlay');
     const makeFile=name=>({name,isFile:true,file:cb=>cb(new File(['local fixture'],name))});
     const entries=Array.from({length:125},(_,i)=>makeFile('note_'+i+'.txt'));
     let cursor=0;
     const directory={name:'batch-folder',isDirectory:true,createReader:()=>({readEntries:cb=>{
      const batch=entries.slice(cursor,cursor+100);cursor+=batch.length;cb(batch);
     }})};
     const transfer={types:['Files'],items:[{webkitGetAsEntry:()=>directory}],files:[]};
     function dispatch(type){
      const event=new Event(type,{bubbles:true,cancelable:true});
      Object.defineProperty(event,'dataTransfer',{value:transfer});
      viewport.dispatchEvent(event);
      if(overlay.classList.contains('visible')!==(type==='dragenter'))throw Error('Wrong import overlay state after '+type);
     }
     dispatch('dragenter');
     window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));
     if(overlay.classList.contains('visible'))throw Error('Escape left the import overlay visible');
     dispatch('dragenter');
     dispatch('drop');
    }''')
    wait(page,"clothroom.project.assets.filter(a=>a.sourcePath?.startsWith('batch-folder/')).length===125",90);wait(page,"document.getElementById('loading-overlay').hidden")
    print('PASS directory drag/drop: all 125 entries across multiple reader batches',flush=True)
    page.locator('[data-tab=character]').click();page.locator('#character-advanced-tools,#settings-outfits').evaluate_all('(nodes)=>nodes.forEach(node=>node.open=true)');page.locator('#save-outfit').click();assert page.evaluate('clothroom.project.outfits.length')==1
    with page.expect_download()as download:page.locator('#outfit-photo').click()
    assert download.value.path().stat().st_size>1000
    assert not errors,errors;browser.close();print('PASS saved outfits, preview picture and no JavaScript errors',flush=True)
  finally:http.shutdown();http.server_close()

if __name__=='__main__':run()
