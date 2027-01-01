"""Render the actual default GTA peds and their native clips into small looping GIFs."""
from pathlib import Path
import base64,io,os,sys,tempfile,threading
from argparse import ArgumentParser
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server
from native_smoke import wait
from playwright.sync_api import sync_playwright
from PIL import Image

parser=ArgumentParser(description=__doc__)
parser.add_argument('--gender',choices=('male','female'))
parser.add_argument('--motion',choices=('arms','idle','walk','run'))
options=parser.parse_args()

def stride_width(image):
 xs=[x for y in range(round(image.height*.64),image.height) for x in range(image.width)
     if image.getpixel((x,y))[0]>65]
 return max(xs)-min(xs) if xs else 0

with tempfile.TemporaryDirectory(prefix='motion-cards-',dir=ROOT/'build')as tmp:
 server.DATA=Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
 http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-unsafe-swiftshader','--use-angle=swiftshader']);page=browser.new_page(viewport={'width':1440,'height':1000});page.goto(url);wait(page,'window.clothroom',180)
   target=ROOT/'app/media/motions';target.mkdir(parents=True,exist_ok=True)
   for gender in ([options.gender] if options.gender else ('male','female')):
    page.locator('[data-gender='+gender+']').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
    for motion in ([options.motion] if options.motion else ('arms','idle','walk','run')):
     page.locator('[data-motion='+motion+']').click();wait(page,"document.getElementById('loading-overlay').hidden",180)
     preview=page.evaluate("""async motion=>{
      const T=await import('three'),{clone}=await import('three/addons/utils/SkeletonUtils.js'),r=clothroom.room,model=clone(r.character),scene=new T.Scene(),material=new T.MeshBasicMaterial({color:'#79b9f6',side:T.DoubleSide});
      scene.background=new T.Color('#14213c');scene.add(model);model.traverse(m=>{if(m.isMesh){m.material=material;m.visible=!m.userData.normalsOnly&&m.userData.component!=='hair';}});
      const mixer=new T.AnimationMixer(model);if(r.action){const action=mixer.clipAction(r.action.getClip());action.reset().play();}
      const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});renderer.setSize(128,160);renderer.setPixelRatio(1);renderer.outputColorSpace=T.SRGBColorSpace;
      model.updateMatrixWorld(true);const box=new T.Box3().setFromObject(model),center=box.getCenter(new T.Vector3()),height=Math.max(box.getSize(new T.Vector3()).y,1.5),camera=new T.PerspectiveCamera(35,.8,.01,50),side=['walk','run'].includes(motion);camera.position.copy(center).add(new T.Vector3(side?4:0,.08,side?.45:4));camera.lookAt(center);const results=[];const duration=r.action?.getClip().duration||1.5;
      if(motion!=='arms'&&!r.action)throw Error('No active '+motion+' clip');
      for(let i=0;i<24;i++){if(r.action)mixer.setTime(i/24*duration);model.updateMatrixWorld(true);renderer.render(scene,camera);results.push(renderer.domElement.toDataURL('image/png').split(',')[1]);}renderer.dispose();material.dispose();return {frames:results,duration,dictionary:r.action?.getClip().userData?.dictionary};
     }""",motion)
     images=[Image.open(io.BytesIO(base64.b64decode(frame))).convert('RGB')for frame in preview['frames']]
     if motion=='walk':
      first=max(range(len(images)),key=lambda index:stride_width(images[index]))
      images=images[first:]+images[:first]
     images[0].save(target/(gender+'-'+motion+'.png'))
     duration=[max(10,round((index+1)*preview['duration']*100/24)*10-round(index*preview['duration']*100/24)*10) for index in range(24)]
     images[0].save(target/(gender+'-'+motion+'.gif'),save_all=True,append_images=images[1:],duration=duration,loop=0,optimize=True)
     print(gender,motion,'rendered',preview['dictionary'],preview['duration'],flush=True)
   browser.close()
 finally:http.shutdown();http.server_close()
