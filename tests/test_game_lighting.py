import math,tempfile,unittest,xml.etree.ElementTree as ET
from pathlib import Path
import game_lighting
class GameLightingTests(unittest.TestCase):
 def test_authored_noon_sun_arc_points_above_and_behind_reference_ped(self):
  time=ET.fromstring('<time_data><suninfo sun_roll="122" sun_yaw="0"/></time_data>')
  direction=game_lighting.sun_direction(time,12)
  self.assertAlmostEqual(sum(v*v for v in direction),1)
  self.assertAlmostEqual(direction[0],.2225209339563145)
  self.assertLess(direction[1],0);self.assertGreater(direction[2],.8)
  self.assertIsNone(game_lighting.sun_direction(ET.Element('time_data'),12))
  with self.assertRaises(ValueError):game_lighting.sun_direction(ET.fromstring('<time_data><suninfo sun_roll="NaN"/></time_data>'))
 def fixture(self,folder):
  time=ET.Element('time_data')
  for label,hour in [('00:00','0'),('09:00','10'),('12:00','12')]:ET.SubElement(time,'sample',name=label,hour=hour,duration='0')
  ET.ElementTree(time).write(folder/'time.xml');root=ET.Element('timecycle_keyframe_data');region=ET.SubElement(ET.SubElement(root,'cycle'),'region',name='GLOBAL')
  for prefix in ['light_dir_col','light_directional_amb_col','light_natural_amb_up_col','light_natural_amb_down_col','light_artificial_ext_up_col','light_artificial_ext_down_col']:
   for suffix,value in [('r','1'),('g','.5'),('b','.25')]:ET.SubElement(region,prefix+'_'+suffix).text='0 0 '+value
  for name in ['light_dir_mult','light_directional_amb_intensity','light_natural_amb_up_intensity','light_natural_amb_down_intensity','light_artificial_ext_up_intensity','light_artificial_ext_down_intensity','postfx_exposure_min','postfx_exposure_max']:ET.SubElement(region,name).text='0 1 2'
  ET.ElementTree(root).write(folder/'w_clear.xml');return root,region
 def test_uses_hour_not_label_or_assumed_index_and_preserves_hdr_values(self):
  with tempfile.TemporaryDirectory()as tmp:
   folder=Path(tmp);self.fixture(folder);data=game_lighting.clear_noon(folder)
   self.assertEqual(data['sampleIndex'],2);self.assertEqual(data['sun']['linearRGB'],[2,1,.5]);self.assertFalse(data['verifiedInGame'])
 def test_rejects_truncated_or_nonfinite_samples(self):
  for text in ['1 2','1 2 NaN']:
   with self.subTest(text=text),tempfile.TemporaryDirectory()as tmp:
    folder=Path(tmp);root,region=self.fixture(folder);region.find('light_dir_mult').text=text;ET.ElementTree(root).write(folder/'w_clear.xml')
    with self.assertRaises(ValueError):game_lighting.clear_noon(folder)
 def test_rejects_missing_noon(self):
  with tempfile.TemporaryDirectory()as tmp:
   folder=Path(tmp);self.fixture(folder);time=ET.parse(folder/'time.xml');time.getroot().findall('sample')[-1].set('hour','13');time.write(folder/'time.xml')
   with self.assertRaises(ValueError):game_lighting.clear_noon(folder)

 def test_cache_is_reused_and_invalidated_when_game_archive_changes(self):
  from unittest.mock import patch
  import shutil,native_assets
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);game=root/'game';game.mkdir();(game/'common.rpf').write_bytes(b'a');fixture=root/'fixture';fixture.mkdir();self.fixture(fixture)
   def extract(command,source,target):
    self.assertEqual(command,'stock-weather');shutil.copy2(fixture/'w_clear.xml',target/'w_clear.xml');shutil.copy2(fixture/'time.xml',target/'time.xml')
   with patch.object(native_assets,'find_game_installation',return_value=game),patch.object(native_assets,'bridge',side_effect=extract)as bridge:
    first=game_lighting.reference(root/'cache');self.assertEqual(first,game_lighting.reference(root/'cache'));self.assertEqual(bridge.call_count,1)
    (game/'common.rpf').write_bytes(b'changed');game_lighting.reference(root/'cache');self.assertEqual(bridge.call_count,2)
