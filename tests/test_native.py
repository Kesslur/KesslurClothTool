import io,json,pathlib,struct,subprocess,sys,tempfile,unittest,zipfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import native_assets as native
from archives import read_archive,clean_path
from PIL import Image
ROOT=pathlib.Path(__file__).resolve().parents[1]
class NativeTests(unittest.TestCase):
 def test_auto_rig_top_clearance_preserves_layer_spacing(self):
  import numpy as np
  from model_tools import imported_top_clearance

  def panel(depth):
   return {'positions':[-.16,depth,.14,.16,depth,.14,-.16,depth,.40,.16,depth,.40],
           'indices':[0,1,2,1,3,2]}

  body=[panel(.12),panel(-.08)]
  layers=[panel(.09),panel(.11),panel(-.10)]
  fitted=imported_top_clearance(layers,body)
  self.assertIsNotNone(fitted)
  inner,outer,back=(np.asarray(part).reshape(-1,3) for part in fitted)
  self.assertTrue(np.all(outer[:,1]>.12))
  np.testing.assert_allclose(outer[:,1]-inner[:,1],.02)
  np.testing.assert_allclose(back,np.asarray(layers[2]['positions']).reshape(-1,3))
  self.assertIsNone(imported_top_clearance([panel(.16),panel(-.12)],body))

 def test_auto_rig_honors_authored_sleeve_boundary(self):
  import numpy as np
  from model_tools import limit_transferred_arm_weights

  names=['SKEL_Spine2','SKEL_R_UpperArm','RB_R_ArmRoll']
  vertices=np.array([[.22,0,.30],[.45,0,.20],[.24,0,.32]],dtype=np.float32)
  values=np.array([[.15,.46,.39],[.02,.50,.48],[0,1,0]],dtype=np.float32)
  reference=np.array([[.17,0,.30],[.42,0,.25]],dtype=np.float32)
  joints=np.array([[0],[1]])
  count=limit_transferred_arm_weights(values,vertices,np.array([0,0,1,2]),
                                      [0,0,1,.30],reference,joints,np.ones((2,1)),np.arange(3),names)
  self.assertEqual(count,2)
  np.testing.assert_allclose(values.sum(axis=1),1,atol=1e-6)
  self.assertAlmostEqual(float(values[0,1:].sum()),.025,places=6)
  np.testing.assert_allclose(values[1],[.02,.50,.48])
  self.assertAlmostEqual(float(values[2,0]),.675,places=6)

 def test_psk_armor_keeps_connected_panels_on_their_authored_side(self):
  from psk_armor import armor_regions

  def chunk(name, records):
   return struct.pack('<20siii',name,0,len(records[0]) if records else 0,len(records))+b''.join(records)

  coordinates=[(x,y,z) for x in (0,29,-29) for y,z in ((0,140),(2,139),(0,139))]
  binary=chunk(b'ACTRHEAD',[])+chunk(b'PNTS0000',[struct.pack('<3f',*vertex) for vertex in coordinates])
  binary+=chunk(b'VTXW0000',[struct.pack('<H14x',i) for i in range(9)])
  binary+=chunk(b'FACE0000',[struct.pack('<3H6x',i,i+1,i+2) for i in range(0,9,3)])
  binary+=chunk(b'REFSKELT',[struct.pack('<64s56x',name) for name in (b'spine_2',b'upperarm_LE',b'upperarm_RI')])
  binary+=chunk(b'RAWWEIGHTS',[struct.pack('<fii',1,i,i//3) for i in range(9)])
  with tempfile.TemporaryDirectory() as directory:
   path=pathlib.Path(directory)/'armor.psk'
   path.write_bytes(binary)
   self.assertEqual(armor_regions(path).tolist(),[0,0,0,1,1,1,2,2,2])
   path.write_bytes(binary[:-1])
   with self.assertRaisesRegex(ValueError,'Invalid PSK mesh chunk'):
    armor_regions(path)

 def test_auto_rig_welds_material_seams_and_preserves_target_bones(self):
  from model_tools import transferred_weights
  points=[[-.02,0,0],[0,0,0],[0,.015,0],[0,0,0],[.02,0,0],[0,.015,0]]
  indices=[0,1,2,3,4,5]
  weights=transferred_weights(points,indices,[points[0],points[4]],[[0],[1]],[[1],[1]],[7,12],16)
  self.assertEqual(weights[1],weights[3])
  self.assertEqual(weights[2],weights[5])
  self.assertEqual({bone for row in weights for bone,value in row if value>0},{7,12})
  for row in weights:self.assertAlmostEqual(sum(value for _,value in row),1,places=5)

 def test_freemode_auto_rig_keeps_stock_skeleton_indices(self):
  from unittest.mock import patch
  import model_tools

  folder=native.DEFAULTS/'male'
  source=next(folder.glob('jbib_000_*.ydd.xml'))
  target=native.ET.parse(next(folder.glob('mp_*_freemode_01.yft.xml')))
  bones=target.findall('Drawable/Skeleton/Bones/Item')
  index=next(i for i,bone in enumerate(bones) if bone.findtext('Name')=='SKEL_Spine3')
  data={'skeleton':[{'tag':native.integer(bones[index],'Tag')}]}
  with tempfile.TemporaryDirectory() as directory, \
       patch.object(model_tools,'body_vertices',return_value=(data,[[0,0,0]],[[0]],[[1]])), \
       patch.object(model_tools,'transferred_weights',side_effect=lambda points,*_: [[(index,1)]]*len(points)):
   output=pathlib.Path(directory)/'rigged.ydd.xml'
   model_tools.rig_or_fit(source,output,{'action':'auto-rig'},{'component':'task'},{'gender':'male'})
   for _,geometry in model_tools.tools.geometries(native.ET.parse(output)):
    self.assertEqual([int(value) for value in geometry.findtext('BoneIDs').split(',')],list(range(len(bones))))
    rows,offsets=model_tools.tools.geometry_rows(geometry)
    self.assertTrue(all(row[offsets['BlendIndices']]==index for row in rows))

 def test_chest_transfer_preserves_panel_ease_and_collar(self):
  from unittest.mock import patch
  import numpy as np
  import model_tools

  points=np.array([[.09,-.18,.34],[.09,-.18,.54],[.09,.12,.34]])
  normals=np.array([[0,-1,0],[0,-1,0],[0,1,0]],dtype=float)

  def body(gender,parts):
   return {'meshes':[{'component':'uppr','gender':gender}]}

  def extents(samples,meshes,axis,side):
   depth=np.where((meshes[0]['gender']=='female')&(samples[:,2]<.48),.16,.11)
   return iter(depth if side==-1 else np.full(len(samples),.10))

  with patch.object(native,'body_character',side_effect=body), \
       patch.object(native,'appearance_defaults',return_value={'female':{'uppr':0},'male':{'uppr':0}}), \
       patch.object(model_tools,'wardrobe_guide',return_value=None), \
       patch.object(model_tools,'surface_extents',side_effect=extents):
   deform=model_tools.torso_transfer('female','male')
   fitted=np.asarray(deform(points,normals,[]))
   fuller=model_tools.torso_transfer('male','female')
   close_panel=points.copy()
   close_panel[0,1]=-.12
   angled=normals.copy()
   angled[0]=[0,-.45,.893]
   expanded=np.asarray(fuller(close_panel,angled,[]))
  np.testing.assert_allclose(fitted,[[.09,-.13,.34],[.09,-.18,.54],[.09,.12,.34]])
  np.testing.assert_allclose(expanded,[[.09,-.176,.34],[.09,-.18,.54],[.09,.12,.34]])

 def test_boot_allowance_depends_on_each_ankle_opening(self):
  from unittest.mock import patch
  import numpy as np
  import model_tools

  slim=np.column_stack((np.linspace(-.22,-.13,8),np.full(8,-.09),np.full(8,-.91)))
  roomy=np.column_stack((np.linspace(.07,.25,8),np.full(8,-.09),np.full(8,-.91)))
  with patch.object(model_tools,'wardrobe_guide',return_value=(lambda points,*_:np.zeros(len(points)),lambda _:None)):
   deform=model_tools.legwear_transfer('male','female')

  drawable=np.concatenate((slim,roomy))
  deform.prepare(drawable)
  # A lower-detail material section only contains one point from each leg.
  section=np.array([slim[3],roomy[3]])
  fitted=np.asarray(deform(section,[],[]))
  np.testing.assert_allclose(fitted-section,[[0,0,0],[0,-.024,0]])
  deform.prepare(slim)
  np.testing.assert_array_equal(deform(section,[],[]),section)

 def test_default_body_variants_and_hidden_base_clothes(self):
  catalog=native.body_catalog('male');self.assertIn(15,catalog['uppr'])
  original=json.loads((native.DEFAULTS/'male'/'character.json').read_text('utf-8'))
  changed=native.body_character('male',{'uppr':15,'jbib':-1})
  self.assertEqual(changed['skeleton'],original['skeleton'])
  self.assertFalse(any(m['component']=='jbib'for m in changed['meshes']))
  self.assertNotEqual([m['positions']for m in changed['meshes']if m['component']=='uppr'],[m['positions']for m in original['meshes']if m['component']=='uppr'])
  with self.assertRaises(ValueError):native.body_character('female',{'uppr':10000})
  with self.assertRaises(ValueError):native.body_character('male',{'head':-1})
 def test_facial_influences_match_stable_tags(self):
  native.ensure_defaults()
  for gender in ('male','female'):
   data=json.loads((native.DEFAULTS/gender/'character.json').read_text('utf-8'))
   head=next(m for m in data['meshes']if m['component']=='head')
   tags={data['skeleton'][j]['tag']for j,w in zip(head['joints'],head['weights'])if w>0}
   for tag in (25260,27474,46240):self.assertIn(tag,tags)
 def test_genuine_default_models(self):
  for gender in ('male','female'):
   data=json.loads((native.DEFAULTS/gender/'character.json').read_text('utf-8'));self.assertEqual(len(data['skeleton']),128);self.assertGreater(sum(len(m['positions'])for m in data['meshes']),10000);self.assertTrue(all(any(c['name']==name for c in data['animations'])for name in ('idle','walk','run','wave','dance')))
 def test_native_model_and_texture_roundtrip(self):
  folder=native.DEFAULTS/'male';model=folder/'jbib_000_u.ydd';texture=folder/'jbib_diff_000_a_uni.ytd'
  with tempfile.TemporaryDirectory()as tmp:
   tmp=pathlib.Path(tmp);png=tmp/'blue.png';Image.new('RGBA',(32,32),(0,0,255,255)).save(png)
   skeleton=native.read_skeleton(folder/'mp_m_freemode_01.yft.xml');before=native.model_meshes(folder/'jbib_000_u.ydd.xml',folder,skeleton);edits=[m['positions'][:]for m in before];edits[0][0]+=.02
   output,textures=native.bake_model(model,model.name,tmp/'build','male',[{'id':'texture','name':texture.name,'path':str(texture)}],edits,{'position':[.025,0,0],'rotation':[0,0,0],'scale':[1,1,1]},png)
   self.assertEqual(output[:4],b'RSC7');compiled=tmp/'edited.ydd';compiled.write_bytes(output);native.bridge('decode',compiled,tmp/'check');after=native.model_meshes(tmp/'check'/'edited.ydd.xml',folder,skeleton)
   self.assertEqual(len(before),len(after));self.assertEqual(before[0]['indices'],after[0]['indices']);self.assertEqual(before[0]['joints'],after[0]['joints']);self.assertAlmostEqual(before[0]['positions'][0]+.045,after[0]['positions'][0],places=5)
   for a,b in zip(before[0]['weights'],after[0]['weights']):self.assertAlmostEqual(a,b,places=5)
   ytd=tmp/'edited.ytd';ytd.write_bytes(textures['texture']);native.bridge('decode',ytd,tmp/'texture-check');dds=list((tmp/'texture-check').glob('*.dds'))[0]
   with Image.open(dds)as image:self.assertEqual(image.size,(32,32));r,g,b,a=image.convert('RGBA').getpixel((0,0));self.assertLess(r,10);self.assertLess(g,10);self.assertGreater(b,245)
   self.assertEqual(struct.unpack_from('<I',dds.read_bytes(),28)[0],6)
 def test_new_addon_collection_metadata_roundtrip(self):
  from pack_builder import build_collections
  import hashlib,xml.etree.ElementTree as ET
  folder=native.DEFAULTS/'male';paths={};assets=[];items=[]
  for slot,component in [('tops','jbib'),('legs','lowr'),('feet','feet')]:
   model=next(folder.glob(component+'_000_*.ydd'));texture=next(folder.glob(component+'_diff_000_a*.ytd'))
   for path in (model,texture):
    identity=hashlib.sha256(path.read_bytes()).hexdigest();paths[identity]=path;assets.append({'id':identity,'name':path.name})
   identity=hashlib.sha256(model.read_bytes()).hexdigest();items.append({'id':component,'name':component,'slot':slot,'model':identity,'nativeSource':identity,'gender':'male','fit':{}})
  project={'name':'Native addon test','assets':assets,'items':items,'gender':'male'}
  with tempfile.TemporaryDirectory()as tmp:
   tmp=pathlib.Path(tmp)
   def bake(item,project):
    source=paths[item['nativeSource']];companions=[dict(a,path=str(paths[a['id']]))for a in native.companion_textures(source.name,assets)];return native.bake_model(source,source.name,tmp/item['id'],'male',companions,None,{})
   files,names=build_collections(project,items,lambda identity:paths[identity],bake,tmp/'pack');self.assertEqual(len(names),1);catalog=json.loads(files['clothing-catalog.json']);self.assertEqual(len(catalog),3);self.assertEqual({entry['component']for entry in catalog},{4,6,11})
   ymts=[(name,data)for name,data in files.items()if name.endswith('.ymt')];self.assertEqual(len(ymts),1);name,data=ymts[0];path=tmp/pathlib.Path(name).name;path.write_bytes(data);native.bridge('decode',path,tmp/'metadata-check');root=ET.parse(tmp/'metadata-check'/(path.name+'.xml')).getroot();self.assertEqual(root.tag,'CPedVariationInfo');self.assertEqual(len(root.findall('aComponentData3/Item')),3);self.assertEqual(len(root.findall('compInfos/Item')),3)
 def test_exported_integrated_footwear_pairs_only_boot_pants(self):
  from pack_footwear import PAIR_FILE, RUNTIME, build
  import xml.etree.ElementTree as ET
  project={'id':'integrated-boots','items':[
   {'id':'boots','nativeSource':'pants','integratedFootwear':True},
   {'id':'ordinary','nativeSource':'regular-pants'}]}
  pants={'id':'boots','gender':'male','collection':'pants_collection','drawable':9,'component':4,'prop':False}
  ordinary=pants|{'id':'ordinary','drawable':12}
  outfits=[{'items':[dict(pants)]}]
  with tempfile.TemporaryDirectory() as tmp:
   folder=pathlib.Path(tmp)
   files,resources=build(project,[pants,ordinary],outfits,['pants_collection'],folder)
   carrier,runtime=resources
   self.assertEqual(runtime,RUNTIME)
   self.assertIn(f'{runtime}/client.lua',files)
   hidden={'collection':carrier,'drawable':0,'texture':0}
   self.assertEqual(json.loads(files[f'{carrier}/{PAIR_FILE}']),{'pairs':[
    {'model':'mp_m_freemode_01','collection':'pants_collection','drawable':9,'footwear':hidden}]})
   self.assertEqual(outfits[0]['items'][0]['integratedFootwear'],hidden)
   self.assertNotIn('integratedFootwear',ordinary)
   for name,data in files.items():
    if not name.endswith(('.ymt','.ytd')):continue
    source=folder/pathlib.Path(name).name
    source.write_bytes(data)
    native.bridge('decode',source,folder/'verify')
   ymt=next((folder/'verify').glob('*.ymt.xml'))
   info=ET.parse(ymt).getroot()
   self.assertEqual(info.findtext('availComp').split()[6],'0')
   self.assertEqual(len(info.findall('.//aDrawblData3/Item/aTexData/Item')),1)
   with Image.open(next((folder/'verify').rglob('*.dds'))) as image:
    self.assertEqual(image.convert('RGBA').getchannel('A').getextrema(),(0,0))
 def test_zip_and_7z_extraction(self):
  with tempfile.TemporaryDirectory()as tmp:
   tmp=pathlib.Path(tmp);fixture=tmp/'fixture';(fixture/'stream'/'[male]').mkdir(parents=True);(fixture/'fxmanifest.lua').write_text("fx_version 'cerulean'\ngame 'gta5'\n");(fixture/'stream'/'[male]'/'test.ydd').write_bytes(b'clothing-fixture')
   z=tmp/'pack.zip'
   with zipfile.ZipFile(z,'w')as archive:
    for f in fixture.rglob('*'):
     if f.is_file():archive.write(f,'pack/'+f.relative_to(fixture).as_posix())
   zip_entries=dict(read_archive(z,'.zip'));self.assertEqual(zip_entries['pack/stream/[male]/test.ydd'],b'clothing-fixture')
   seven=tmp/'pack.7z';subprocess.run(['tar','--format=7zip','-cf',str(seven),'-C',str(fixture),'.'],check=True,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));entries=dict(read_archive(seven,'.7z'));self.assertEqual(entries['stream/[male]/test.ydd'],b'clothing-fixture')
 def test_real_rar_with_brackets(self):
  source=pathlib.Path(r'X:\clothing\089294-Epsilon Fleece MP Male.rar')
  if not source.exists():self.skipTest('Local real-world RAR fixture not installed')
  entries=dict(read_archive(source,'.rar'));self.assertTrue(any('/[male]/'in path and path.endswith('.ydd')for path in entries));self.assertTrue(any(path.endswith('fxmanifest.lua')for path in entries))
 def test_reject_archive_traversal(self):
  with tempfile.TemporaryDirectory()as tmp:
   path=pathlib.Path(tmp)/'bad.zip'
   with zipfile.ZipFile(path,'w')as z:z.writestr('../escape.ydd',b'x')
   with self.assertRaises(ValueError):read_archive(path,'.zip')
if __name__=='__main__':unittest.main(verbosity=2)
