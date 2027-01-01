import pathlib,tempfile,unittest,xml.etree.ElementTree as E,json
from unittest.mock import patch
import pack_processing as p,pack_builder,pack_tools
class ProcessingTests(unittest.TestCase):
 def test_registration_repairs_preserve_indices(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=pathlib.Path(tmp);source=root/'pack';decoded=root/'metadata';source.mkdir();decoded.mkdir();(source/'stream').mkdir();full='mp_m_freemode_01_unit';shop=E.Element('ShopPedApparel')
   for key,value in [('pedName','mp_m_freemode_01'),('dlcName','unit'),('fullDlcName',full),('eCharacter','SCR_CHAR_MULTIPLAYER'),('creatureMetaData','absent')]:E.SubElement(shop,key).text=value
   E.ElementTree(shop).write(source/'unit.meta');(source/'stream'/(full+'^jbib_000_u.ydd')).write_bytes(b'model');(source/'stream'/(full+'^jbib_diff_000_a_uni.ytd')).write_bytes(b'texture');tree=E.ElementTree(pack_builder.metadata('unit',[{'component':11,'drawable':0,'textures':2}]));tree.write(decoded/(full+'.ymt.xml'))
   before=p.registration_audit(source,decoded);self.assertEqual(before['issueCounts'],{'texture-registration-mismatch':1,'missing-creature-reference':1})
   shop.find('creatureMetaData').text=None;E.ElementTree(shop).write(source/'unit.meta');data=tree.getroot().find('aComponentData3/Item/aDrawblData3/Item/aTexData');data.remove(list(data)[-1]);tree.write(decoded/(full+'.ymt.xml'));after=p.registration_audit(source,decoded);self.assertEqual(after['issues'],[]);self.assertEqual(after['registeredScopes'],1)
 def test_large_pack_analysis_classifies_assets_once(self):
  assets=[{'id':str(i),'name':'mp_m_freemode_01_other^jbib_diff_'+str(i).zfill(3)+'_a_uni.ytd','size':1}for i in range(2000)];source={'id':'model','name':'mp_m_freemode_01_unit^jbib_000_u.ydd','size':1};texture={'id':'texture','name':'mp_m_freemode_01_unit^jbib_diff_000_a_uni.ytd','size':1};assets.extend([source,texture]);project={'name':'unit','assets':assets,'items':[{'id':'item','name':'Top','nativeSource':'model','sourceName':source['name']}]}
  with patch.object(pack_tools,'classify',wraps=pack_tools.classify)as classify:report=pack_tools.analyse(project,lambda a:b'');self.assertLessEqual(classify.call_count,len(assets)+1)
  self.assertEqual(report['errors'],[]);self.assertEqual(report['warnings'],[])
if __name__=='__main__':unittest.main()
