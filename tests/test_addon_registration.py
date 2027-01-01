import unittest
import pack_builder

class AddonRegistrationTests(unittest.TestCase):
 def test_drawable_type_matches_the_actual_model_suffix(self):
  entries=[{'component':6,'drawable':i,'textures':1,'suffix':suffix}for i,suffix in enumerate(['u','r','m'])]
  root=pack_builder.metadata('proof',entries)
  draws=root.findall('aComponentData3/Item/aDrawblData3/Item')
  self.assertEqual([int(d.find('propMask').get('value'))for d in draws],[1,17,33])
  self.assertEqual([int(d.find('aTexData/Item/texId').get('value'))for d in draws],[0,1,0])

 def test_race_ids_match_each_texture_and_other_mask_bits_survive(self):
  root=pack_builder.metadata('proof',[{'component':6,'drawable':0,'textures':5,'suffix':'r','propMask':19,'textureRaces':['whi','bla','kor','pak','uni']}])
  draw=root.find('aComponentData3/Item/aDrawblData3/Item')
  self.assertEqual(draw.find('propMask').get('value'),'19')
  self.assertEqual([int(t.find('texId').get('value'))for t in draw.findall('aTexData/Item')],[1,2,8,10,0])

if __name__=='__main__':unittest.main()
