import pathlib,sys,tempfile,threading,json
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,preview_packet
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory()as tmp:
 server.DATA=pathlib.Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   b=p.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=b.new_page(viewport={'width':1700,'height':1100});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.add_init_script("""window.hostMessages=[];window.hostHandlers=[];window.chrome??={};window.chrome.webview={postMessage(m){hostMessages.push(m);if(m.type==='hello')setTimeout(()=>hostHandlers.forEach(f=>f({data:{type:'ready',hardware:true,adapter:'test adapter'}})),0);if(m.type==='scene')setTimeout(()=>hostHandlers.forEach(f=>f({data:{type:'scene-ready',id:m.id}})),0);},addEventListener(type,f){hostHandlers.push(f);}};""")
   page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom&&clothroom.room.nativeBridge?.active',180)
   messages=page.evaluate("hostMessages.filter(m=>m.type==='scene')");assert len(messages)==1,len(messages);meshes=messages[0]['meshes'];assert len(meshes)>50,len(meshes)
   for mesh in meshes:
    decoded=preview_packet.decode((server.ASSETS/mesh['geometry'].split('/')[2]).read_bytes());assert len(decoded['positions'])%3==0
   before=page.evaluate("hostMessages.filter(m=>m.type==='pose').length");page.wait_for_timeout(700);after=page.evaluate("hostMessages.filter(m=>m.type==='pose').length");assert after-before<3,(before,after)
   yaw=page.evaluate('clothroom.room.world.rotation.y');page.evaluate("hostHandlers.forEach(f=>f({data:{type:'input',kind:'rotate',dx:25,dy:0}}))");assert abs(page.evaluate('clothroom.room.world.rotation.y')-yaw-.2)<.001
   page.evaluate('clothroom.room.sculptEnabled=true;clothroom.room.frameDirty=true');wait(page,'!clothroom.room.nativeBridge.active');page.evaluate('clothroom.room.sculptEnabled=false;clothroom.room.frameDirty=true');wait(page,'clothroom.room.nativeBridge.active')
   page.locator('#help-button').click()if page.locator('#help-button').count()else page.evaluate("document.getElementById('help-dialog').showModal()");wait(page,'!clothroom.room.nativeBridge.active');page.evaluate("document.getElementById('help-dialog').close()");wait(page,'clothroom.room.nativeBridge.active')
   # Exact spatial normal matching and immutable-packet cache reuse.
   result=page.evaluate("""async()=>{const {hairNormals}=await import('/app/hair_normals.js');const cap={component:'hair',normalsOnly:true,positions:[0,0,0,1,0,0,0,1,0],normals:[1,0,0,0,1,0,0,0,1]},source={component:'hair',positions:[.1,0,0,.9,0,0,0,.8,0]},packet={meshes:[cap,source]};const n=hairNormals(packet,source);return {values:[...n],same:n===hairNormals(packet,source)};}""");assert result=={'values':[1,0,0,0,1,0,0,0,1],'same':True},result
   assert not errors,errors;b.close();print('PASS native resource uploads, pose bridge, idle pause, controls, editing/dialog fallback, spatial hair normals',flush=True)
 finally:http.shutdown();http.server_close()
