import unittest,struct,json,base64,hashlib
import preview_packet as p
class PackedPreviewTests(unittest.TestCase):
 def store(self,name,blob):return {'id':hashlib.sha256(blob).hexdigest(),'name':name}
 def test_numeric_buffers_round_trip(self):
  data={'meshes':[{'positions':[1.25,-2.,3.],'normals':[0.,1.,0.],'joints':[0,128,255,0],'weights':[1.,0.,0.,0.],'indices':[0,65536,2],'uvs':[.25,.5]}],'metadata':{'name':'Model'}}
  self.assertEqual(data,p.decode(p.encode(data,self.store)))
 def test_cached_geometry_can_be_repacked_without_lists(self):
  from array import array
  packet=p.encode({'positions':[1.25,-2.,3.],'indices':[0,65536,2]},self.store)
  geometry=p.decode(packet,typed=True)
  self.assertIsInstance(geometry['positions'],array)
  self.assertIsInstance(geometry['indices'],array)
  geometry['normalMap']='data:image/png;base64,'+base64.b64encode(b'texture').decode()
  result=p.decode(p.encode(geometry,self.store))
  self.assertEqual(result['positions'],[1.25,-2.,3.]);self.assertEqual(result['indices'],[0,65536,2])
  self.assertTrue(result['normalMap'].startswith('/assets/'))
 def test_texture_bytes_deduplicated_across_meshes_and_room(self):
  calls=[]
  def store(name,blob):calls.append(blob);return self.store(name,blob)
  uri='data:image/png;base64,'+base64.b64encode(b'texture').decode();blob=p.encode({'meshes':[{'image':uri,'normalMap':uri,'detailMap':uri,'secondaryImage':uri},{'image':uri}],'textures':{'shared':uri}},store);result=p.decode(blob)
  self.assertEqual(calls,[b'texture']);self.assertEqual(result['textures']['shared'],result['meshes'][0]['image']);self.assertNotIn(b'data:image/',blob)
  self.assertEqual(result['meshes'][0]['detailMap'],result['meshes'][0]['image']);self.assertEqual(result['meshes'][0]['secondaryImage'],result['meshes'][0]['image'])
 def test_small_indices_use_half_width(self):
  blob=p.encode({'indices':[0,1,65535]},self.store);length=struct.unpack_from('<I',blob,8)[0];self.assertEqual(json.loads(blob[16:16+length])['buffers'][0]['type'],'u16')
 def test_empty_attributes_stay_empty(self):self.assertEqual(p.decode(p.encode({'indices':[]},self.store)),{'indices':[]})
 def test_invalid_packet(self):
  for blob in [b'',b'KCTP'+b'\0'*12,p.encode({'positions':[1.]},self.store)[:-1]]:
   with self.assertRaises(ValueError):p.decode(blob)
 def test_cache_rejects_truncated_geometry_after_complete_metadata(self):
  from pathlib import Path
  from tempfile import TemporaryDirectory
  encoded=p.encode({'positions':[1.,2.,3.]},self.store)
  with TemporaryDirectory() as directory:
   file=Path(directory)/'preview.bin';file.write_bytes(encoded)
   self.assertTrue(p.cached_textures_available(file,directory))
   file.write_bytes(encoded[:-1])
   self.assertFalse(p.cached_textures_available(file,directory))
 def test_no_source_mutation(self):
  data={'positions':[1.,2.,3.]};before=json.dumps(data);p.encode(data,self.store);self.assertEqual(json.dumps(data),before)
if __name__=='__main__':unittest.main()
