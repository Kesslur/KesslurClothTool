"""Optional local Blender import adapter. Embedded .blend scripts are disabled."""
from pathlib import Path
import json,os,shutil,subprocess,uuid

BLENDER_MODELS={'.blend','.usd','.usda','.usdc','.usdz','.abc'}

SCRIPT=r'''
import bpy,sys,json,os
request=json.load(open(sys.argv[sys.argv.index('--')+1],encoding='utf-8'))
source=request['source'];suffix=os.path.splitext(source)[1].lower()
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
if suffix=='.blend':bpy.ops.wm.open_mainfile(filepath=source,load_ui=False,use_scripts=False)
elif suffix in {'.usd','.usda','.usdc','.usdz'}:bpy.ops.wm.usd_import(filepath=source)
elif suffix=='.abc':bpy.ops.wm.alembic_import(filepath=source,as_background_job=False)
elif suffix=='.fbx':bpy.ops.import_scene.fbx(filepath=source)
elif suffix=='.obj':bpy.ops.wm.obj_import(filepath=source)
elif suffix=='.ply':bpy.ops.wm.ply_import(filepath=source)
elif suffix=='.stl':bpy.ops.wm.stl_import(filepath=source)
elif suffix=='.dae':bpy.ops.wm.collada_import(filepath=source)
else:raise RuntimeError('Unsupported Blender import format')
for obj in list(bpy.context.scene.objects):
 if obj.type not in {'MESH','ARMATURE','EMPTY'}:bpy.data.objects.remove(obj,do_unlink=True)
bpy.ops.export_scene.gltf(filepath=request['output'],export_format='GLB',export_animations=True,export_apply=False)
'''

class BlenderUnavailable(ValueError):
 pass

def locate(data):
 settings=Path(data)/'editor-settings.json'
 if settings.exists():
  value=json.loads(settings.read_text('utf-8')).get('blender')
  if value and Path(value).is_file():return Path(value)
 value=shutil.which('blender')
 if value:return Path(value)
 for root in [Path('C:/Program Files/Blender Foundation'),Path('C:/Program Files (x86)/Blender Foundation')]:
  candidates=sorted(root.glob('Blender*/blender.exe'),reverse=True)
  if candidates:return candidates[0]
 return None

def configure(data,value):
 file=Path(value).expanduser().resolve()
 if not file.is_file()or file.name.lower()!='blender.exe':raise ValueError('Choose the blender.exe from your local Blender installation')
 (Path(data)/'editor-settings.json').write_text(json.dumps({'blender':str(file)}),'utf-8');return {'path':str(file)}

def convert(data,record,assets,path,store):
 blender=locate(data)
 if blender is None:raise BlenderUnavailable('Set the path to a local Blender installation in Project tools to import BLEND, USD or Alembic.')
 folder=Path(data)/'blender-import'/uuid.uuid4().hex;folder.mkdir(parents=True,exist_ok=True)
 from archives import clean_path
 allowed=BLENDER_MODELS|{'.fbx','.dae','.stl','.ply','.obj','.mtl','.png','.jpg','.jpeg','.webp','.dds','.tga','.tif','.tiff','.exr','.bin','.gltf','.glb'}
 inputs=folder/'input';inputs.mkdir()
 def stage(a):
  target=inputs/clean_path(a.get('sourcePath') or a['name'])
  target.parent.mkdir(parents=True,exist_ok=True)
  shutil.copy2(path(a['id']),target)
  return target
 for a in assets:
  if a['id']!=record['id'] and Path(a['name']).suffix.lower()in allowed:stage(a)
 source=stage(record);output=folder/'converted.glb';script=folder/'convert.py';script.write_text(SCRIPT,'utf-8');request=folder/'request.json';request.write_text(json.dumps({'source':str(source),'output':str(output)}),'utf-8')
 process=subprocess.run([str(blender),'--factory-startup','--background','--disable-autoexec','--python',str(script),'--',str(request)],capture_output=True,text=True,timeout=300,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 if process.returncode or not output.is_file():raise ValueError('Blender could not import the model: '+(process.stderr or process.stdout)[-1200:])
 result=store(Path(record['name']).stem+'.glb',output);result['sourcePath']=record.get('sourcePath',record['name']);result['resourceName']=record.get('resourceName');return result
