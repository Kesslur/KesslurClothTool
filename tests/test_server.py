import base64, hashlib, io, json, pathlib, sys, tempfile, threading, unittest, urllib.request, urllib.error, zipfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server

class ServerTests(unittest.TestCase):
 def test_preview_only_loads_matching_or_explicit_cloth(self):
  from unittest.mock import patch
  model=self.upload('jbib_000_u.ydd',b'model')
  other=self.upload('jbib_001_u.yld',b'unrelated')
  matching=self.upload('JBIB_000_U.YLD',b'matching')
  body={'id':model['id'],'name':model['name'],'gender':'male','assets':[other]}
  with patch('native_assets.preview_model',return_value={'ok':True}),patch('cloth_physics.decode',return_value={'points':[]}) as decode:
   self.assertEqual(self.request('/api/native-preview',body)[0],200)
   decode.assert_not_called()
   self.assertEqual(self.request('/api/native-preview',body|{'assets':[other,matching]})[0],200)
   self.assertEqual(decode.call_args.args[0],server.asset_path(matching['id']))
   self.assertEqual(self.request('/api/native-preview',body|{'cloth':other['id']})[0],200)
   self.assertEqual(decode.call_args.args[0],server.asset_path(other['id']))

 def test_preview_keeps_gender_collection_textures_separate(self):
  from unittest.mock import patch
  model=self.upload('mp_f_freemode_01_demo^jbib_000_u.ydd',b'model')
  female=self.upload('mp_f_freemode_01_demo^jbib_diff_000_a_uni.ytd',b'female');male=self.upload('mp_m_freemode_01_demo^jbib_diff_000_a_uni.ytd',b'male')
  with patch('native_assets.preview_model',return_value={'ok':True})as preview:
   status,_=self.request('/api/native-preview',{'id':model['id'],'name':model['name'],'gender':'female','assets':[female,male]})
   self.assertEqual(status,200);self.assertEqual([a[0]for a in preview.call_args.args[3]],[female['name']])
   status,cached=self.request('/api/native-preview',{'id':model['id'],'name':model['name'],'gender':'female','assets':[female,male]})
   self.assertEqual(status,200);self.assertEqual(json.loads(cached),{'ok':True});self.assertEqual(preview.call_count,1)
 def test_preview_uses_first_available_variation_without_an_a_file(self):
  from unittest.mock import patch
  model=self.upload('jbib_031_u.ydd',b'model')
  first=dict(self.upload('jbib_diff_031_c_uni.ytd',b'original'),resourceName='sheriff')
  second=dict(self.upload('jbib_diff_031_d_uni.ytd',b'other colour'),resourceName='sheriff')
  unrelated=dict(self.upload('jbib_diff_031_a_uni.ytd',b'unrelated'),resourceName='another import')
  body={'id':model['id'],'name':model['name'],'gender':'female','resource':'sheriff','assets':[second,unrelated,first]}
  with patch('native_assets.preview_model',return_value={'ok':True}) as preview:
   self.assertEqual(self.request('/api/native-preview',body)[0],200)
   self.assertEqual(preview.call_args.args[3],[(first['name'],server.asset_path(first['id']))])
   self.assertEqual(self.request('/api/native-preview',body|{'variation':second['id']})[0],200)
   self.assertEqual(preview.call_args.args[3],[(second['name'],server.asset_path(second['id']))])

 def test_launcher_uses_exclusive_ports_and_falls_back(self):
  occupied=self.http.server_port
  with self.assertRaises(OSError):server.create_server(port=occupied)
  other=server.create_server(preferred_port=occupied)
  try:
   self.assertNotEqual(other.server_port,occupied)
   with self.assertRaises(OSError):server.ThreadingHTTPServer(('127.0.0.1',other.server_port),server.Handler)
  finally:other.server_close()
 def test_loose_clothing_does_not_use_another_resources_textures(self):
  from unittest.mock import patch
  model=self.upload('jbib_000_u.ydd',b'model');other=dict(model,resourceName='other',resourcePath='stream/jbib_000_u.ydd')
  texture=self.upload('jbib_diff_000_a_uni.ytd',b'loose');foreign=dict(self.upload('jbib_diff_000_a_uni.ytd',b'foreign'),resourceName='other',resourcePath='stream/jbib_diff_000_a_uni.ytd')
  project=self.project();project['assets']=[other,foreign,model,texture]
  item={'id':'loose','name':'Loose top','nativeSource':model['id'],'sourceName':model['name'],'sourceResource':None}
  with patch('native_assets.bake_model',return_value=(b'compiled',{}))as bake:
   self.assertEqual(server.bake_native_item(item,project),(b'model',{}))
   bake.assert_not_called()
   item['fit']={'position':[0.1,0,0]}
   server.bake_native_item(item,project)
   self.assertEqual([a['id']for a in bake.call_args.args[4]],[texture['id']])
 def test_clothing_zip_paints_only_the_named_slot_when_two_textures_share_bytes(self):
  from io import BytesIO
  from unittest.mock import patch
  from zipfile import ZipFile
  model=self.upload('jbib_000_u.ydd',b'model')
  first=self.upload('jbib_diff_000_a_uni.ytd',b'original')
  second=self.upload('jbib_diff_000_b_uni.ytd',b'original')
  self.assertEqual(first['id'],second['id'])
  project=self.project();project['assets']=[model,first,second]
  item={'id':'top','name':'Top','nativeSource':model['id'],'nativeTextureSource':first['id'],
        'nativeTextureSlot':1,'colour':'#ff3300'}
  orders=[
   ('active', {}, [], (b'original',b'#ff3300')),
   ('reordered', {}, [second['name'],first['name']], (b'#ff3300',b'original')),
   ('inactive', {first['name']:{'colour':'#00cc00'}}, [], (b'#00cc00',b'#ff3300')),
   ('legacy', {first['id']:{'colour':'#cccccc'}}, [], (b'#cccccc',b'#ff3300')),
  ]
  def bake(source,name,cache,gender,companions,edits,fit,image,tint,**kwargs):
   return b'model',{companions[0]['id']:tint.encode()}
  with patch('native_assets.bake_model',side_effect=bake):
   for label,appearances,order,expected in orders:
    with self.subTest(label=label):
     current=item|{'textureVariations':appearances,'textureSlotOrder':order}
     output=BytesIO();server.write_clothing_zip(project,[current],output)
     with ZipFile(output) as archive:
      self.assertEqual(archive.read(model['name']),b'model')
      self.assertEqual((archive.read(first['name']),archive.read(second['name'])),expected)
 def test_history_restores_only_the_selected_colour_for_identical_texture_files(self):
  import project_history
  model=self.upload('jbib_000_u.ydd',b'model')
  first=self.upload('jbib_diff_000_a_uni.ytd',b'original')
  second=self.upload('jbib_diff_000_b_uni.ytd',b'original')
  project=self.project();project['assets']=[model,first,second]
  saved={'id':'top','nativeSource':model['id'],'nativeTextureSource':first['id'],
         'nativeTextureSlot':0,'colour':'#0000ff',
         'textureVariations':{second['name']:{'colour':'#00cc00'}}}
  project['items']=[saved]
  project_history.record(server.DATA,project)
  point=project_history.listing(server.DATA,project['id'])[0]['id']
  current=saved|{'nativeTextureSlot':1,'colour':'#ff0000','textureVariations':{}}
  live=project|{'items':[current],'assets':[dict(reversed(list(asset.items())))for asset in project['assets']]}
  status,body=self.request('/api/history-restore',{'project':live,'restore':point,'item':'top','variation':second['id']})
  self.assertEqual(status,200)
  restored=json.loads(body)
  self.assertEqual(restored['items'][0]['colour'],'#00cc00')
  self.assertEqual(restored['items'][0]['textureVariations'],{second['name']:{'texture':None,'colour':'#00cc00'}})
  self.assertEqual(restored['assets'],live['assets'])
 def test_outfit_zip_uses_the_new_drawable_number_for_each_texture_variation(self):
  from io import BytesIO
  from zipfile import ZipFile
  prefix='mp_f_freemode_01_coats^'
  fixtures={'jbib_018_u.ydd':b'first model','jbib_diff_018_a_uni.ytd':b'first A',
            'jbib_diff_018_b_uni.ytd':b'first B','jbib_019_u.ydd':b'second model',
            'jbib_diff_019_a_uni.ytd':b'second A','jbib_diff_019_c_uni.ytd':b'second C'}
  records={name:self.upload(prefix+name,data) for name,data in fixtures.items()}
  items=[{'id':'first','name':'First','component':'jbib','nativeSource':records['jbib_018_u.ydd']['id']},
         {'id':'second','name':'Second','component':'jbib','nativeSource':records['jbib_019_u.ydd']['id']}]
  project=self.project()|{'assets':list(records.values()),'items':items}
  status,content=self.request('/api/native-export',{'project':project,'items':['first','second'],
                                                   'drawableNumbers':{'first':1,'second':0}})
  self.assertEqual(status,200)
  with ZipFile(BytesIO(content)) as output:
   self.assertIsNone(output.testzip())
   files={name.split('^')[-1]:output.read(name) for name in output.namelist()}
  self.assertEqual(files,{'jbib_001_u.ydd':b'first model','jbib_diff_001_a_uni.ytd':b'first A',
                          'jbib_diff_001_b_uni.ytd':b'first B','jbib_000_u.ydd':b'second model',
                          'jbib_diff_000_a_uni.ytd':b'second A','jbib_diff_000_c_uni.ytd':b'second C'})
 def test_chunked_upload_limits_and_offsets(self):
  def post(path,body):
   status,result=self.request('/api/'+path,body);return status,json.loads(result)
  self.assertEqual(post('upload-start',{'name':'large.rar','size':100*1024**3+1})[0],400)
  status,result=post('upload-start',{'name':'large.rar','size':100*1024**3});self.assertEqual(status,200)
  key=result['upload'];self.assertEqual(post('upload-finish',{'upload':key})[0],400)
  self.assertEqual(post('upload-chunk',{'upload':key,'offset':1,'data':'YQ=='})[0],400)
  self.assertEqual(post('upload-cancel',{'upload':key})[0],200)
  _,result=post('upload-start',{'name':'small.bin','size':6});key=result['upload']
  for offset,part in [(0,b'abc'),(3,b'def')]:self.assertEqual(post('upload-chunk',{'upload':key,'offset':offset,'data':base64.b64encode(part).decode()})[0],200)
  status,result=post('upload-finish',{'upload':key});self.assertEqual(status,200);self.assertEqual(server.asset_path(result['id']).read_bytes(),b'abcdef')
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();server.DATA=pathlib.Path(self.tmp.name);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
  self.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.url='http://127.0.0.1:'+str(self.http.server_port)
 def tearDown(self):self.http.shutdown();self.http.server_close();self.tmp.cleanup()
 def request(self,path,data=None,token=True,host=None):
  headers={'Content-Type':'application/json'}
  if token:headers['X-Clothroom-Token']=server.TOKEN
  if host:headers['Host']=host
  req=urllib.request.Request(self.url+path,data=json.dumps(data).encode() if data is not None else None,headers=headers)
  try:
   with urllib.request.urlopen(req) as r:return r.status,r.read()
  except urllib.error.HTTPError as e:
   with e:return e.code,e.read()
 def project(self):return {'format':'clothroom/1','id':'test-project','name':'Test pack','assets':[],'items':[],'ped':None}
 def upload(self,name,data):
  status,body=self.request('/api/assets',{'name':name,'data':base64.b64encode(data).decode()});self.assertEqual(status,200);return json.loads(body)
 def test_session_and_static(self):
  status,body=self.request('/');self.assertEqual(status,200);self.assertIn(b'KesslurClothTool',body)
  self.assertEqual(self.request('/vendor/three.module.js')[0],200)
  self.assertEqual(json.loads(self.request('/api/session')[1])['token'],server.TOKEN)
 def test_write_requires_token(self):self.assertEqual(self.request('/api/save',self.project(),False)[0],403)
 def test_binary_thumbnail_uses_existing_cache_and_preserves_png(self):
  from PIL import Image
  key='a'*64
  image=io.BytesIO()
  Image.new('RGBA',(320,384),(3,7,11,127)).save(image,format='PNG')
  png=image.getvalue()
  headers={'Content-Type':'image/png','X-Clothroom-Token':server.TOKEN,'X-Clothroom-Thumbnail':key}
  with urllib.request.urlopen(urllib.request.Request(self.url+'/api/thumbnail-cache-png',data=png,headers=headers)) as response:
   record=json.load(response)
  self.assertEqual(server.asset_path(record['id']).read_bytes(),png)
  self.assertEqual(json.loads(self.request('/api/thumbnail-cache',{'keys':[key]})[1]),{key:record})
  status,old=self.request('/api/thumbnail-cache',{'key':key,'data':base64.b64encode(png).decode()})
  self.assertEqual((status,json.loads(old)),(200,record))
 def test_reject_foreign_host(self):self.assertEqual(self.request('/api/session',host='evil.example')[0],403)
 def test_asset_content_addressing(self):
  a=self.upload('test.bin',b'example');self.assertEqual(a['id'],hashlib.sha256(b'example').hexdigest());self.assertEqual(self.request('/assets/'+a['id']+'/test.bin')[1],b'example')
 def test_save_and_backup(self):
  p=self.project();self.assertEqual(self.request('/api/save',p)[0],200);p['name']='Changed';self.request('/api/save',p);self.assertEqual(json.loads((server.PROJECTS/'test-project.backup.json').read_text())['name'],'Test pack');self.assertEqual(json.loads(self.request('/api/projects/test-project')[1])['name'],'Changed')
 def test_reject_missing_asset(self):
  p=self.project();p['assets']=[{'id':'a'*64,'name':'missing.glb'}];self.assertEqual(self.request('/api/save',p)[0],400)
 def test_review_reports_missing_file_and_saved_references_survive(self):
  asset=self.upload('mp_m_freemode_01^jbib_000_u.ydd',b'native-placeholder');project=self.project();project['assets']=[asset]
  self.assertEqual(self.request('/api/save',project)[0],200)
  server.asset_path(asset['id']).unlink()
  status,body=self.request('/api/pack-review',{'project':project});self.assertEqual(status,200);self.assertTrue(any(issue['code']=='missing-file'for issue in json.loads(body)['issues']))
  self.assertEqual(self.request('/api/save',project)[0],200)
  project['assets'].append({'id':'b'*64,'name':'fabricated.glb'});self.assertEqual(self.request('/api/save',project)[0],400)
 def test_portable_roundtrip(self):
  a=self.upload('image.png',b'png-fixture');p=self.project();p['assets']=[a];status,data=self.request('/api/export',p);self.assertEqual(status,200)
  with zipfile.ZipFile(io.BytesIO(data))as z:self.assertEqual(z.read('assets/'+a['id']),b'png-fixture')
  status,body=self.request('/api/restore',{'data':base64.b64encode(data).decode()});self.assertEqual(status,200);self.assertEqual(json.loads(body),p)
 def test_build_rejects_preview_only(self):self.assertEqual(self.request('/api/build',self.project())[0],400)
 def test_native_export_preserves_bytes(self):
  manifest=self.upload('fxmanifest.lua',b"fx_version 'cerulean'\ngame 'gta5'\n");manifest['resourcePath']='fxmanifest.lua';model=self.upload('uppr_000_u.ydd',b'RSC7-native-fixture');model['resourcePath']='stream/uppr_000_u.ydd';p=self.project();p['assets']=[manifest,model];status,data=self.request('/api/build',p);self.assertEqual(status,200)
  with zipfile.ZipFile(io.BytesIO(data))as z:
   self.assertEqual(z.read('Test_pack/stream/uppr_000_u.ydd'),b'RSC7-native-fixture')
   self.assertIn('clothroom_inspector/client.lua',z.namelist())
   report=json.loads(z.read('pack-report.json'))
   self.assertEqual(report['wardrobeBudget']['generated']['female'],{'collections':0,'creatureMetadata':0})
 def test_pack_checks_reports_linux_manifest_case_and_3258_budget(self):
  manifest=self.upload('fxmanifest.lua',b"files {'meta/SHOP.meta'}\n");manifest['resourcePath']='fxmanifest.lua'
  shop=self.upload('shop.meta',b'<ShopPedApparel/>');shop['resourcePath']='meta/shop.meta'
  p=self.project();p['assets']=[manifest,shop];p['buildSettings']={'gameBuild':3258,'edition':'legacy'}
  status,data=self.request('/api/pack-checks',p);self.assertEqual(status,200)
  report=json.loads(data)
  self.assertEqual(report['wardrobeBudget']['estimatedSlotsPerGender'],8)
  self.assertTrue(any('meta/SHOP.meta' in warning and 'Linux' in warning for warning in report['warnings']))
 def test_multiple_resources_keep_collection_boundaries(self):
  p=self.project()
  for name in ('police_clothes','civilian_clothes'):
   manifest=self.upload('fxmanifest.lua',b"fx_version 'cerulean'\ngame 'gta5'\n");manifest.update(resourcePath='fxmanifest.lua',resourceName=name)
   model=self.upload('uppr.ydd',name.encode());model.update(resourcePath='stream/uppr.ydd',resourceName=name);p['assets'].extend([manifest,model])
  status,data=self.request('/api/build',p);self.assertEqual(status,200)
  with zipfile.ZipFile(io.BytesIO(data))as z:
   for name in ('police_clothes','civilian_clothes'):self.assertEqual(z.read(name+'/stream/uppr.ydd'),name.encode());self.assertIn(('ensure '+name).encode(),z.read('INSTALL.txt'))
 def test_duplicate_native_paths_fail(self):
  a=self.upload('fxmanifest.lua',b'manifest');a['resourcePath']='fxmanifest.lua';p=self.project();p['assets']=[a,a];self.assertEqual(self.request('/api/build',p)[0],400)
 def test_identical_models_keep_logical_resource_identity(self):
  records=[{'id':'a'*64,'name':'jbib_000_u.ydd','resourceName':'original','resourcePath':'stream/jbib_000_u.ydd'}]
  item={'nativeSource':'a'*64,'sourceName':'jbib_000_u.ydd','sourceResource':None,'isResourceItem':False}
  self.assertIsNone(server.native_target(item,records));item.update(sourceResource='original',isResourceItem=True);self.assertEqual(server.native_target(item,records),records[0]);item['forceNew']=True;self.assertIsNone(server.native_target(item,records))
 def test_path_traversal_rejected(self):
  for path in ('../escape','/absolute','C:/escape','a/../../escape','a//b'):
   with self.assertRaises(ValueError):server.safe_relative(path)
  self.assertEqual(self.request('/server.py')[0],404)
 def test_archive_integrity(self):
  a=self.upload('x.bin',b'original');p=self.project();p['assets']=[a];out=io.BytesIO()
  with zipfile.ZipFile(out,'w')as z:z.writestr('project.clothroom.json',json.dumps(p));z.writestr('assets/'+a['id'],b'wrong')
  self.assertEqual(self.request('/api/restore',{'data':base64.b64encode(out.getvalue()).decode()})[0],400)
  self.assertFalse(server.asset_location(hashlib.sha256(b'wrong').hexdigest()).exists())
  self.assertEqual(server.asset_location(a['id']).read_bytes(),b'original')

 def test_recovery_keeps_saved_project_and_rejects_stale_journal(self):
  project=self.project();status,payload=self.request('/api/save',project);base=json.loads(payload)['base'];self.assertEqual(status,200)
  changed={**project,'name':'Interrupted edit'};self.assertEqual(self.request('/api/recovery',{'id':project['id'],'project':changed,'base':base})[0],200)
  self.assertEqual(json.loads(self.request('/api/recovery/'+project['id'])[1])['project']['name'],'Interrupted edit')
  self.assertEqual(json.loads((server.PROJECTS/(project['id']+'.json')).read_text())['name'],'Test pack')
  newer={**project,'name':'Later saved version'};self.request('/api/save',newer)
  self.assertFalse(json.loads(self.request('/api/recovery',{'id':project['id'],'project':changed,'base':base})[1])['saved'])
  self.assertNotIn('project',json.loads(self.request('/api/recovery/'+project['id'])[1]))
 def test_unsaved_packs_are_not_silently_journaled(self):
  project=self.project();result=json.loads(self.request('/api/recovery',{'id':project['id'],'project':project})[1]);self.assertFalse(result['saved'])
 def test_efficiency_preferences_and_assignments_persist(self):
  self.assertEqual(self.request('/api/efficiency-settings',{'exportProfile':'legacy-3889'})[0],200)
  self.assertEqual(json.loads(self.request('/api/efficiency-settings')[1])['exportProfile'],'legacy-3889')
  self.assertEqual(self.request('/api/import-decisions',{'id':'a'*64,'gender':'male','component':'jbib'})[0],200)
  self.assertEqual(json.loads(self.request('/api/import-decisions')[1])['a'*64]['component'],'jbib')
  self.assertEqual(self.request('/api/efficiency-settings',{'exportProfile':'fake'})[0],400)

if __name__=='__main__':unittest.main(verbosity=2)
