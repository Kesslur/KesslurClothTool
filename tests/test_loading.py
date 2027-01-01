import unittest,tempfile,pathlib,io,base64,hashlib,json,sys
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import native_assets
from PIL import Image
import thumbnail_cache
class LoadingTests(unittest.TestCase):
 def test_cache_reuse_and_removed_asset(self):
  with tempfile.TemporaryDirectory()as d:
   root=pathlib.Path(d);assets=root/'assets';assets.mkdir();key='a'*64
   def store(name,data):
    identity=hashlib.sha256(data).hexdigest();(assets/identity).write_bytes(data);return {'id':identity,'name':name,'size':len(data)}
   image=io.BytesIO();Image.new('RGBA',(320,384),(100,120,140,255)).save(image,format='PNG')
   record=thumbnail_cache.request(root,{'key':key,'data':base64.b64encode(image.getvalue()).decode()},lambda i:assets/i,store)
   self.assertEqual(thumbnail_cache.request(root,{'keys':[key]},lambda i:assets/i,store),{key:record})
   (assets/record['id']).unlink();self.assertEqual(thumbnail_cache.request(root,{'keys':[key]},lambda i:assets/i,store),{})
   with self.assertRaises(ValueError):thumbnail_cache.request(root,{'keys':['../escape']},lambda i:assets/i,store)
 def test_decode_once_and_isolated_variant_files(self):
  with tempfile.TemporaryDirectory()as d:
   root=pathlib.Path(d);source=root/'source.ydd';source.write_bytes(b'fixture')
   def decode(command,model,folder):
    (folder/'clothing.ydd.xml').write_text('<Drawable/>');(folder/'embedded.dds').write_bytes(b'original')
   with patch('native_assets.bridge',side_effect=decode)as bridge,patch('native_assets.model_meshes',return_value=[]),patch('native_assets.default_rig',return_value={'skeleton':[],'offset':0}):
    native_assets.preview_model(source,root/'male','male')
    shared=native_assets.decoded_model(source,root)
    (shared/'tmp-current-geometry-packet').write_bytes(b'partial packet')
    native_assets.preview_model(source,root/'female','female')
    self.assertFalse((root/'female'/'tmp-current-geometry-packet').exists())
    self.assertEqual(bridge.call_count,1)
    (root/'male'/'embedded.dds').write_bytes(b'variation')
    self.assertEqual((root/'female'/'embedded.dds').read_bytes(),b'original')
    self.assertEqual((native_assets.decoded_model(source,root)/'embedded.dds').read_bytes(),b'original')
 def test_thumbnail_completion_cannot_change_edit_signature(self):
  import tool_pipeline
  with tempfile.TemporaryDirectory()as d:
   root=pathlib.Path(d);asset={'id':'a'*64,'name':'jbib_000_u.ydd'};item={'id':'test','model':asset['id'],'nativeSource':asset['id'],'sourceName':asset['name'],'gender':'male'};project={'assets':[asset]}
   def decode(command,model,folder):(folder/(model.name+'.xml')).write_text('<DrawableDictionary/>')
   with patch('native_assets.bridge',side_effect=decode) as bridge:
    original=tool_pipeline.prepare(project,item,root,lambda identity:root/identity,lambda *args:(b'model',{}))[0]
    item.update(thumbnail='b'*64,thumbnailKey='c'*64,thumbnailVersion=10,thumbnailError='previous error',thumbnailView='back')
    updated=tool_pipeline.prepare(project,item,root,lambda identity:root/identity,lambda *args:(b'model',{}))[0]
    self.assertEqual(original,updated)
    item['fit']={'scale':[1.1,1,1]}
    self.assertNotEqual(original,tool_pipeline.prepare(project,item,root,lambda identity:root/identity,lambda *args:(b'model',{}))[0])
    self.assertEqual(bridge.call_count,1)
if __name__=='__main__':unittest.main()
