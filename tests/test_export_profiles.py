import tempfile,unittest,zipfile,json
from pathlib import Path
import export_profiles,build_services,pack_builder
class ExportProfiles(unittest.TestCase):
 def test_presets_are_known_and_conservative(self):
  rows=export_profiles.catalog();self.assertEqual(len({p['id']for p in rows}),len(rows));self.assertEqual({p['gameBuild']for p in rows if p['edition']=='enhanced'},{1,3889})
  for profile in rows:export_profiles.validate({'profile':profile['id'],**profile});self.assertEqual(profile['drawablesPerType'],128)
  old=next(p for p in rows if p['id']=='legacy-1604');new=next(p for p in rows if p['id']=='legacy-3889');self.assertLess(old['streamSizeMB'],new['streamSizeMB'])
 def test_reject_unknown_or_mismatched_version(self):
  for settings in [{'profile':'fake','edition':'legacy','gameBuild':3889},{'profile':'legacy-3889','edition':'enhanced','gameBuild':3889}]:
   with self.assertRaises(ValueError):export_profiles.validate(settings)
 def test_target_build_and_stream_split_in_export(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);source=root/'input.zip';payload=b'RSC7'+(165).to_bytes(4,'little')+b'x'*(3*1024**2)
   with zipfile.ZipFile(source,'w')as pack:
    pack.writestr('clothroom_test/fxmanifest.lua',"fx_version 'cerulean'\ngame 'gta5'\n");pack.writestr('clothroom_test/stream/jbib_000_u.ydd',payload);pack.writestr('clothroom_test/stream/jbib_001_u.ydd',payload)
    pack.writestr('load-order.cfg','ensure clothroom_test\n');pack.writestr('clothroom_test/stream/ped.ymt',b'metadata')
   project={'items':[],'buildSettings':{'profile':'legacy-3889','gameBuild':3889,'edition':'legacy','drawablesPerType':128,'streamSizeMB':4}}
   output=build_services.finalize(source,root/'ready.zip',project,root)
   with zipfile.ZipFile(output)as pack:
    self.assertIn('3889',pack.read('target-game-build.txt').decode());self.assertEqual(json.loads(pack.read('build-plan.json'))['gameBuild'],3889)
    sibling='clothroom_test_stream_1/stream/jbib_001_u.ydd'
    self.assertEqual(pack.read(sibling),payload);self.assertEqual(pack.getinfo(sibling).compress_type,zipfile.ZIP_STORED)
    self.assertEqual(pack.read('clothroom_test/stream/jbib_000_u.ydd'),payload)
    self.assertEqual(pack.read('clothroom_test/stream/ped.ymt'),b'metadata')
    self.assertIn(b'ensure clothroom_test_stream_1',pack.read('load-order.cfg'))
 def test_numbered_collection_names_do_not_reuse_an_existing_resource(self):
  source={'id':'top','name':'jbib_000_u.ydd','resourceName':'input'}
  existing={'id':'manifest','name':'fxmanifest.lua','resourceName':'CLOTHROOM_STRESS_2'}
  items=[{'id':str(i),'name':'Top '+str(i),'nativeSource':'top','sourceResource':'input',
          'component':'jbib','gender':'male','order':i} for i in range(2)]
  project={'name':'stress','assets':[source,existing],'buildSettings':{'drawablesPerType':1}}
  self.assertEqual([collection for collection,_ in pack_builder.collection_slots(project,items)],
                   ['clothroom_stress_new','clothroom_stress_new_2'])
 def test_stream_split_keeps_existing_resource_and_updates_early_load_order(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);source=root/'input.zip';base='clothroom_test'
   payload=b'RSC7'+(165).to_bytes(4,'little')+b'a'*(3*1024**2)
   existing=base+'_stream_1'
   with zipfile.ZipFile(source,'w')as pack:
    pack.writestr('load-order.cfg',f'ensure {base}\nensure {existing}\n')
    pack.writestr(existing+'/fxmanifest.lua',b'existing manifest')
    for i in range(3):pack.writestr(f'{base}/stream/jbib_{i:03}_u.ydd',payload)
   output=build_services.finalize(source,root/'ready.zip',{'items':[],'buildSettings':{'streamSizeMB':4}},root)
   with zipfile.ZipFile(output)as pack:
    self.assertIsNone(pack.testzip())
    self.assertEqual(len({name.casefold() for name in pack.namelist()}),len(pack.namelist()))
    self.assertEqual(pack.read(existing+'/fxmanifest.lua'),b'existing manifest')
    for i in range(1,3):
     child=f'{base}_stream_{i+1}'
     self.assertEqual(pack.read(f'{child}/stream/jbib_{i:03}_u.ydd'),payload)
     self.assertIn(f'ensure {child}\n'.encode(),pack.read('load-order.cfg'))
if __name__=='__main__':unittest.main()
