import unittest,tempfile,pathlib,io,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import native_assets as n,texture_export,work_progress
class TextureExportTests(unittest.TestCase):
 def test_material_maps_are_excluded_from_color_selection(self):
  import xml.etree.ElementTree as ET
  nodes=ET.fromstring('''<TextureDictionary>
   <Item><Name>coat_diff_normal</Name><FileName>normal.dds</FileName></Item>
   <Item><Name>coat_spec</Name><Usage>DIFFUSE</Usage><FileName>spec.dds</FileName></Item>
   <Item><Name>coat_color</Name><FileName>color.dds</FileName></Item>
  </TextureDictionary>''').findall('Item')
  self.assertIs(n.colour_texture_node(nodes,('coat_diff_normal',)),nodes[2])
  self.assertIsNone(n.colour_texture_node(nodes[:2]))

 def test_named_material_map_cannot_be_added_as_a_color(self):
  from tool_pipeline import require_colour_image
  with tempfile.TemporaryDirectory() as d:
   source=pathlib.Path(d)/'upload'
   n.Image.new('RGB',(8,8)).save(source,format='PNG')
   for name in ('coat_normal.png','coat_specular.png','Coat-Roughness.png'):
    with self.assertRaisesRegex(ValueError,'Material map'):
     require_colour_image(source,name)
   require_colour_image(source,'coat_diff_000_a.png')

 def test_full_resolution_colour_alpha_and_formats(self):
  with tempfile.TemporaryDirectory()as d:
   source=pathlib.Path(d)/'texture.png';image=n.Image.new('RGBA',(300,180),(21,113,187,255));image.putpixel((0,0),(3,4,5,0));image.save(source)
   for fmt in ['png','webp','dds']:
    output,mime=texture_export.export({'item':{'texture':'original'},'format':fmt},d,lambda _:source)
    with n.Image.open(io.BytesIO(output))as result:
     self.assertEqual(result.size,(300,180))
     if fmt!='dds':self.assertEqual(result.convert('RGBA').getpixel((0,0)),(3,4,5,0))
     self.assertEqual(result.convert('RGBA').getpixel((20,20))[3],255)
 def test_invalid_format(self):
  with self.assertRaises(ValueError):texture_export.export({'item':{},'format':'exe'},'.',lambda _:None)

 def test_png_preview_reports_completed_preparation_steps(self):
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as directory:
   source=pathlib.Path(directory)/'texture.png'
   n.Image.new('RGBA',(16,8)).save(source)
   body={'item':{'texture':'original'},'format':'png','previewAsset':True}
   with patch.object(work_progress,'update') as update:
    output,mime=texture_export.export(body,directory,lambda _:source)
   self.assertEqual(mime,'image/png')
   self.assertTrue(output.startswith(b'\x89PNG'))
   self.assertEqual([call.args[1:] for call in update.call_args_list],[(1,5),(2,5),(3,5)])
