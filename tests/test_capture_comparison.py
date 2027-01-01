import importlib.util,tempfile,unittest
from pathlib import Path
from PIL import Image
spec=importlib.util.spec_from_file_location('compare',Path(__file__).resolve().parents[1]/'tools/compare_game_capture.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
class CaptureComparisonTests(unittest.TestCase):
 def test_exact_and_single_changed_pixel_in_clothing_region(self):
  with tempfile.TemporaryDirectory()as tmp:
   a=Path(tmp)/'a.png';b=Path(tmp)/'b.png';image=Image.new('RGB',(2,2),(0,0,0));image.save(a);image.putpixel((0,0),(30,0,0));image.save(b)
   result=module.compare(a,b);self.assertEqual(result['identicalPixelPercent'],75);self.assertEqual(result['meanAbsoluteChannelError'],2.5);self.assertEqual(result['maxChannelError'],30)
   self.assertEqual(module.compare(a,b,(1,0,2,2))['identicalPixelPercent'],100)
 def test_refuses_resize_and_invalid_region(self):
  with tempfile.TemporaryDirectory()as tmp:
   a=Path(tmp)/'a.png';b=Path(tmp)/'b.png';Image.new('RGB',(2,2)).save(a);Image.new('RGB',(3,3)).save(b)
   with self.assertRaises(ValueError):module.compare(a,b)
   with self.assertRaises(ValueError):module.compare(a,a,(-1,0,2,2))
