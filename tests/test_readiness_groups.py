import pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import pack_review
class ReadinessGroupsTests(unittest.TestCase):
 def test_resource_indices_grouped_and_new_collections_not_conflicting(self):
  with tempfile.TemporaryDirectory()as d:
   root=pathlib.Path(d);assets=[];items=[]
   for index in [1,2]:
    identity=str(index)*64;(root/identity).write_bytes(b'fixture');name='mp_m_freemode_01^jbib_002_u.ydd';assets.append({'id':identity,'name':name,'resourceName':'demo','resourcePath':'stream/'+str(index)+'/'+name,'size':7});items.append({'id':str(index),'name':'Top '+str(index),'nativeSource':identity,'model':identity,'sourceName':name,'sourceResource':'demo','sourceDrawable':2,'gender':'male','component':'jbib','slot':'tops','isResourceItem':True})
   project={'assets':assets,'items':items};report=pack_review.review(project,lambda i:root/i,root/'workspace')
   self.assertTrue(any(i['code']=='duplicate-index'and i['group']=='conflicts'for i in report['issues']));self.assertEqual(report['uninspectedModels'],2)
   items[1]['forceNew']=True;report=pack_review.review(project,lambda i:root/i,root/'workspace');self.assertFalse(any(i['code']=='duplicate-index'for i in report['issues']))
