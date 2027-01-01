import pathlib,sys,json,tempfile,subprocess,math
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/python')]
from PIL import Image,ImageChops,ImageStat
import preview_packet
identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]
with tempfile.TemporaryDirectory(dir=ROOT/'build')as tmp:
 folder=pathlib.Path(tmp);geometry=folder/'quad.bin';geometry.write_bytes(preview_packet.encode({'positions':[-1,-1,0,1,-1,0,1,1,0,-1,1,0],'normals':[0,0,1]*4,'uvs':[0,1,1,1,1,0,0,0],'indices':[0,1,2,0,2,3]},lambda *a:None));report={}
 for name in ['tl_V_Michael_dresses','km_v_m_outerwear','km_v_m_golfjersey']:
  texture=next(p for p in (ROOT/'workspace/michael-room').glob('*.dds')if p.stem.lower()==name.lower());source=folder/'fixture.json';output=ROOT/'tests/artifacts'/('dds-reference-'+name+'.png');source.write_text(json.dumps({'width':256,'height':256,'geometry':{'g':str(geometry)},'textures':{'t':str(texture)},'meshes':[{'id':'q','geometry':'g','castShadow':False,'material':{'colour':[1,1,1,1],'roughness':1,'metalness':0,'opacity':1,'alphaTest':0,'normalScale':[1,1],'transparent':False,'side':2,'wireframe':False,'gta':{'name':'default','family':'surface','samplers':{'DiffuseSampler':{'resource':'t','srgb':False}}}}}],'pose':{'debugMode':1,'camera':[0,0,3],'viewProjection':identity,'meshes':{'q':{'world':identity}}}}));result=subprocess.run([str(ROOT/'build/dotnet-sdk/dotnet.exe'),str(ROOT/'tools/desktop/bin/Debug/net8.0-windows/KesslurClothTool.Desktop.dll'),'--render-test',str(source),str(output),'--warp'],capture_output=True,timeout=45);assert result.returncode==0,pathlib.Path(tempfile.gettempdir(),'KesslurClothTool-desktop-error.txt').read_text()
  reference=Image.open(texture).convert('RGB').resize((256,256),Image.Resampling.BILINEAR);reference.save(str(output)+'.reference.png');actual=Image.open(output).convert('RGB');difference=ImageStat.Stat(ImageChops.difference(reference,actual)).mean;assert max(difference)<15,(name,difference);report[name]=difference
 (ROOT/'tests/artifacts/gta-dds-reference.json').write_text(json.dumps(report,indent=2));print('PASS real wardrobe DDS color/orientation vs independent Pillow decoding',report,flush=True)
