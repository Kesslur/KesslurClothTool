"""Actual D3D11 material pixels and original DDS inputs; no visible windows."""
import pathlib,sys,tempfile,json,subprocess,struct
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/python')]
from PIL import Image
import preview_packet
ART=ROOT/'tests/artifacts';identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]
with tempfile.TemporaryDirectory(dir=ROOT/'build')as tmp:
 folder=pathlib.Path(tmp);g=folder/'quad.bin';source={'positions':[-.9,-.9,0,.9,-.9,0,.9,.9,0,-.9,.9,0],'normals':[0,0,1]*4,'tangents':[1,0,0,1]*4,'uvs':[0,1,1,1,1,0,0,0],'uvs1':[0,0]*4,'indices':[0,1,2,0,2,3],'gtaColour0':[1,1,0,1]*4}
 def geometry():g.write_bytes(preview_packet.encode(source,lambda *a:None))
 geometry();diffuse=folder/'diffuse.dds';Image.new('RGBA',(16,16),(204,51,26,64)).save(diffuse,pixel_format='DXT5');normal=folder/'normal.dds';Image.new('RGBA',(16,16),(128,128,255,255)).save(normal,pixel_format='DXT5');detail=folder/'detail.dds';Image.new('RGBA',(16,16),(200,100,255,255)).save(detail,pixel_format='DXT5')
 material={'colour':[1,1,1,1],'roughness':.8,'metalness':0,'opacity':1,'alphaTest':0,'normalScale':[1,1],'transparent':False,'side':2,'wireframe':False,'gta':{'name':'ped','family':'surface','parameters':{},'samplers':{'DiffuseSampler':{'resource':'diffuse','srgb':False}}}}
 data={'width':128,'height':128,'geometry':{'g':str(g)},'textures':{'diffuse':str(diffuse),'normal':str(normal),'detail':str(detail)},'meshes':[{'id':'q','geometry':'g','castShadow':True,'material':material}],'pose':{'viewProjection':identity,'camera':[0,0,3],'lightDirection':[0,0,1],'debugMode':1,'meshes':{'q':{'world':identity}}}}
 fixture=folder/'fixture.json';records={}
 def render(label):
  fixture.write_text(json.dumps(data));image=ART/('gta-'+label+'.png');command=[str(ROOT/'tools/desktop/publish/KesslurClothTool.Desktop.exe')]if '--published'in sys.argv else[str(ROOT/'build/dotnet-sdk/dotnet.exe'),str(ROOT/'tools/desktop/bin/Debug/net8.0-windows/KesslurClothTool.Desktop.dll')];result=subprocess.run([*command,'--render-test',str(fixture),str(image),'--warp'],capture_output=True,text=True,timeout=45)
  assert result.returncode==0,pathlib.Path(tempfile.gettempdir(),'KesslurClothTool-desktop-error.txt').read_text()+result.stderr
  pixel=Image.open(image).getpixel((64,64));records[label]=list(pixel);return pixel
 base=render('opaque-packed-alpha');assert base[0]>170 and base[1]<70,base
 game=material['gta'];game['family']='hair';game['name']='ped_hair_cutout_alpha';assert render('hair-cutout')[0]<30
 Image.new('RGBA',(16,16),(204,51,26,255)).save(diffuse,pixel_format='DXT5');material['colour']=[0,1,0,1];pixel=render('hair-packed-dye');assert pixel[1]>170 and pixel[0]<5,pixel
 game['family']='surface';game['name']='normal_spec_detail';material['colour']=[1,1,1,1];game['samplers']['BumpSampler']={'resource':'normal','srgb':False};data['pose']['debugMode']=2;before=render('normal-rg-reconstruction');assert abs(before[0]-128)<8 and before[2]>245,before
 game['samplers']['DetailSampler']={'resource':'detail','srgb':False};game['parameters']['detailSettings']=[0,.5,3,3];after=render('detail-normal');assert abs(after[0]-before[0])>20,(before,after)
 game['samplers']['SpecSampler']={'resource':'diffuse','srgb':False};data['pose']['debugMode']=3;pixel=render('packed-spec-channels');assert pixel[0]>170 and pixel[1]<70,pixel
 palette=folder/'palette.dds';im=Image.new('RGBA',(2,1),(255,0,0,255));im.putpixel((1,0),(0,0,255,255));im.save(palette);data['textures']['palette']=str(palette);game['samplers']['TextureSamplerDiffPal']={'resource':'palette','srgb':True};data['pose']['debugMode']=1;source['gtaColour0']=[1,1,1/255,1]*4;geometry();pixel=render('palette-index');assert pixel[2]>15 and pixel[0]<5,pixel
 game['samplers'].pop('TextureSamplerDiffPal');game['samplers'].pop('BumpSampler');game['samplers'].pop('DetailSampler');game['samplers'].pop('SpecSampler');game['parameters']={'specularIntensityMult':[0,0,0,0]};data['pose']['debugMode']=0;dark=render('specular-zero');game['parameters']['specularIntensityMult']=[10,0,0,0];bright=render('specular-enabled');assert sum(bright[:3])>sum(dark[:3])+10,(dark,bright)
 game['family']='emissive';game['name']='emissive';game['parameters']={'emissiveMultiplier':[3,0,0,0]};emissive=render('emissive');assert sum(emissive[:3])>sum(dark[:3]),(emissive,dark)
 game['family']='surface';game['name']='normal_spec';game['parameters']={'specularIntensityMult':[0,0,0,0]};data['pose']['lightDirection']=[0,0,-1];before=render('no-local-lights');data['pose']['lights']=[{'position':[0,0,2],'colour':[0,1,0],'intensity':1,'range':5,'exponent':1,'type':1}];after=render('original-point-light');assert after[1]>before[1]+20,(before,after)

 # Refraction samples the opaque HDR scene, and surface overrides remain editable.
 data['pose'].pop('lights',None);data['pose']['lightDirection']=[0,0,1];game['family']='glass';game['name']='glass_env';game['parameters']={};material['colour']=[1,0,0,1];material['opacity']=.2
 back={'id':'background','geometry':'g','castShadow':False,'material':{'colour':[0,0,1,1],'roughness':1,'metalness':0,'opacity':1,'alphaTest':0,'normalScale':[1,1],'transparent':False,'side':2,'wireframe':False}}
 data['meshes']=[back,data['meshes'][0]];matrix=identity.copy();matrix[14]=.5;data['pose']['meshes']['background']={'world':matrix}
 glass=render('glass-background');assert glass[2]>glass[0] and glass[2]>90,glass
 game['previewSurface']='opaque';opaque=render('glass-opaque-override');assert opaque[0]>opaque[2],opaque;game.pop('previewSurface')
 game['family']='mirror';game['name']='mirror_default';material['opacity']=1;mirror=render('planar-mirror');assert mirror[2]>mirror[0],mirror
 status=json.loads((ART/'gta-planar-mirror.png.json').read_text())['materialStatus'];assert status['planarMirrors']==1,status
 # The source no-specular flag suppresses only the light's specular term.
 data['meshes']=[data['meshes'][1]];game['family']='surface';game['name']='normal_spec';material['colour']=[0,0,0,1];game['parameters']={'specularIntensityMult':[10,0,0,0]};data['pose']['lightDirection']=[0,0,-1];data['pose']['lights']=[{'position':[0,0,2],'colour':[1,1,1],'intensity':2,'range':5,'exponent':1,'type':1,'flags':0}];spec=render('local-specular');data['pose']['lights'][0]['flags']=8192;no_spec=render('local-no-specular');assert sum(spec[:3])>sum(no_spec[:3])+30,(spec,no_spec)
 # Inactive source lights do not illuminate the piece.
 material['colour']=[1,1,1,1];game['parameters']={'specularIntensityMult':[0,0,0,0]};data['pose']['lights'][0]['flags']=0;data['pose']['lights'][0]['timeFlags']=1<<0;data['pose']['hour']=12;day=render('light-hour-inactive');data['pose']['hour']=0;night=render('light-hour-active');assert sum(night[:3])>sum(day[:3])+20,(day,night)
 (ART/'gta-shader-pixels.json').write_text(json.dumps(records,indent=2));print('PASS native GTA DDS, alpha semantics, packed hair dye, tangent/RG normals, detail, specular masks, palettes, emissive and source point lights',records,flush=True)
