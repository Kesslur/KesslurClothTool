import base64,io,tempfile,unittest,concurrent.futures
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import native_assets as n
class MaterialCache(unittest.TestCase):
 def test_shared_uris_reuse_pixels_and_detect_corruption(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);a=root/'a.dds';b=root/'b.dds';Image.new('RGBA',(16,16),(20,40,60,128)).save(a);b.write_bytes(a.read_bytes())
   with patch.object(n,'DEFAULTS',root/'defaults'):
    first=n.image_uri(a)
    with patch.object(Image,'open',side_effect=AssertionError('Repeated PNG read')):self.assertIs(first,n.image_uri(b))
    target=next((root/'preview-images-v1').rglob('*.png'));target.write_bytes(b'corrupt');self.assertEqual(first,n.image_uri(a))
 def test_opaque_and_known_blended_materials_skip_histograms(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);Image.new('RGBA',(16,16),(20,40,60,128)).save(root/'fabric.dds')
   def mesh(shader):return {'name':'a','source':[0,0,0],'component':'jbib','lod':'High','_shader':'<Item><Name>'+shader+'</Name><RenderBucket value="1"/><Parameters><Item name="DiffuseSampler"><Name>fabric</Name></Item></Parameters></Item>'}
   with patch.object(n,'DEFAULTS',root/'defaults'),patch.object(n,'image_alpha_mode',side_effect=AssertionError('Unnecessary alpha scan')):
    opaque=n.model_meshes(root/'model.xml',root,[],'jbib_000_u.ydd',geometry=[mesh('ped')])[0];blend=n.model_meshes(root/'model.xml',root,[],'jbib_000_u.ydd',geometry=[mesh('ped_alpha')])[0]
   self.assertEqual((opaque['alphaSemantic'],opaque['alphaMode']),('material-mask','opaque'));self.assertEqual((blend['alphaSemantic'],blend['alphaMode']),('opacity','blend'))
 def test_generic_alpha_analysis_is_shared_without_retaining_images(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);Image.new('RGBA',(16,16),(0,255,0,128)).save(root/'fabric.dds');mesh={'name':'a','source':[0,0,0],'component':'jbib','lod':'High','_shader':'<Item><Name>normal_spec_alpha</Name><Parameters><Item name="DiffuseSampler"><Name>fabric</Name></Item></Parameters></Item>'}
   with patch.object(n,'DEFAULTS',root/'defaults'),patch.object(n,'image_alpha_mode',wraps=n.image_alpha_mode)as analyze:
    result=n.model_meshes(root/'model.xml',root,[],'jbib_000_u.ydd',geometry=[dict(mesh,name=str(i))for i in range(8)]);self.assertEqual(analyze.call_count,1)
    self.assertTrue(all(row['alphaMode']=='blend'for row in result))
   self.assertTrue(all(isinstance(key,bytes)and len(key)==32 for key in n._ALPHA_MODES))
 def test_concurrent_alpha_requests_share_one_decode(self):
  image=io.BytesIO();Image.new('RGBA',(32,32),(41,92,13,119)).save(image,'PNG');uri='data:image/png;base64,'+base64.b64encode(image.getvalue()).decode()
  with patch.object(Image,'open',wraps=Image.open)as opened,concurrent.futures.ThreadPoolExecutor(max_workers=8)as executor:
   self.assertEqual(list(executor.map(n.image_alpha_mode,[uri]*8)),['blend']*8);self.assertEqual(opened.call_count,1)
 def test_material_conversion_is_parallel_bounded_and_deduplicated(self):
  import threading,time
  image=io.BytesIO();Image.new('RGBA',(2,2),(123,45,67,255)).save(image,'PNG');uri='data:image/png;base64,'+base64.b64encode(image.getvalue()).decode()
  guard=threading.Lock();active=0;peak=0;calls=[]
  def convert(path,roughness=False,limit=2048):
   nonlocal active,peak
   with guard:active+=1;peak=max(peak,active);calls.append(Path(path).name)
   try:time.sleep(.02);return uri
   finally:
    with guard:active-=1
  shader='<Item><Name>normal_spec</Name><Parameters>'+''.join('<Item name="'+name+'"><Name>'+value+'</Name></Item>'for name,value in [('DiffuseSampler','diff'),('BumpSampler','normal'),('SpecSampler','spec'),('DetailSampler','detail')])+'</Parameters></Item>'
  geometry=[{'name':str(i),'lod':'High','_shader':shader}for i in range(5)]
  with patch.object(n,'image_uri',side_effect=convert):result=n.model_meshes('unused.xml','unused',[],'jbib_000_u.ydd',geometry=geometry)
  self.assertEqual(len(calls),4);self.assertGreater(peak,1);self.assertLessEqual(peak,4);self.assertEqual(len(result),5)
  self.assertTrue(all(row['image']==uri and row['detailMap']==uri for row in result))
 def test_dirt_mask_parameters_survive_and_do_not_use_diffuse_alpha_histogram(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);Image.new('RGBA',(2,2),(32,128,224,255)).save(root/'dirt.dds')
   mesh={'name':'mask','lod':'High','_shader':'<Item><Name>decal_dirt</Name><Parameters><Item name="DiffuseSampler"><Name>dirt</Name></Item><Item name="DirtDecalMask" x="0" y="1" z="0" w="0"/></Parameters></Item>'}
   with patch.object(n,'DEFAULTS',root/'defaults'),patch.object(n,'image_alpha_mode',side_effect=AssertionError('Mask opacity cannot be classified from alpha')):
    result=n.model_meshes(root/'unused.xml',root,[],'decl_000_u.ydd',geometry=[mesh])[0]
   self.assertEqual(result['gameParameters']['DirtDecalMask'],[0,1,0,0]);self.assertEqual(result['alphaMode'],'blend');self.assertEqual(result['alphaSemantic'],'opacity')
 def test_uri_cache_obeys_memory_budget(self):
  with tempfile.TemporaryDirectory()as tmp,patch.object(n,'IMAGE_URI_LIMIT',600):
   root=Path(tmp)
   with patch.object(n,'DEFAULTS',root/'defaults'):
    for i in range(8):file=root/(str(i)+'.dds');Image.new('RGBA',(16,16),(i*30,20,60,255)).save(file);self.assertTrue(n.image_uri(file))
   self.assertLessEqual(n._IMAGE_URI_BYTES,600)

 def test_shared_colour_sampler_across_clothing_components(self):
  components = ('head', 'berd', 'hair', 'uppr', 'lowr', 'hand', 'feet', 'teef',
                'accs', 'task', 'decl', 'jbib', 'p_head', 'p_eyes', 'p_ears',
                'p_lwrist', 'p_rwrist')
  with tempfile.TemporaryDirectory() as tmp:
   root = Path(tmp)
   variant_dir = root / 'variation'
   variant_dir.mkdir()
   embedded = root / 'fabric.dds'
   selected = variant_dir / 'fabric.dds'
   Image.new('RGBA', (16, 16), (140, 60, 30, 255)).save(embedded)
   Image.new('RGBA', (16, 16), (30, 60, 140, 255)).save(selected)
   shader = (
    '<Item><Name>ped</Name><Parameters>'
    '<Item name="DiffuseSampler"><Name>fabric</Name></Item>'
    '<Item name="BumpSampler"><Name>dictionary/FABRIC</Name></Item>'
    '</Parameters></Item>'
   )
   with patch.object(n, 'DEFAULTS', root / 'defaults'):
    for component in components:
     for limit, materials_only, external in (
         (2048, False, {}), (512, False, {'fabric.dds': selected}),
         (2048, True, {'fabric.dds': selected})):
      with self.subTest(component=component, limit=limit, materials_only=materials_only):
       model = f'{component}_000_u.ydd'
       geometry = [{'name': model, 'component': component, 'lod': 'High', '_shader': shader}]
       mesh, = n.model_meshes(root / 'model.xml', root, [], model,
                              texture_limit=limit, geometry=geometry,
                              materials_only=materials_only, external_textures=external)
       self.assertEqual(mesh['image'], n.image_uri(selected if external else embedded, limit=limit))
       self.assertIsNone(mesh['normalMap'])

 def test_normal_textures_keep_their_surface_role(self):
  with tempfile.TemporaryDirectory() as tmp:
   root = Path(tmp)
   Image.new('RGBA', (16, 16), (32, 64, 128, 255)).save(root / 'fabric.dds')
   Image.new('RGBA', (16, 16), (128, 128, 255, 255)).save(root / 'fabric_normal.dds')
   with patch.object(n, 'DEFAULTS', root / 'defaults'):
    for model, diffuse, bump, has_colour in (
        ('lowr_000_u.ydd', 'fabric', 'fabric_normal', True),
        ('lowr_000_u.ydd', 'fabric_normal', 'fabric_normal', False),
        ('room.ydr', 'fabric', 'fabric', False)):
     with self.subTest(model=model, diffuse=diffuse, bump=bump):
      shader = (
       '<Item><Name>ped</Name><Parameters>'
       f'<Item name="DiffuseSampler"><Name>{diffuse}</Name></Item>'
       f'<Item name="BumpSampler"><Name>{bump}</Name></Item>'
       '</Parameters></Item>'
      )
      geometry = [{'name': model, 'lod': 'High', '_shader': shader}]
      mesh, = n.model_meshes(root / 'model.xml', root, [], model, geometry=geometry)
      self.assertEqual(mesh['image'], n.image_uri(root / f'{diffuse}.dds') if has_colour else None)
      self.assertEqual(mesh['normalMap'], n.image_uri(root / f'{bump}.dds'))

if __name__=='__main__':unittest.main()
