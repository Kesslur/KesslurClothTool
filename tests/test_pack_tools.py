import unittest,sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from pack_tools import analyse,classify,resource_order,item_order,linux_path_checks,wardrobe_budget,replacement_checks,replacement_name

class PackToolsTests(unittest.TestCase):
 def test_catalog_counts_only_matching_slot_and_preserves_outfit_variant(self):
  import pack_catalog
  prefix='mp_m_freemode_01_wardrobe^'
  model=prefix+'jbib_000_u.ydd'
  def texture(identity,suffix,resource='matching'):
   return {'id':identity,'name':prefix+suffix,'resourceName':resource}
  assets=[texture('b','jbib_diff_000_b_uni.ytd'),texture('a','jbib_diff_000_a_uni.ytd'),
          texture('foreign','jbib_diff_000_c_uni.ytd','another'),texture('other','jbib_diff_001_a_uni.ytd')]
  item={'id':'top','name':'Top','gender':'male','nativeSource':'model','sourceName':model,'sourceResource':'matching'}
  project={'items':[item],'assets':assets,'outfits':[{'name':'Work','gender':'male','items':[{'id':'top','variation':'b'}]}]}
  catalog,outfits=pack_catalog.create(project,{})
  self.assertEqual((catalog[0]['collection'],catalog[0]['textures']),('wardrobe',2))
  self.assertEqual(outfits[0]['items'][0]['texture'],1)

 def test_linux_paths_and_cross_resource_stream_conflicts(self):
  model='mp_m_freemode_01^jbib_000_u.ydd'
  groups={'first':[{'resourcePath':'FXManifest.lua','text':"files {'meta/SHOP.meta', 'meta/ok.meta', 'meta/*.meta'}\n-- client_script 'CLIENT.lua'"},
                   {'resourcePath':'meta/shop.meta'},{'resourcePath':'meta/ok.meta'},{'resourcePath':'client.lua'},{'resourcePath':'stream/'+model}],
          'second':[{'resourcePath':'stream/'+model.upper()}]}
  warnings=linux_path_checks(groups,lambda asset:asset['text'].encode())
  self.assertEqual(len(warnings),3,warnings)
  self.assertTrue(any('FXManifest.lua' in warning for warning in warnings))
  self.assertTrue(any('meta/SHOP.meta' in warning for warning in warnings))
  self.assertTrue(any('first, second' in warning for warning in warnings))

 def test_metadata_budget_counts_actual_generated_files_by_gender(self):
  project={'buildSettings':{'gameBuild':3258,'edition':'legacy'}}
  generated=['r/stream/mp_f_freemode_01_pack.ymt','r/stream/mp_creaturemetadata_f_pack.ymt','r/stream/mp_m_freemode_01_pack.ymt','r/stream/other.ymt']
  budget=wardrobe_budget(project,['r/stream/mp_m_freemode_01_existing.ymt'],generated)
  self.assertEqual(budget['estimatedSlotsPerGender'],8)
  self.assertEqual(budget['generated']['female'],{'collections':1,'creatureMetadata':1})
  self.assertEqual(budget['imported']['male']['collections'],1)
  self.assertTrue(all(sum(counts.values())==0 for counts in wardrobe_budget(project,[],['replacement/stream/hat.ydd'])['generated'].values()))
  report=analyse({'assets':[],'items':[],**project},lambda asset:b'',generated=[f'r/stream/mp_m_freemode_01_pack_{i}.ymt' for i in range(9)])
  self.assertTrue(any('9 packaged YMT' in warning for warning in report['warnings']))

 def test_replacement_identity_case_gender_and_duplicate(self):
  name='MP_M_FREEMODE_01_P^p_head_000.ydd'
  original={'id':'hat','name':name}
  item={'name':'First','nativeSource':'hat','sourceName':name,'gender':'female','component':'p_head'}
  project={'assets':[original],'items':[item,item|{'name':'Second'}],'buildSettings':{'mode':'replace-original'}}
  warnings=replacement_checks(project,[name.lower()])
  self.assertTrue(any('original filename case' in warning for warning in warnings))
  self.assertTrue(any('same replacement slot' in warning for warning in warnings))
  self.assertTrue(any('gender or clothing type' in warning for warning in warnings))
  self.assertEqual(replacement_name('p_head_000.ydd','male'),'mp_m_freemode_01_p^p_head_000.ydd')

 def test_duplicate_clothing_includes_unassigned_items(self):
  project={'assets':[{'id':'shared','name':'p_head_000.ydd','sourcePath':None,'resourceName':None}],
           'items':[{'name':'Unassigned hat','nativeSource':'shared'},
                    {'name':'Assigned hat','model':'shared','gender':'male'},
                    {'name':'Unique hat','model':'unique','gender':'custom'}]}
  self.assertEqual(analyse(project,lambda asset:b'')['duplicateClothing'],[
   [{'name':'Unassigned hat','gender':None},{'name':'Assigned hat','gender':'male'}]])
 def test_categories_and_numeric_order(self):
  info=classify({'name':'mp_f_freemode_01_demo^jbib_diff_012_b_uni.ytd'})
  self.assertEqual((info['gender'],info['component'],info['drawable'],info['kind']),('female','jbib',12,'ytd'))
  items=[{'name':'Top','component':'jbib','sourceName':name}for name in ['jbib_010_u.ydd','jbib_002_u.ydd','jbib_001_u.ydd']]
  self.assertEqual([i['sourceName']for i in sorted(items,key=item_order)],['jbib_001_u.ydd','jbib_002_u.ydd','jbib_010_u.ydd'])
 def test_dependencies_and_external_requirements(self):
  groups={name:[{'resourcePath':'fxmanifest.lua','text':text}]for name,text in {'a':"dependencies {'z','framework'}",'z':"-- dependency 'a'\ngame 'gta5'"}.items()}
  order,external=resource_order(groups,lambda a:a['text'].encode())
  self.assertEqual(order,['z','a']);self.assertEqual(external,['framework'])
 def test_dependency_cycle(self):
  groups={name:[{'resourcePath':'fxmanifest.lua','text':"dependency '"+other+"'"}]for name,other in [('a','b'),('b','a')]}
  with self.assertRaisesRegex(ValueError,'cycle'):resource_order(groups,lambda a:a['text'].encode())
