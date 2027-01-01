import json,os,pathlib,tempfile,time,unittest
from unittest.mock import patch
import reliability

class ReliabilityTests(unittest.TestCase):
 def test_only_old_rebuildable_files_are_cleaned(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);now=time.time();old=now-16*86400
   preserved=['assets','projects','recovery','history','defaults']
   cached=['native-cache','cloth-cache','stock-preview-packets','native-tools','preview-packets','expression-cache']
   for directory in preserved+cached:
    file=root/directory/'keep.bin';file.parent.mkdir();file.write_bytes(b'original source');os.utime(file,(old,old))
   recent=root/'native-cache/recent.bin';recent.write_bytes(b'ready preview')
   with patch('reliability.workspace_active',return_value=False):result=reliability.cleanup_cache(root,now)
   self.assertEqual(result['removed'],len(cached));self.assertTrue(recent.exists())
   for directory in preserved:self.assertEqual((root/directory/'keep.bin').read_bytes(),b'original source')
 def test_active_workspace_never_cleaned(self):
  with tempfile.TemporaryDirectory() as tmp,patch('reliability.workspace_active',return_value=True):self.assertEqual(reliability.cleanup_cache(tmp)['removed'],0)
 def test_hot_packet_keeps_its_older_companion_images(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);group=root/'native-cache/model';group.mkdir(parents=True);image=group/'image.png';image.write_bytes(b'needed by packet');old=time.time()-30*86400;os.utime(image,(old,old));(group/'packet.bin').write_bytes(b'hot packet')
   self.assertEqual(reliability.cleanup_cache(root)['removed'],0);self.assertTrue(image.exists())
 def test_texture_dictionaries_are_evicted_individually(self):
  with tempfile.TemporaryDirectory()as tmp,patch('reliability.workspace_active',return_value=False):
   root=pathlib.Path(tmp);now=time.time();old=now-16*86400
   shared=root/'native-cache'/'decoded-textures-v1'
   for name in ('cold','hot'):
    folder=shared/name;folder.mkdir(parents=True)
    for filename in ('texture.ytd.xml','image.dds'):
     path=folder/filename;path.write_bytes(b'decoded texture')
     if name=='cold' or filename=='image.dds':os.utime(path,(old,old))
   self.assertEqual(reliability.cleanup_cache(root,now)['removed'],2)
   self.assertEqual(list((shared/'cold').iterdir()),[])
   self.assertEqual(len(list((shared/'hot').iterdir())),2)
 def test_recent_model_does_not_keep_an_entire_decoder_cache(self):
  with tempfile.TemporaryDirectory() as tmp,patch('reliability.workspace_active',return_value=False):
   root=pathlib.Path(tmp);now=time.time();old=now-16*86400
   for bucket in ('native-cache/decoded-models-v1','native-cache/direct-model-v1','preview-images-v1'):
    directory=root/bucket
    cold=directory/'00'/'old.bin';cold.parent.mkdir(parents=True);cold.write_bytes(b'old');os.utime(cold,(old,old))
    hot=directory/('00' if bucket.startswith('preview') else '01')/'new.bin';hot.parent.mkdir(parents=True,exist_ok=True);hot.write_bytes(b'new')
   self.assertEqual(reliability.cleanup_cache(root,now)['removed'],3)
   self.assertEqual(len(list(root.rglob('new.bin'))),3)
 def test_cache_cannot_follow_link_into_assets(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);source=root/'assets';source.mkdir();(source/'original.bin').write_bytes(b'keep')
   try:(root/'native-cache').symlink_to(source,target_is_directory=True)
   except OSError:self.skipTest('Creating a symlink requires privileges on this machine')
   self.assertEqual(list(reliability.cache_files(root)),[])
 def test_confirmed_decisions_and_settings_are_validated(self):
  with tempfile.TemporaryDirectory() as tmp:
   result=reliability.decision(tmp,{'id':'a'*64,'gender':'both','component':'p_head'});self.assertEqual(result['a'*64]['gender'],'both')
   for body in [{'id':'../assets','gender':'male'},{'id':'a'*64,'gender':'unknown'}]:
    with self.assertRaises(ValueError):reliability.decision(tmp,body)
   with self.assertRaises(ValueError):reliability.update_settings(tmp,{'cacheLimitMB':0})
   (pathlib.Path(tmp)/'efficiency-settings.json').write_text('[]');self.assertEqual(reliability.settings(tmp)['cacheLimitMB'],2048)
 def test_health_explains_missing_game_and_disk_space(self):
  with tempfile.TemporaryDirectory() as tmp,patch('native_assets.find_game_installation',return_value=None),patch('reliability.shutil.disk_usage',return_value=type('Disk',(),{'free':1024})()):
   result=reliability.health(tmp);self.assertEqual({w['code']for w in result['warnings']},{'game','space'})
 def test_recovery_rejects_traversal(self):
  for identity in ['../assets','bad/id','',123]:
   with self.assertRaises((TypeError,ValueError)):reliability.recovery('.',identity)
