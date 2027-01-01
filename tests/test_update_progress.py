import io,uuid,zipfile,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
import work_progress,archives,native_assets
class UpdateProgress(unittest.TestCase):
 def test_nested_export_progress_maps_to_whole_job(self):
  identity=str(uuid.uuid4());work_progress.begin(identity)
  with work_progress.phase(20,80):
   with work_progress.phase(50,100):work_progress.update('Model',1,2)
  state=work_progress.get(identity);self.assertEqual(state['total'],10000);self.assertEqual(state['done'],6500);self.assertIn('1 / 2',state['label'])
  work_progress.update('Next',1,2);self.assertEqual(work_progress.get(identity)['total'],2)
 def test_zip_progress_counts_actual_supported_bytes(self):
  with tempfile.TemporaryDirectory()as tmp:
   file=Path(tmp)/'pack.zip'
   with zipfile.ZipFile(file,'w')as z:z.writestr('model.ydd',b'x'*1048577);z.writestr('ignored.exe',b'x'*30);z.writestr('texture.ytd',b'y'*100)
   with patch.object(work_progress,'update')as update:result=archives.read_archive(file,'.zip')
   self.assertEqual(len(result),2);self.assertEqual(update.call_args.args[1:],(1048677,1048677));self.assertGreater(update.call_count,2)
 def test_archive_timeout_is_an_import_error_not_a_dropped_connection(self):
  with patch.object(archives.shutil,'which',return_value='tar'),patch.object(archives.subprocess,'run',side_effect=subprocess.TimeoutExpired('tar',120)):
   with self.assertRaisesRegex(ValueError,'Extract this pack to a folder'):archives.read_archive(Path('large.rar'),'.rar')
 def test_archive_cancel_does_not_wait_for_extraction(self):
  import http.client,json,threading,time,server
  from concurrent.futures import ThreadPoolExecutor
  with tempfile.TemporaryDirectory()as tmp:
   assets=Path(tmp)/'assets';assets.mkdir();identity='a'*64;source=assets/identity
   with zipfile.ZipFile(source,'w') as archive:archive.writestr('model.ydd',b'fixture')
   started=threading.Event()
   def extract(path,extension,*,sink,cancelled,stream_sink,source_name=None,warnings=None,data=None):
    started.set();deadline=time.monotonic()+3
    while not cancelled()and time.monotonic()<deadline:time.sleep(.02)
    if cancelled():raise ValueError('Import cancelled')
    raise ValueError('Cancellation could not reach the extractor')
   def post(path,body):
    client=http.client.HTTPConnection('127.0.0.1',service.server_port,timeout=8)
    try:
     client.request('POST','/api/'+path,json.dumps(body),headers={'Content-Type':'application/json','X-Clothroom-Token':server.TOKEN})
     response=client.getresponse();return response.status,json.loads(response.read())
    finally:client.close()
   with patch.object(server,'ASSETS',assets),patch.object(archives,'read_archive',side_effect=extract):
    service=server.create_server(0);threading.Thread(target=service.serve_forever,daemon=True).start()
    operation=str(uuid.uuid4())
    try:
     with ThreadPoolExecutor(max_workers=1)as pool:
      request=pool.submit(post,'import-archive',{'id':identity,'name':'fixture.zip','operation':operation})
      self.assertTrue(started.wait(3))
      self.assertEqual(post('import-cancel',{'operation':operation})[0],200)
      self.assertEqual(request.result(timeout=5),(400,{'error':'Import cancelled'}))
      self.assertEqual(post('import-finished',{'operation':operation})[0],200)
    finally:service.shutdown();service.server_close()
 def test_corrupt_child_does_not_discard_readable_clothing(self):
  with tempfile.TemporaryDirectory() as temp:
   folder=Path(temp)
   source=folder/'mixed.zip'
   with zipfile.ZipFile(source,'w') as archive:
    archive.writestr('readable.obj',b'sample mesh')
    archive.writestr('broken.zip',b'corrupt compressed data')
   warnings=[]
   self.assertEqual(archives.read_archive(source,'.zip',warnings=warnings),[('readable.obj',b'sample mesh')])
   self.assertEqual([warning['name'] for warning in warnings],['broken.zip'])
   (folder/'broken.rar').write_bytes(b'invalid')
   warnings=[]
   sink=lambda name,path:{'size':path.stat().st_size}
   entries=archives.read_folders([str(folder)],sink,lambda:False,warnings=warnings)
   self.assertEqual([name for name,_ in entries],[folder.name+'/mixed.zip/readable.obj'])
   self.assertEqual({warning['name'] for warning in warnings},{folder.name+'/broken.rar',folder.name+'/mixed.zip/broken.zip'})
 def test_bad_crc_preserves_models_on_both_sides_of_damaged_entry(self):
  with tempfile.TemporaryDirectory() as temp:
   source=Path(temp)/'mixed.zip'
   with zipfile.ZipFile(source,'w') as archive:
    archive.writestr('first.obj',b'first mesh')
    archive.writestr('broken.png',b'damaged texture data')
    archive.writestr('last.obj',b'last mesh')
   source.write_bytes(source.read_bytes().replace(b'damaged texture data',b'altered texture data',1))
   warnings=[]
   self.assertEqual(archives.read_archive(source,'.zip',warnings=warnings),[('first.obj',b'first mesh'),('last.obj',b'last mesh')])
   self.assertEqual([warning['name'] for warning in warnings],['broken.png'])
   self.assertIn('CRC',warnings[0]['reason'])
 def test_wrapped_single_player_payloads_keep_archive_context(self):
  import sp_import
  with tempfile.TemporaryDirectory() as tmp:
   source=Path(tmp)/'manual-install.zip'
   with zipfile.ZipFile(source,'w') as archive:
    archive.writestr('mod/meta.rpf',b'metadata')
    archive.writestr('mod/mp_m_freemode_eup_01.rpf',b'clothing')
   def read_rpf(payload,name,sink,cancelled,*,identity):
    if payload.read_bytes()==b'metadata':
     raise sp_import.NoFreemodeModels('No freemode models')
    self.assertEqual(name,'mod/mp_m_freemode_eup_01.rpf')
    self.assertTrue(identity.endswith('!'+name))
    canonical=sp_import.garment_name(name+'/jbib_003_u.ydd')[0]
    return [(name+'/jbib_003_u.ydd',canonical)]
   with patch.object(sp_import,'read_single_player',side_effect=read_rpf):
    self.assertEqual(archives.read_archive(source,'.zip'),[
     ('mod/mp_m_freemode_eup_01.rpf/jbib_003_u.ydd','mp_m_freemode_01_mp_m_freemode_eup_01^jbib_003_u.ydd')])

 def test_native_timeout_preserves_actionable_error(self):
  with patch.object(native_assets.subprocess,'run',side_effect=subprocess.TimeoutExpired('Native',120)):
   with self.assertRaisesRegex(ValueError,'original file was kept'):native_assets.bridge('encode',Path('model.xml'),Path('out'))

 def test_shared_geometry_inspections_retain_each_texture_set(self):
  import json,hashlib,pack_review
  with tempfile.TemporaryDirectory()as tmp:
   data=Path(tmp);model='a'*64;assets=[];items=[]
   for index,scope in enumerate(['one','two']):
    source={'id':model,'name':'mp_m_freemode_01^jbib_000_u.ydd','resourceName':scope}
    texture={'id':str(index+1)*64,'name':'mp_m_freemode_01^jbib_diff_000_a_uni.ytd','resourceName':scope}
    assets.extend([source,texture]);items.append({'id':scope,'name':scope,'model':model,'nativeSource':model,'sourceName':source['name'],'sourceResource':scope,'gender':'male','component':'jbib'})
    (data/source['id']).write_bytes(b'source');(data/texture['id']).write_bytes(b'texture')
    signature=hashlib.sha256(json.dumps([(texture['id'],texture['name'])]).encode()).hexdigest();folder=data/'inspection-cache'/model;folder.mkdir(parents=True,exist_ok=True)
    report={'externalSignature':signature,'levels':{k:{'vertices':100,'triangles':50}for k in ['DrawableModelsHigh','DrawableModelsMedium','DrawableModelsLow']},'issues':[],'embedded':[],'external':[],'scope':scope}
    (folder/('report-v2-'+signature+'.json')).write_text(json.dumps(report))
   project={'name':'Shared','assets':assets,'items':items}
   for item in items:
    cached=pack_review.inspect_model(project,item,lambda i:data/i,data);self.assertEqual(cached['scope'],item['id'])
   result=pack_review.review(project,lambda i:data/i,data);self.assertEqual(result['checkedModels'],2);self.assertEqual(result['uninspectedModels'],0)
