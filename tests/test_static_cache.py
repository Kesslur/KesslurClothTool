import hashlib,pathlib,tempfile,threading,unittest,urllib.request,urllib.error
from unittest.mock import patch
import server

class StaticCacheTests(unittest.TestCase):
 def test_frontend_revalidates_and_changed_content_is_not_stale(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=pathlib.Path(tmp);(root/'app').mkdir();file=root/'app/example.js';file.write_bytes(b'export const value=1;');(root/'app/index.html').write_text('<html>Studio</html>')
   with patch.object(server,'ROOT',root):
    http=server.LocalServer(('127.0.0.1',0),server.Handler);thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start();url='http://127.0.0.1:'+str(http.server_port)
    try:
     with urllib.request.urlopen(url+'/app/example.js')as response:
      self.assertEqual(response.read(),file.read_bytes());etag=response.headers['ETag'];self.assertEqual(response.headers['Cache-Control'],'private, no-cache')
     with self.assertRaises(urllib.error.HTTPError)as cached:urllib.request.urlopen(urllib.request.Request(url+'/app/example.js',headers={'If-None-Match':etag}))
     self.assertEqual(cached.exception.code,304);self.assertEqual(cached.exception.read(),b'');cached.exception.close()
     file.write_bytes(b'export const value=2;')
     with urllib.request.urlopen(urllib.request.Request(url+'/app/example.js',headers={'If-None-Match':etag}))as response:self.assertEqual(response.read(),file.read_bytes());self.assertNotEqual(response.headers['ETag'],etag)
     with urllib.request.urlopen(url+'/')as response:self.assertEqual(response.headers['Cache-Control'],'no-store');self.assertIsNone(response.headers.get('ETag'))
    finally:http.shutdown();http.server_close();thread.join()
