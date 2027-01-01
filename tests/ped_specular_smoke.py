"""GPU checks for the locally verified ped RG specular layout."""
from pathlib import Path
import os,sys,tempfile,threading,json,io,base64
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory(prefix='ped-spec-',dir=ROOT/'build')as tmp:
 server.DATA=Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180)
   images={}
   for name,rgba in {'off':(0,128,0,255),'on':(255,128,0,255),'lowGloss':(255,32,0,255),'alphaOff':(255,128,0,0),'blueHigh':(255,128,255,255),'clone':(255,128,0,255),'alphaPed':(255,128,0,255),'editedLow':(255,32,0,255),'editedHigh':(255,230,0,255),'fresnelDark':(255,128,0,255),'fresnelBright':(255,128,0,255)}.items():
    out=io.BytesIO();Image.new('RGBA',(1,1),rgba).save(out,'PNG');images[name]='data:image/png;base64,'+base64.b64encode(out.getvalue()).decode()
   result=page.evaluate("""async images=>{const T=await import('three'),r=clothroom.room,renderer=new T.WebGLRenderer({antialias:false}),target=new T.WebGLRenderTarget(32,32),camera=new T.OrthographicCamera(-1,1,1,-1,.1,10),scene=new T.Scene();renderer.toneMapping=T.NoToneMapping;camera.position.z=2;scene.background=new T.Color(0);const light=new T.DirectionalLight(0xffffff,3);light.position.set(.3,0,2);scene.add(light);const image=(red,green,blue,alpha)=>{const c=document.createElement('canvas');c.width=c.height=1;const ctx=c.getContext('2d');const data=ctx.createImageData(1,1);data.data.set([red,green,blue,alpha]);ctx.putImageData(data,0,0);return c.toDataURL();},values={};for(const [name,shaderName,red,green,blue,alpha,clone,edited]of [['off','ped',0,128,0,255],['on','ped',255,128,0,255],['lowGloss','ped',255,32,0,255],['alphaOff','ped',255,128,0,0],['blueHigh','ped',255,128,255,255],['clone','ped',255,128,0,255,true],['alphaPed','ped_alpha',255,128,0,255],['editedLow','ped',255,32,0,255,false,true],['editedHigh','ped',255,230,0,255,false,true],['fresnelDark','ped',255,128,0,255],['fresnelBright','ped',255,128,0,255]]){const source={name,component:'jbib',shaderName,colour:'#000000',roughnessMap:images[name],specularEncoding:'gta-packed',gameParameters:{specularIntensityMult:[1],specularFalloffMult:[128],...(name.startsWith('fresnel')?{specularFresnel:[name==='fresnelDark'?1:.5]}:{})},positions:[-1,-1,0,1,-1,0,1,1,0,-1,1,0],normals:[0,0,1,0,0,1,0,0,1,0,0,1],uvs:[0,0,1,0,1,1,0,1],indices:[0,1,2,0,2,3]},model=await r.nativeModel({format:'clothroom-native/1',skeleton:[],meshes:[source]}),mesh=model.children.find(m=>m.isMesh),material=clone?mesh.material.clone():mesh.material;if(edited){material.userData.roughnessEdited=true;material.roughness=.6;}const quad=new T.Mesh(mesh.geometry,material);scene.add(quad);renderer.setRenderTarget(target);renderer.render(scene,camera);const data=new Uint8Array(32*32*4);renderer.readRenderTargetPixels(target,0,0,32,32,data);values[name]=[...data.slice((16*32+16)*4,(16*32+16)*4+4)];quad.removeFromParent();if(clone)material.dispose();r.dispose(model);}target.dispose();renderer.dispose();return values;}""",images)
   assert max(result['off'][:3])==0 and max(result['on'][:3])>5,result
   assert result['lowGloss']!=result['on'],result
   assert result['alphaOff']==result['on']==result['blueHigh']==result['clone']==result['alphaPed'],result
   assert result['editedLow']==result['editedHigh'],result
   assert result['fresnelDark'][0]<result['on'][0]<result['fresnelBright'][0],result
   # Fixed linear target, known light direction and authored RG inputs: this
   # catches accidentally falling back to the old GGX highlight (about 35).
   assert 89<=result['on'][0]<=93 and 8<=result['lowGloss'][0]<=12,result
   assert not errors,errors
   (ART/'ped-specular-rg.json').write_text(json.dumps(result,indent=2));print('PASS ped red strength, squared green gloss, alpha independence, clone, alpha material and manual roughness',result,flush=True);browser.close()
 finally:http.shutdown();http.server_close()
