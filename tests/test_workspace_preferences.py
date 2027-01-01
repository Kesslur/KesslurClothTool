import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import workspace_preferences as prefs
class PreferencesTests(unittest.TestCase):
 def test_clamps_sizes_and_separates_fields(self):
  result=prefs.validate({'libraryWidth':9999,'inspectorWidth':1,'lighting':'neutral','autoFocus':False,'sections':{'settings-textures':True},'project':{'secret':'not preferences'}})
  self.assertEqual(result['libraryWidth'],900);self.assertEqual(result['inspectorWidth'],240);self.assertNotIn('project',result)
 def test_camera_and_invalid_settings(self):
  result=prefs.validate({'camera':{'position':[0,1,-2.6],'target':[0,.9,0],'yaw':3.14}});self.assertEqual(len(result['camera']['position']),3)
  for body in [{'camera':None},{'camera':{'position':[float('nan'),0,0],'target':[0,0,0]}},{'lighting':'orange'},{'autoFocus':'false'},{'sections':[]}]:
   with self.assertRaises(ValueError):prefs.validate(body)

 def test_all_available_lighting_modes_round_trip(self):
  for mode in ['warm','neutral','daylight']:
   with self.subTest(mode=mode):self.assertEqual(prefs.validate({'lighting':mode})['lighting'],mode)
