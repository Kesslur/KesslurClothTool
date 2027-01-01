import pathlib,tempfile,unittest
from unittest.mock import patch
import desktop_host

class DesktopRuntimeTests(unittest.TestCase):
 def test_launch_uses_installed_runtime_without_fixed_folder(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);exe=root/'tools/desktop/bin/KesslurClothTool.Desktop.exe';exe.parent.mkdir(parents=True);exe.write_bytes(b'host')
   with patch.dict(desktop_host.os.environ,{'WEBVIEW2_BROWSER_EXECUTABLE_FOLDER':'old-fixed-runtime'}),patch.object(desktop_host.subprocess,'call',return_value=0) as call:
    desktop_host.run(root,'http://127.0.0.1:1234/',root/'workspace')
   command=call.call_args.args[0];self.assertEqual(len(command),4);self.assertEqual(command[1],'http://127.0.0.1:1234/');self.assertNotIn('WEBVIEW2_BROWSER_EXECUTABLE_FOLDER',call.call_args.kwargs['env']);self.assertFalse((root/'WebView2').exists())
 def test_failed_host_has_prerequisite_guidance(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);exe=root/'tools/desktop/bin/KesslurClothTool.Desktop.exe';exe.parent.mkdir(parents=True);exe.write_bytes(b'host')
   with patch.object(desktop_host.subprocess,'call',return_value=1),self.assertRaisesRegex(RuntimeError,'Evergreen Runtime'):
    desktop_host.run(root,'http://127.0.0.1:1234/',root/'workspace')
