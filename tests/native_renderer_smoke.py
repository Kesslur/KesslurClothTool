"""Real D3D11 rasterization, offscreen WARP, without opening a visible window."""
import sys,json,pathlib,subprocess,tempfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import preview_packet
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'vendor/python'))
from PIL import Image
ROOT=pathlib.Path(__file__).resolve().parents[1];ART=ROOT/'tests/artifacts'
identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]
with tempfile.TemporaryDirectory(dir=ROOT/'build')as tmp:
 folder=pathlib.Path(tmp);g=folder/'triangle.bin';g.write_bytes(preview_packet.encode({'positions':[-.8,-.8,0,0,.8,0,.8,-.8,0],'normals':[0,0,1]*3,'indices':[0,1,2]},lambda *args:None))
 data={'width':256,'height':256,'geometry':{'g':str(g)},'meshes':[{'id':'triangle','geometry':'g','castShadow':True,'material':{'colour':[1,.01,.01,1],'roughness':.8,'metalness':0,'opacity':1,'alphaTest':0,'normalScale':[1,1],'transparent':False,'side':2,'wireframe':False}}],'pose':{'viewProjection':identity,'camera':[0,0,3],'meshes':{'triangle':{'world':identity}}}}
 source=folder/'test.json';source.write_text(json.dumps(data));image=ART/'directx-triangle.png';result=subprocess.run([*([str(ROOT/'tools/desktop/publish/KesslurClothTool.Desktop.exe')]if '--published'in sys.argv else[str(ROOT/'build/dotnet-sdk/dotnet.exe'),str(ROOT/'tools/desktop/bin/Debug/net8.0-windows/KesslurClothTool.Desktop.dll')]),'--render-test',str(source),str(image),'--warp'],capture_output=True,text=True,timeout=45)
 if result.returncode:raise AssertionError(pathlib.Path(tempfile.gettempdir(),'KesslurClothTool-desktop-error.txt').read_text()+result.stderr)
 pixel=Image.open(image).getpixel((128,128));assert pixel[0]>pixel[1]*1.5 and pixel[0]>90,pixel
 print('PASS real DirectX 11 offscreen rasterization',pixel,json.loads(pathlib.Path(str(image)+'.json').read_text()),flush=True)

 # Cutout textures preserve holes; GPU skinning moves vertices using the supplied palette.
 texture=folder/'cutout.png';im=Image.new('RGBA',(16,16),(255,20,20,255));im.paste((0,0,0,0),(5,5,11,11));im.save(texture)
 quad={'positions':[-.8,-.8,0,.8,-.8,0,.8,.8,0,-.8,.8,0],'normals':[0,0,1]*4,'uvs':[0,1,1,1,1,0,0,0],'indices':[0,1,2,0,2,3],'joints':[0,0,0,0]*4,'weights':[1.,0,0,0]*4};g.write_bytes(preview_packet.encode(quad,lambda *args:None));data['textures']={'t':str(texture)};mat=data['meshes'][0]['material'];mat['map']='t';mat['colour']=[1,1,1,1];mat['alphaTest']=.5
 def render(name):
  source.write_text(json.dumps(data));out=ART/name;result=subprocess.run([*([str(ROOT/'tools/desktop/publish/KesslurClothTool.Desktop.exe')]if '--published'in sys.argv else[str(ROOT/'build/dotnet-sdk/dotnet.exe'),str(ROOT/'tools/desktop/bin/Debug/net8.0-windows/KesslurClothTool.Desktop.dll')]),'--render-test',str(source),str(out),'--warp'],capture_output=True,text=True,timeout=45);assert result.returncode==0,result.stderr;return Image.open(out)
 image=render('directx-cutout.png');hole=image.getpixel((128,128));solid=image.getpixel((60,128));assert hole[0]<30 and solid[0]>90,(hole,solid)
 bone=identity.copy();bone[12]=.65;data['pose']['bones']={'s':bone};data['pose']['meshes']['triangle'].update({'skin':'s','bind':identity,'bindInverse':identity});mat['map']=None;image=render('directx-skin.png');left=image.getpixel((60,128));right=image.getpixel((225,128));assert left[0]<30 and right[0]>90,(left,right)
 print('PASS native alpha cutouts and GPU skinning',flush=True)
