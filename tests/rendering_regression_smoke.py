"""Pixel-level alpha/reflection checks and real GTA hair detail levels."""
import pathlib,sys,tempfile,threading,json,time,io,base64,os
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets as n,stock_assets
from PIL import Image
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright

def run():
 with tempfile.TemporaryDirectory() as directory:
  server.DATA=pathlib.Path(directory);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
  http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   image=Image.new('RGBA',(32,32),(255,40,20,255));image.paste((255,40,20,0),(10,10,22,22));out=io.BytesIO();image.save(out,'PNG');uri='data:image/png;base64,'+base64.b64encode(out.getvalue()).decode()
   with sync_playwright() as p:
    browser=p.chromium.launch(**({'executable_path':os.environ['KCT_TEST_BROWSER']}if os.environ.get('KCT_TEST_BROWSER')else{}),headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1600,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url);wait(page,'window.clothroom',180)
    result=page.evaluate("""async image=>{const T=await import('three'),room=clothroom.room,shader=await import('/app/visual_materials.js');const packet={format:'clothroom-native/1',name:'Visual fixture',skeleton:[],meshes:[{name:'quad',component:'task',shaderName:'normal_spec_alpha',alphaMode:'cutout',alphaSemantic:'opacity',positions:[-1,-1,0,1,-1,0,1,1,0,-1,1,0],normals:[0,0,1,0,0,1,0,0,1,0,0,1],uvs:[0,0,1,0,1,1,0,1],indices:[0,1,2,0,2,3],image,lod:'High'}]};const model=await room.nativeModel(packet),mesh=model.children.find(m=>m.isMesh),target=new T.WebGLRenderTarget(64,64),camera=new T.OrthographicCamera(-1,1,1,-1,.1,10);camera.position.z=2;const scene=new T.Scene();scene.background=new T.Color('#0000ff');scene.add(new T.HemisphereLight(0xffffff,0xffffff,2));scene.add(new T.Mesh(new T.PlaneGeometry(2,2),mesh.material));room.renderer.setRenderTarget(target);room.renderer.render(scene,camera);const pixels=new Uint8Array(64*64*4);room.renderer.readRenderTargetPixels(target,0,0,64,64,pixels);const sample=(x,y)=>[...pixels.slice((y*64+x)*4,(y*64+x)*4+4)],hole=sample(32,32),solid=sample(8,8);const opaque=mesh.material.clone();shader.surfaceSettings(opaque,{shaderName:'ped_palette',alphaMode:'blend',alphaSemantic:'material-mask'});const glass=mesh.material.clone();shader.surfaceSettings(glass,{shaderName:'glass'});scene.clear();scene.background=new T.Color('#000000');scene.environment=room.ensureStudioEnvironment().texture;scene.add(new T.Mesh(new T.SphereGeometry(.7,32,24),new T.MeshStandardMaterial({metalness:1,roughness:.1,color:'#ffffff'})));room.renderer.render(scene,camera);room.renderer.readRenderTargetPixels(target,0,0,64,64,pixels);const metal=sample(32,32);room.renderer.setRenderTarget(null);target.dispose();room.frameDirty=true;return{hole,solid,metal,cutout:mesh.material.alphaTest,opaque:!opaque.transparent&&opaque.alphaTest===0,glass:glass.transparent&&!glass.depthWrite&&glass.opacity<1,smallGeometryKept:mesh.geometry.index.count===6};}""",uri)
    assert result['hole'][2]>100 and result['hole'][0]<15,result
    assert result['solid'][0]>result['solid'][2],result
    assert max(result['metal'][:3])>30,result
    assert result['opaque'] and result['glass'] and result['smallGeometryKept'],result
    print('PASS pixel alpha holes, opaque palette masks, transparent glass, reflective metal and full high-detail geometry',result,flush=True)
    # The actual stock hair has independently authored High and Low models.
    entry=next(e for e in stock_assets.listing()if e['component']=='hair'and e['gender']=='female'and e['baseGame']and e['drawable']==1)
    extracted=stock_assets.extract(entry['id'],server.store_asset_file);payload={'id':extracted['model']['id'],'name':extracted['model']['name'],'gender':'female','assets':extracted['assets'],'variation':extracted['textures'][0]['id']}
    def preview(lod):
     return page.evaluate("""async body=>{const session=await(await fetch('/api/session')).json();const response=await fetch('/api/native-preview',{method:'POST',headers:{'Content-Type':'application/json','X-Clothroom-Token':session.token},body:JSON.stringify(body)});if(!response.ok)throw Error(await response.text());return response.json();}""",dict(payload,lod=lod))
    start=time.monotonic();high=preview('High');cold=time.monotonic()-start;start=time.monotonic();cached=preview('High');warm=time.monotonic()-start;low=preview('Low');h=sum(len(m['indices'])//3 for m in high['meshes']);l=sum(len(m['indices'])//3 for m in low['meshes']);assert h>l and all(m['lod']=='High'for m in high['meshes']) and all(m['lod']=='Low'for m in low['meshes']);assert high==cached
    print('PASS real GTA hair LOD selection:',h,'vs',l,'triangles; native preview cold/warm seconds:',round(cold,3),round(warm,3),flush=True)
    page.locator('[data-tab=character]').click();page.locator('[data-gender=female]').click();wait(page,"clothroom.project.gender==='female'&&document.getElementById('loading-overlay').hidden",180)
    result=stock_assets.thumbnail_source(entry['id'],server.store_asset_file)
    page.evaluate("""async result=>{const room=clothroom.room,item={id:'stock_female_hair',model:result.model.id,sourceName:result.model.name,gender:'female',component:'hair',nativeTextureSource:result.textures[0].id,bound:true,visible:true,colour:'#ffffff'};await room.addItem(item,result.assets);room.frameDirty=true;}""",result)
    page.evaluate("clothroom.room.controls.target.y=1.55;clothroom.room.camera.position.set(0,1.6,-.8);clothroom.room.controls.update();clothroom.room.frameDirty=true");page.wait_for_timeout(100);page.screenshot(path=str(ART/'native-high-hair.png'))
    hair_state=page.evaluate("""()=>{const values=[];clothroom.room.items.get('stock_female_hair').traverse(m=>{if(m.isMesh)values.push({visible:m.visible,normalsOnly:m.userData.normalsOnly,wrapping:m.material.map?.wrapT,alpha:m.material.alphaTest});});return values;}""");assert sum(x['visible']for x in hair_state)==1 and any(x['normalsOnly']for x in hair_state),hair_state;print('PASS hair shader normals-only pass hidden and UV atlas wrapping',hair_state,flush=True)
    for number in (4,5,7):
     entry=next(e for e in stock_assets.listing()if e['component']=='hair'and e['gender']=='female'and e['baseGame']and e['drawable']==number)
     result=stock_assets.thumbnail_source(entry['id'],server.store_asset_file)
     page.evaluate("""async result=>{const room=clothroom.room;room.removeItem('stock_female_hair');const item={id:'stock_female_hair',model:result.model.id,nativeSource:result.model.id,sourceName:result.model.name,gender:'female',component:'hair',nativeTextureSource:result.textures[0].id,bound:true,visible:true,colour:'#ffffff',fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]}};await room.addItem(item,result.assets);room.frameDirty=true;}""",result)
     page.wait_for_timeout(100);page.screenshot(path=str(ART/f'hair-{number}-before.png'))
     state=page.evaluate("""()=>{const values=[];clothroom.room.items.get('stock_female_hair').traverse(m=>{if(m.isMesh&&m.visible)values.push({lod:m.material.userData.sourceLod,blend:m.material.transparent,depth:m.material.depthWrite,alpha:m.material.alphaTest});});return values;}""")
     assert state and all(m['lod']=='High'and not m['blend']and m['depth']and abs(m['alpha']-128/255)<.001 for m in state),state
     print('PASS High hair style',number,'cutout/depth rendering',flush=True)
    assert not errors,errors;browser.close()

  finally:http.shutdown();http.server_close()
if __name__=='__main__':run()
