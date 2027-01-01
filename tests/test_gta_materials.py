import unittest,tempfile,pathlib,xml.etree.ElementTree as ET,struct,base64,hashlib
import preview_packet
try:import gta_materials
except ModuleNotFoundError:gta_materials=None
@unittest.skipIf(gta_materials is None,'DirectX material pipeline was removed')
class GtaMaterialTests(unittest.TestCase):
 def test_numeric_zero_and_sampler_reference_preserved(self):
  with tempfile.TemporaryDirectory()as tmp:
   folder=pathlib.Path(tmp);raw=b'DDS '+bytes(124);(folder/'head_normal_001.dds').write_bytes(raw)
   node=ET.fromstring('<Item><Name>ped_default</Name><FileName>unknown</FileName><RenderBucket value="3"/><Parameters><Item name="specularIntensityMult" type="Vector" x="0" y="2" z="3" w="4"/><Item name="BumpSampler" type="Texture"><Name>0x12345678\\head_normal_001</Name></Item><Item name="VolumeSampler" type="Texture"><Name>missing_volume</Name></Item></Parameters></Item>')
   data=gta_materials.extract(node,folder,'head',lambda x:x);self.assertEqual(data['parameters']['specularIntensityMult'],[0,2,3,4]);self.assertEqual(data['bucket'],3);self.assertFalse(data['samplers']['BumpSampler']['missing']);self.assertEqual(base64.b64decode(data['samplers']['BumpSampler']['resource'].split(',')[1]),raw);self.assertEqual(data['unresolvedSamplers'],['VolumeSampler'])
 def test_shader_families(self):
  for name,part,family in [('ped.sps','uppr','skin'),('ped.sps','jbib','surface'),('ped_hair_cutout_alpha.sps','hair','hair'),('glass_env.sps','p_eyes','glass'),('ped_eyes.sps','head','eye'),('normal_spec_detail.sps','unknown','surface'),('mirror_default.sps','unknown','mirror'),('emissive.sps','unknown','emissive')]:self.assertEqual(gta_materials.family(name,part),family)
 def test_dds_binary_resource_is_deduplicated(self):
  calls=[];uri='data:application/x-dds;base64,'+base64.b64encode(b'DDS '+bytes(124)).decode()
  def store(name,data):calls.append(name);return {'id':hashlib.sha256(data).hexdigest(),'name':name}
  source={'gta':{'samplers':{'a':{'resource':uri},'b':{'resource':uri}}},'tangents':[1.,0.,0.,-1.],'gtaColour0':[255.,128.,0.,0.],'uvs2':[.25,.5]};result=preview_packet.decode(preview_packet.encode(source,store));self.assertEqual(calls,['preview-texture.dds']);self.assertEqual(result['gta']['samplers']['a']['resource'],result['gta']['samplers']['b']['resource']);self.assertEqual(result['tangents'],source['tangents']);self.assertEqual(result['gtaColour0'],source['gtaColour0'])
 def test_embedded_light_parameters(self):
  with tempfile.TemporaryDirectory()as tmp:
   path=pathlib.Path(tmp)/'room.xml';path.write_text('<Drawable><Lights><Item><Position x="1" y="2" z="3"/><Colour r="255" g="128" b="0"/><Intensity value="32"/><Type>Spot</Type><Falloff value="4"/><FalloffExponent value="16"/><Direction x="0" y="0" z="-1"/></Item></Lights></Drawable>');lights=gta_materials.extract_lights(path);self.assertEqual(lights[0]['type'],2);self.assertEqual(lights[0]['position'],[1,2,3]);self.assertEqual(lights[0]['intensity'],32);self.assertEqual(lights[0]['colour'][0],1)
if __name__=='__main__':unittest.main()
