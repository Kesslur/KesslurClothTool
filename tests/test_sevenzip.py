import hashlib,io,subprocess,sys,tempfile,unittest,zlib
from pathlib import Path
from unittest.mock import patch
import archives,sevenzip
class SevenZipTests(unittest.TestCase):
 def test_entry_crc_is_checked_before_the_last_bytes_are_returned(self):
  data=b'valid texture bytes';events=[];stream=sevenzip.EntryStream(io.BytesIO(data),len(data),zlib.crc32(data),events.append)
  self.assertEqual(stream.read(),data);self.assertEqual(stream.read(),b'');self.assertEqual(sum(events),len(data))
  stream=sevenzip.EntryStream(io.BytesIO(data),len(data),1,lambda n:None)
  with self.assertRaisesRegex(ValueError,'checksum'):stream.read()
 @unittest.skipUnless(sevenzip.DECODER.is_file(),'Bundled Windows decoder required')
 def test_solid_unicode_archive_preserves_each_file(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);files={'model.obj':b'v 0 0 0\nf 1 1 1','textures/café.ytd':bytes(range(256))*2048,'ignored.exe':b'not imported'}
   for name,data in files.items():p=root/'input'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
   archive=root/'solid.7z';result=subprocess.run([str(sevenzip.DECODER),'a','-t7z','-ms=on',str(archive),'.'],cwd=root/'input',capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));self.assertEqual(result.returncode,0,result.stderr)
   actual=dict(archives.read_archive(archive,'.7z'));self.assertEqual(actual,{name:data for name,data in files.items()if not name.endswith('.exe')})
   streamed=dict(archives.read_archive(archive,'.7z',stream_sink=lambda name,chunks:b''.join(chunks)))
   self.assertEqual(streamed,actual)
 def test_truncated_entry_does_not_pass(self):
  stream=sevenzip.EntryStream(io.BytesIO(b'ab'),5,None,lambda n:None);self.assertEqual(stream.read(),b'ab')
  with self.assertRaisesRegex(ValueError,'ended'):stream.read()
 def test_extractor_timeout_after_the_last_entry(self):
  data=b'complete model'
  rows=[{'name':'model.obj','size':len(data),'crc':zlib.crc32(data)}]
  start_process=subprocess.Popen
  children=[]
  def hanging_decoder(*args,**kwargs):
   code=f'import sys,time;sys.stdout.buffer.write({data!r});sys.stdout.flush();time.sleep(5)'
   child=start_process([sys.executable,'-c',code],**kwargs);children.append(child)
   wait=child.wait
   child.wait=lambda timeout=None:wait(timeout=.25 if timeout is not None else None)
   return child
  with patch.object(sevenzip,'listing',return_value=rows),patch.object(sevenzip.subprocess,'Popen',side_effect=hanging_decoder):
   with self.assertRaisesRegex(ValueError,'Finishing 7z extraction took too long'):
    sevenzip.read('example.7z',None,lambda:False)
  self.assertIsNotNone(children[0].poll())
