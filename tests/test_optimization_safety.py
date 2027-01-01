import copy,tempfile,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import native_tools,pack_review,texture_tools,tool_pipeline
from test_geometry_cache import XML

class OptimizationSafetyTests(unittest.TestCase):
 def test_atlas_shares_diffuse_regions_across_lods_with_different_surface_maps(self):
  with tempfile.TemporaryDirectory() as tmp:
   folder = Path(tmp)
   source = folder/'input.ydd.xml'
   drawable = ET.fromstring(XML)
   drawable.tag = 'Item'
   root = ET.Element('DrawableDictionary')
   root.append(drawable)
   shaders = drawable.find('ShaderGroup/Shaders')
   shaders.append(copy.deepcopy(shaders[0]))
   parameter = ET.SubElement(shaders[0].find('Parameters'), 'Item', name='BumpSampler', type='Texture')
   ET.SubElement(parameter, 'Name').text = 'fabric_normal'
   high = drawable.find('DrawableModelsHigh')
   geometry = high.find('.//Geometries/Item')
   geometry.find('VertexBuffer/Data').text = (
    '0 0 0 0 0 1 .05 .10\n1 0 0 0 0 1 .30 .10\n0 1 0 0 0 1 .05 .68\n'
    '1 1 0 0 0 1 .68 .22\n2 1 0 0 0 1 .96 .22\n1 2 0 0 0 1 .68 .80\n'
    '2 2 0 0 0 1 10 10\n')  # An unreferenced vertex must not enlarge either region.
   geometry.find('IndexBuffer/Data').text = '0 1 2 3 4 5'
   medium = copy.deepcopy(high)
   medium.tag = 'DrawableModelsMedium'
   medium.find('.//ShaderIndex').set('value', '1')
   drawable.append(medium)
   ET.ElementTree(root).write(source)
   Image.new('RGBA', (256, 128), 'red').save(folder/'fabric.dds')
   Image.new('RGBA', (64, 32), (128, 128, 255, 255)).save(folder/'fabric_normal.dds')

   layout = native_tools.atlas_layout(source, 512, variants=[{'name': 'embedded.ytd', 'folder': folder}])

   self.assertEqual(len(layout['cells']), 2)
   self.assertEqual(layout['referencedIslands'], 4)
   self.assertEqual(layout['sharedIslands'], 2)
   self.assertLess(layout['coverage'], .10)

 def test_texture_metadata_reader_uses_the_writer_lock(self):
  with tempfile.TemporaryDirectory() as tmp:
   identity='a'*64
   target=Path(tmp)/'texture-metadata'/identity
   target.mkdir(parents=True)
   with patch.object(pack_review.native,'cache_lock',wraps=pack_review.native.cache_lock) as lock:
    self.assertIsNone(pack_review.cached_texture_metadata(tmp,identity))
    (target/'info.json').write_text('[{"name":"fabric"}]',encoding='utf-8')
    self.assertEqual(pack_review.cached_texture_metadata(tmp,identity),[{'name':'fabric'}])
    self.assertEqual(lock.call_count,2)
    lock.assert_called_with(target)

 def test_bgra_repair_decoder_preserves_color_and_alpha(self):
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'sample.dds'
   image=Image.new('RGBA',(2,2))
   image.putdata([(255,19,33,0),(12,99,240,127),(63,5,16,255),(7,80,190,1)])
   image.save(path)
   with Image.open(path) as reference:
    expected=reference.convert('RGBA').tobytes()
   with patch.object(texture_tools.Image,'open',side_effect=AssertionError('General decoder used')):
    self.assertEqual(texture_tools.n.load_rgba_image(path).tobytes(),expected)

 def test_swatch_fallback_uses_raw_bgra_decoder(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp)
   source=root/'fabric.ytd'
   source.touch()
   dds=root/'fabric.dds'
   rgba=(25,100,210,127)
   original=Image.new('RGBA',(256,128),rgba)
   original.save(dds)
   original.thumbnail((128,128),Image.Resampling.LANCZOS)
   xml=root/'texture.xml'
   xml.write_text('<TextureDictionary><Item><Name>fabric</Name><Usage>DIFFUSE</Usage><FileName>fabric.dds</FileName></Item></TextureDictionary>',encoding='utf-8')
   with patch('native_worker.decode',return_value=None),patch.object(pack_review.native,'decoded_texture_dictionary',return_value=(root,xml)),patch.object(Image,'open',side_effect=AssertionError('General DDS decoder used')):
    result=pack_review.swatch({'id':'a'*64,'name':'fabric.ytd'},lambda _:source,root,lambda name,path:{'path':path})
   self.assertEqual((result['width'],result['height']),(256,128))
   with Image.open(result['path'])as preview:
    self.assertEqual(preview.size,(128,64))
    self.assertEqual(preview.tobytes(),original.tobytes())

 def test_protected_maps_are_byte_exact_and_unused_maps_retained(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);out=root/'out';out.mkdir();doc=ET.Element('DrawableDictionary');draw=ET.SubElement(doc,'Item');dictionary=ET.SubElement(ET.SubElement(draw,'ShaderGroup'),'TextureDictionary')
   for name,usage in [('palette','DIFFUSE'),('fabric_normal','NORMAL'),('specular','SPECULAR'),('mystery','UNKNOWN')]:
    node=ET.SubElement(dictionary,'Item')
    for key,value in [('Name',name),('Usage',usage),('Format','D3DFMT_A8R8G8B8'),('FileName',name+'.dds')]:ET.SubElement(node,key).text=value
    for key,value in [('Width',8),('Height',4),('MipLevels',1)]:ET.SubElement(node,key,value=str(value))
    (root/(name+'.dds')).write_bytes(('protected '+name).encode())
   source=root/'model.xml';ET.ElementTree(doc).write(source)
   with patch.object(texture_tools.n,'dds_with_mips',side_effect=AssertionError('Protected map decoded')):
    _,report=texture_tools.optimize(source,out/'result.xml',[],out)
   self.assertEqual(report['processed'],0);self.assertEqual(report['removedUnused'],0);self.assertEqual(len(report['preserved']),4)
   self.assertEqual(ET.tostring(ET.parse(source).getroot()),ET.tostring(ET.parse(out/'result.xml').getroot()))
   for file in root.glob('*.dds'):self.assertEqual(file.read_bytes(),(out/file.name).read_bytes())
 def test_diffuse_halves_both_dimensions_and_preserves_alpha(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);out=root/'out';out.mkdir();doc=ET.fromstring('<DrawableDictionary><Item><ShaderGroup><TextureDictionary><Item><Name>fabric</Name><Usage>DIFFUSE</Usage><Format>D3DFMT_A8R8G8B8</Format><FileName>fabric.dds</FileName><Width value="2048"/><Height value="512"/><MipLevels value="1"/></Item></TextureDictionary></ShaderGroup></Item></DrawableDictionary>');source=root/'model.xml';ET.ElementTree(doc).write(source)
   Image.new('RGBA',(2048,512),(50,100,150,127)).save(root/'fabric.dds')
   observed=[]
   def encode(image,format):observed.append((image.size,format));return b'compressed',10
   with patch.object(texture_tools.n,'dds_with_mips',side_effect=encode):texture_tools.optimize(source,out/'result.xml',[],out,max_size=1024)
   self.assertEqual(observed,[((1024,256),'DXT5')])
 def test_non_power_of_two_repair_preserves_original_aspect(self):
  self.assertEqual(texture_tools.resize_dimensions(4000,4000,2048),(2048,2048))
  self.assertEqual(texture_tools.resize_dimensions(1500,3000,2048),(1024,2048))
  self.assertIsNone(texture_tools.dimension_problem(4000,2000,2048))
  self.assertIsNotNone(texture_tools.dimension_problem(3000,2000,2048))
 def test_review_repair_keeps_compliant_diffuse_bytes(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   output=root/'out'
   output.mkdir()
   doc=ET.fromstring('<DrawableDictionary><Item><ShaderGroup><TextureDictionary/></ShaderGroup></Item></DrawableDictionary>')
   dictionary=doc.find('.//TextureDictionary')
   for name,mips in [('already_complete',4),('missing_mips',1)]:
    node=ET.SubElement(dictionary,'Item')
    for key,value in [('Name',name),('Usage','DIFFUSE'),('Format','D3DFMT_A8R8G8B8'),('FileName',name+'.dds')]:
     ET.SubElement(node,key).text=value
    for key,value in [('Width',8),('Height',8),('MipLevels',mips)]:
     ET.SubElement(node,key,value=str(value))
   original=root/'already_complete.dds'
   original.write_bytes(b'unchanged texture data')
   Image.new('RGBA',(8,8),(50,100,150,127)).save(root/'missing_mips.dds')
   source=root/'model.xml'
   ET.ElementTree(doc).write(source)
   with patch.object(texture_tools.n,'dds_with_mips',return_value=(b'compressed',4)) as encode:
    _,report=texture_tools.optimize(source,output/'result.xml',[],output,findings_only=True)
   self.assertEqual(encode.call_count,1)
   self.assertEqual(report['processed'],1)
   self.assertEqual((output/original.name).read_bytes(),original.read_bytes())
 def test_rebuilding_tool_input_never_overwrites_linked_source(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   original=root/'original'
   next_source=root/'replacement'
   target=root/'cached-input'
   original.write_bytes(b'original')
   next_source.write_bytes(b'replacement')
   tool_pipeline.place_immutable(original,target)
   self.assertEqual(target.read_bytes(),b'original')
   with patch.object(tool_pipeline.os,'link',side_effect=OSError('links unavailable')):
    tool_pipeline.place_immutable(next_source,target)
   self.assertEqual(original.read_bytes(),b'original')
   self.assertEqual(target.read_bytes(),b'replacement')
 def test_smaller_authored_lod_is_preserved_and_missing_lod_added(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);draw=ET.fromstring(XML);draw.tag='Item';doc=ET.Element('DrawableDictionary');doc.append(draw);high=draw.find('DrawableModelsHigh');medium=copy.deepcopy(high);medium.tag='DrawableModelsMedium';medium.find('.//ShaderIndex').set('value','7');draw.append(medium)
   original=ET.tostring(medium);source=root/'model.xml';ET.ElementTree(doc).write(source)
   plans=[{'source':[0,level,0,0],'indices':[0,1,2,0,1,2]}for level in native_tools.LEVELS[1:3]]
   native_tools.optimize(source,root/'out.xml',plans,True);result=ET.parse(root/'out.xml').getroot().find('Item')
   self.assertEqual(ET.tostring(result.find('DrawableModelsMedium')),original);self.assertIsNotNone(result.find('DrawableModelsLow'))
   self.assertEqual(result.find('FlagsLow').get('value'),'1')
 def test_generated_lods_use_original_rows_and_report_matches_written_geometry(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);draw=ET.fromstring(XML);draw.tag='Item';doc=ET.Element('DrawableDictionary');doc.append(draw)
   source=root/'source.xml';output=root/'output.xml';ET.ElementTree(doc).write(source)
   plans=[{'source':[0,level,0,0],'indices':indices} for level,indices in zip(native_tools.LEVELS,([2,0,1],[0,1,2],[1,2,0]))]
   before,after=native_tools.optimize(source,output,plans,True,report=True)
   self.assertEqual(before,native_tools.mesh_report(source,False))
   self.assertEqual(after,native_tools.mesh_report(output,False))
   geometry=native_tools.mesh_report(output)['geometries']
   self.assertEqual(geometry[1]['positions'],native_tools.mesh_report(source)['geometries'][0]['positions'])
   self.assertNotEqual(geometry[0]['positions'],geometry[1]['positions'])
 def test_identical_geometry_jobs_reuse_compiled_model_and_retry_missing_cache_asset(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);folders=[root/'first',root/'second']
   for folder in folders:
    folder.mkdir();(folder/'input.ydd').write_bytes(b'original model')
   asset=root/'compiled-model'
   def store(name,result):
    asset.write_bytes(result.read_bytes())
    return {'id':asset.name,'name':name}
   def encode(_,source,output,**options):
    output.mkdir();(output/'result.ydd').write_bytes(b'optimized model')
   with patch.object(native_tools,'optimize',return_value=({'vertices':3},{'vertices':2})),patch.object(tool_pipeline.native,'bridge',side_effect=encode) as compiler:
    body={'plans':[]}
    first=tool_pipeline.optimize_geometry(folders[0],body,root,lambda identity:root/identity,store,'first.ydd')
    second=tool_pipeline.optimize_geometry(folders[1],body,root,lambda identity:root/identity,store,'second.ydd')
    self.assertEqual(first,second)
    self.assertEqual(compiler.call_count,1)
    asset.unlink()
    tool_pipeline.optimize_geometry(folders[1],body,root,lambda identity:root/identity,store,'second.ydd')
    self.assertEqual(compiler.call_count,2)
 def test_cloth_control_vertices_block_geometry_reduction(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);draw=ET.fromstring(XML);draw.tag='Item';layout=draw.find('.//VertexBuffer/Layout');ET.SubElement(layout,'BlendIndices');data=draw.find('.//VertexBuffer/Data');data.text='\n'.join(line+' 0 0 255 0'for line in data.text.strip().splitlines());doc=ET.Element('DrawableDictionary');doc.append(draw);source=root/'model.xml';ET.ElementTree(doc).write(source)
   with self.assertRaisesRegex(ValueError,'original topology'):native_tools.optimize(source,root/'out.xml',[])
   self.assertFalse((root/'out.xml').exists())
