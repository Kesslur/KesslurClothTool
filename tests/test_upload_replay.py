import base64,contextlib,hashlib,http.client,json,tempfile,threading,time,unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
import server
class UploadReplay(unittest.TestCase):
 def test_simultaneous_retries_write_the_chunk_once(self):
  with tempfile.TemporaryDirectory() as directory, contextlib.ExitStack() as stack:
   data=Path(directory)
   assets=data/'assets'
   assets.mkdir()
   stack.enter_context(patch.object(server,'DATA',data))
   stack.enter_context(patch.object(server,'ASSETS',assets))
   service=server.create_server(0)
   threading.Thread(target=service.serve_forever,daemon=True).start()
   stack.callback(service.server_close)
   stack.callback(service.shutdown)

   def post(path, payload):
    client=http.client.HTTPConnection('127.0.0.1',service.server_port,timeout=10)
    try:
     client.request('POST','/api/'+path,json.dumps(payload),headers={
         'Content-Type':'application/json','X-Clothroom-Token':server.TOKEN})
     response=client.getresponse()
     return response.status,json.loads(response.read())
    finally:
     client.close()

   content=b'Upload replay fixture' * 4096
   status, started=post('upload-start',{'name':'parallel.ydd','size':len(content)})
   self.assertEqual(status,200)
   target=data/'uploads'/(started['upload']+'.part')
   chunk={**started,'offset':0,'data':base64.b64encode(content).decode()}
   original_stat=Path.stat

   def delay_size_check(path, *args, **kwargs):
    result=original_stat(path,*args,**kwargs)
    if path == target and result.st_size == 0:
     time.sleep(.15)
    return result

   ready=threading.Barrier(2)

   def retry():
    ready.wait(timeout=5)
    return post('upload-chunk',chunk)

   with patch.object(Path,'stat',delay_size_check), ThreadPoolExecutor(max_workers=2) as workers:
    responses=list(workers.map(lambda _:retry(),range(2)))
   self.assertEqual([status for status,_ in responses],[200,200])
   self.assertEqual([reply['received'] for _,reply in responses],[len(content)]*2)
   self.assertEqual(sum(reply.get('replayed',False) for _,reply in responses),1)
   status,record=post('upload-finish',started)
   self.assertEqual(status,200)
   self.assertEqual((assets/record['id']).read_bytes(),content)
   self.assertEqual(record['id'],hashlib.sha256(content).hexdigest())

 def test_duplicate_chunk_is_verified_once_and_connection_is_reused(self):
  with tempfile.TemporaryDirectory()as tmp,contextlib.ExitStack()as stack:
   data=Path(tmp);assets=data/'assets';assets.mkdir();stack.enter_context(patch.object(server,'DATA',data));stack.enter_context(patch.object(server,'ASSETS',assets));service=server.create_server(0);threading.Thread(target=service.serve_forever,daemon=True).start();client=http.client.HTTPConnection('127.0.0.1',service.server_port,timeout=10)
   def post(path,body):
    client.request('POST','/api/'+path,json.dumps(body),headers={'Content-Type':'application/json','X-Clothroom-Token':server.TOKEN});response=client.getresponse();result=json.loads(response.read());self.assertEqual(response.version,11);return response.status,result
   def post_binary(key,offset,payload):
    client.request('POST','/api/upload-chunk-binary',payload,headers={
     'Content-Type':'application/octet-stream','X-Clothroom-Token':server.TOKEN,
     'X-Clothroom-Upload':key,'X-Clothroom-Offset':str(offset)
    })
    response=client.getresponse();result=json.loads(response.read());self.assertEqual(response.version,11)
    return response.status,result
   try:
    payload=b'archive payload'*10000;status,start=post('upload-start',{'name':'test.zip','size':len(payload)});port=client.sock.getsockname()[1];chunk={'upload':start['upload'],'offset':0,'data':base64.b64encode(payload).decode()};self.assertEqual(post('upload-chunk',chunk)[0],200);self.assertTrue(post('upload-chunk',chunk)[1]['replayed']);self.assertEqual(client.sock.getsockname()[1],port)
    bad={**chunk,'data':base64.b64encode(b'x'*len(payload)).decode()};self.assertEqual(post('upload-chunk',bad)[0],400)
    with patch.object(server,'store_asset_file',side_effect=AssertionError('Upload reread or copied the entire file')):status,record=post('upload-finish',{'upload':start['upload']})
    self.assertEqual(status,200);self.assertEqual(record['id'],hashlib.sha256(payload).hexdigest());self.assertEqual((assets/record['id']).read_bytes(),payload);self.assertFalse(list((data/'uploads').glob('*.part')))
    binary=payload+b'\x00\xff'
    status,start=post('upload-start',{'name':'binary.rar','size':len(binary)})
    self.assertEqual(status,200)
    key=start['upload'];split=len(payload)
    self.assertEqual(post_binary(key,split,binary[split:])[0],400)
    self.assertEqual(post_binary(key,0,binary[:split]),(200,{'received':split}))
    self.assertEqual(post_binary(key,0,binary[:split]),(200,{'received':split,'replayed':True}))
    self.assertEqual(post_binary(key,0,b'x'*split)[0],400)
    self.assertEqual(post_binary(key,split,binary[split:]),(200,{'received':len(binary)}))
    status,record=post('upload-finish',{'upload':key})
    self.assertEqual(status,200);self.assertEqual(record['id'],hashlib.sha256(binary).hexdigest())
    self.assertEqual((assets/record['id']).read_bytes(),binary)
    self.assertFalse(list((data/'uploads').glob('*.part')))
   finally:client.close();service.shutdown();service.server_close()
