import copy,json,pathlib,tempfile,unittest
from unittest.mock import patch
import native_assets as native,pack_review,pack_tools

class WorkflowTests(unittest.TestCase):
 def test_prop_and_folder_gender_classification(self):
  info=pack_tools.classify({'name':'p_lwrist_015.ydd','sourcePath':'pack/female/stream/p_lwrist_015.ydd'})
  self.assertEqual((info['component'],info['gender'],info['drawable']),('p_lwrist','female',15))
 def test_canonical_gender_beats_shared_folder_name(self):
  info=pack_tools.classify({'name':'mp_m_freemode_01_demo^jbib_000_u.ydd','sourcePath':'male and female/female-tops/jbib_000_u.ydd'})
  self.assertEqual(info['gender'],'male')
 def test_safe_dedup_retains_resources_and_original_project(self):
  asset={'id':'a'*64,'name':'top.ydd','resourceName':'one','resourcePath':'stream/top.ydd'}
  other=dict(asset,resourceName='two');project={'items':[],'assets':[asset,copy.deepcopy(asset),other]}
  result=pack_review.safe_fixes(project)
  self.assertEqual(len(result['assets']),2);self.assertEqual(len(project['assets']),3)
  self.assertEqual({a['resourceName']for a in result['assets']},{'one','two'})
 def test_unknown_gender_and_category_block_export(self):
  with tempfile.TemporaryDirectory()as directory:
   data=pathlib.Path(directory);asset={'id':'a'*64,'name':'jbib_000_u.ydd'};(data/asset['id']).write_bytes(b'x')
   project={'name':'Test','assets':[asset],'items':[{'id':'one','name':'Unknown shirt','nativeSource':asset['id'],'model':asset['id'],'sourceName':asset['name'],'gender':None,'component':None}]}
   result=pack_review.review(project,lambda identity:data/identity,data)
   self.assertEqual({i['code']for i in result['issues']if i['severity']=='error'},{'gender','category'})
 def test_palette_alpha_remains_material_data(self):
  native.ensure_defaults();body=json.loads((native.DEFAULTS/'male/character.json').read_text('utf-8'))
  shirts=[m for m in body['meshes']if m['component']=='jbib']
  self.assertTrue(shirts);self.assertTrue(all(m['alphaMode']=='opaque'for m in shirts))
  self.assertTrue(all(m['lod']=='High'for m in body['meshes']))

 def test_archive_cancel_stops_before_accepting_files(self):
  import io,zipfile
  from archives import read_archive
  with tempfile.TemporaryDirectory()as directory:
   archive=pathlib.Path(directory)/'pack.zip'
   with zipfile.ZipFile(archive,'w')as out:out.writestr('one.obj','v 0 0 0')
   with self.assertRaisesRegex(ValueError,'cancelled'):read_archive(archive,'.zip',cancelled=lambda:True)
