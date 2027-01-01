import io,json,pathlib,subprocess,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import native_assets as n
from PIL import Image
XML="""<Drawable><ShaderGroup><Shaders><Item><Name>ped_default</Name><Parameters><Item name="DiffuseSampler"><Name>fabric</Name></Item></Parameters></Item></Shaders></ShaderGroup><DrawableModelsHigh><Item><Geometries><Item><ShaderIndex value="0"/><VertexBuffer><Layout><Position/><Normal/><TexCoord0/></Layout><Data>0 0 0 0 0 1 0 0
1 0 0 0 0 1 1 0
0 1 0 0 0 1 0 1</Data></VertexBuffer><IndexBuffer><Data>0 1 2</Data></IndexBuffer></Item></Geometries></Item></DrawableModelsHigh></Drawable>"""
class GeometryCacheTests(unittest.TestCase):
 def test_skinning_maps_source_bones_by_tag_then_name(self):
  import xml.etree.ElementTree as ET
  with tempfile.TemporaryDirectory()as tmp:
   root=ET.fromstring(XML);root.append(ET.fromstring('<Skeleton><Bones><Item><Name>Renamed</Name><Tag value="4"/></Item><Item><Name>Named</Name><Tag value="9"/></Item></Bones></Skeleton>'))
   vertex=root.find('.//VertexBuffer');layout=vertex.find('Layout')
   ET.SubElement(layout,'BlendWeights');ET.SubElement(layout,'BlendIndices')
   data=vertex.find('Data');data.text='\n'.join(row+' 128 127 0 0 0 1 0 0' for row in data.text.splitlines())
   path=pathlib.Path(tmp)/'clothing.xml';ET.ElementTree(root).write(path)
   mesh=n.geometry_meshes(path,[{'name':'Named','tag':8},{'name':'Tagged','tag':4}],'jbib_000_u.ydd')[0]
   self.assertEqual(mesh['joints'],[1,0,1,1]*3)
   self.assertAlmostEqual(sum(mesh['weights'][:4]),1)

 def test_native_material_keeps_authored_shader_parameters(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=pathlib.Path(tmp);xml=XML.replace('<Parameters>','<Parameters><Item name="bumpiness" type="Vector" x="0.35" y="0" z="0" w="0"/><Item name="specMapIntMask" type="Vector" x="1" y="0" z="0" w="0"/>');file=root/'clothing.ydd.xml';file.write_text(xml)
   mesh=n.model_meshes(file,root,[],'jbib_000_u.ydd')[0];self.assertEqual(mesh['normalEncoding'],'gta-rg');self.assertEqual(mesh['gameParameters']['bumpiness'],[.35,0,0,0]);self.assertEqual(mesh['gameParameters']['specMapIntMask'],[1,0,0,0])

 def test_secondary_diffuse_image_is_resolved_independently(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=pathlib.Path(tmp);file=root/'clothing.ydd.xml';file.write_text(XML.replace('<Parameters>','<Parameters><Item name="DiffuseSampler2"><Name>overlay</Name></Item>'))
   Image.new('RGBA',(4,4),'red').save(root/'fabric.dds');Image.new('RGBA',(4,4),'green').save(root/'overlay.dds')
   mesh=n.model_meshes(file,root,[],'jbib_000_u.ydd')[0]
   self.assertTrue(mesh['secondaryImage'].startswith('data:image/png;base64,'));self.assertNotEqual(mesh['image'],mesh['secondaryImage'])

 def test_materials_share_geometry_and_skip_vertex_reparse(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=pathlib.Path(tmp);source=root/'source.ydd';source.write_bytes(b'model');variant=root/'variant.ytd';variant.write_bytes(b'blue')
   def decode(command,source,folder):
    if source.suffix=='.ydd':(folder/'clothing.ydd.xml').write_text(XML)
    Image.new('RGBA',(8,8),'blue'if source.suffix=='.ytd'else'red').save(folder/'fabric.dds')
   with patch.object(n,'DEFAULTS',root/'defaults'),patch.object(n,'bridge',side_effect=decode),patch.object(n,'default_rig',return_value={'skeleton':[],'offset':.97}),patch.object(n,'geometry_meshes',wraps=n.geometry_meshes)as parse:
    full=n.preview_model(source,root/'first','male',source_name='jbib_000_u.ydd')
    material=n.preview_model(source,root/'second','male',[('jbib_diff_000_b.ytd',variant)],'jbib_000_u.ydd',materials_only=True)
    blue=n.preview_model(source,root/'second','male',[('jbib_diff_000_b.ytd',variant)],'jbib_000_u.ydd')
    self.assertEqual(parse.call_count,1);self.assertEqual(full['geometryKey'],material['geometryKey']);self.assertEqual(full['meshes'][0]['positions'],blue['meshes'][0]['positions'])
    self.assertNotEqual(full['meshes'][0]['image'],material['meshes'][0]['image']);self.assertEqual(material['meshes'][0]['image'],blue['meshes'][0]['image'])
    self.assertNotIn('positions',material['meshes'][0]);self.assertNotIn('skeleton',material);self.assertEqual(material['format'],'clothroom-materials/1')
 def test_geometry_survives_process_restart_and_materials_skip_binary(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=pathlib.Path(tmp);(root/'clothing.ydd.xml').write_text(XML);key,full=n.prepared_geometry(root,[],'jbib_000_u.ydd','High')
   code="import native_assets as n;from pathlib import Path;n.geometry_meshes=lambda *a:(_ for _ in ()).throw(AssertionError('reparsed'));print(n.prepared_geometry(Path("+repr(str(root))+"),[],'jbib_000_u.ydd','High')[0])"
   result=subprocess.run([sys.executable,'-c',code],cwd=pathlib.Path(n.__file__).parent,capture_output=True,text=True,check=True);self.assertEqual(result.stdout.strip(),key)
   with patch('preview_packet.decode',side_effect=AssertionError('read geometry binary')):
    same,descriptors=n.prepared_geometry(root,[],'jbib_000_u.ydd','High',True)
   self.assertEqual(same,key);self.assertNotIn('positions',descriptors[0])
   other,_=n.prepared_geometry(root,[],'jbib_000_u.ydd','Low');self.assertNotEqual(other,key)
   changed,_=n.prepared_geometry(root,[{'name':'extra','tag':1}],'jbib_000_u.ydd','High');self.assertNotEqual(changed,key)
   (root/('geometry-v3-'+key+'.json')).write_text('broken')
   fixed,again=n.prepared_geometry(root,[],'jbib_000_u.ydd','High');self.assertEqual(fixed,key);self.assertEqual(again,full)
 def test_alternate_data2_stream_preview_and_optimizer(self):
  import xml.etree.ElementTree as ET,native_tools,model_tools
  with tempfile.TemporaryDirectory()as tmp:
   root=pathlib.Path(tmp);xml=ET.fromstring(XML);data=xml.find('.//VertexBuffer/Data');data.tag='Data2';xml.tag='Item';dictionary=ET.Element('DrawableDictionary');dictionary.append(xml);file=root/'data2.xml';ET.ElementTree(dictionary).write(file)
   preview=n.model_meshes(file,root,[],'jbib_000_u.ydd');self.assertEqual(len(preview),1);self.assertEqual(len(preview[0]['positions']),9)
   report=native_tools.mesh_report(file);self.assertEqual(report['levels']['DrawableModelsHigh']['vertices'],3)
   out=root/'optimized.xml';native_tools.optimize(file,out,[{'source':[0,'DrawableModelsHigh',0,0],'indices':[0,1,2]}]);geo=ET.parse(out).getroot().find('.//Geometries/Item');self.assertIsNotNone(geo.find('VertexBuffer/Data2'));rows,_=native_tools.geometry_rows(geo);rows[0][0]=.25;model_tools.rewrite_rows(geo,rows);self.assertEqual(native_tools.geometry_rows(geo)[0][0][0],.25)
 def test_texture_conversion_is_content_addressed_and_stat_sensitive(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=pathlib.Path(tmp);a=root/'a.dds';b=root/'b.dds';Image.new('RGBA',(8,8),'red').save(a);b.write_bytes(a.read_bytes())
   with patch.object(n,'DEFAULTS',root/'defaults'):
    first=n.image_uri(a);files=list((root/'preview-images-v1').rglob('*.png'));self.assertEqual(len(files),1)
    with patch.object(Image.Image,'save',side_effect=AssertionError('converted identical image')):self.assertEqual(first,n.image_uri(b))
    files[0].write_bytes(b'broken');c=root/'c.dds';c.write_bytes(b.read_bytes());self.assertEqual(first,n.image_uri(c))
    self.assertNotEqual(first,n.image_uri(a,True));Image.new('RGBA',(8,8),'blue').save(a);self.assertNotEqual(first,n.image_uri(a))
 def test_content_addressed_ytd_is_decoded_once_and_resolutions_stay_separate(self):
  import hashlib
  with tempfile.TemporaryDirectory()as tmp:
   root=pathlib.Path(tmp)
   def asset(data):
    path=root/hashlib.sha256(data).hexdigest();path.write_bytes(data);return path
   source=asset(b'model');blue=asset(b'blue');green=asset(b'green');decoded=[]
   def decode(command,path,folder):
    if path.suffix=='.ydd':
     (folder/'clothing.ydd.xml').write_text(XML);color='red'
    else:
     color=path.read_bytes().decode();decoded.append(color)
     (folder/'texture.ytd.xml').write_text('<TextureDictionary/>')
    Image.new('RGBA',(900,600),color).save(folder/'fabric.dds')
   def preview(folder,texture,limit):
    return n.preview_model(source,root/folder,'male',[('jbib_diff_001_a.ytd',texture)],'jbib_001_u.ydd',texture_limit=limit,content_digest=source.name)['meshes'][0]['image']
   def pixels(uri):
    import base64
    with Image.open(io.BytesIO(base64.b64decode(uri.split(',')[1])))as image:return image.size,image.getpixel((0,0))
   with patch.object(n,'DEFAULTS',root/'defaults'),patch.object(n,'bridge',side_effect=decode),patch.object(n,'default_rig',return_value={'skeleton':[],'offset':.97}):
    self.assertEqual(pixels(preview('thumbnail',blue,512)),((512,341),(0,0,255,255)))
    self.assertEqual(pixels(preview('equip',blue,2048)),((900,600),(0,0,255,255)))
    self.assertEqual(pixels(preview('equip',green,2048)),((900,600),(0,128,0,255)))
    self.assertEqual(decoded,['blue','green'])
if __name__=='__main__':unittest.main()
