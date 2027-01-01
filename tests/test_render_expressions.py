import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import render_expressions as expressions

class RenderExpressionTests(unittest.TestCase):
 def test_authored_variation_amount_controls_lift(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);files={};records=[]
   def add(identity,name,data):
    path=root/identity;path.write_text(data);files[identity]=path;records.append({'id':identity,'name':name,'resourceName':'pack'})
   add('shop','shop.meta','<ShopPedApparel><pedName>mp_f_freemode_01</pedName><fullDlcName>demo</fullDlcName><creatureMetaData>creature</creatureMetaData></ShopPedApparel>')
   add('creature','creature.ymt','<CCreatureMetaData><pedCompExpressions><Item><pedCompID value="6"/><pedCompVarIndex value="4"/><pedCompExpressionIndex value="4"/><tracks>33</tracks><ids>28462</ids><types>2</types><components>1</components></Item></pedCompExpressions></CCreatureMetaData>')
   add('variation','mp_f_freemode_01_demo.ymt','<CPedVariationInfo><compInfos><Item><pedXml_compIdx value="6"/><pedXml_drawblIdx value="4"/><pedXml_expressionMods>0 0 0 0 0.5</pedXml_expressionMods></Item></compInfos></CPedVariationInfo>')
   def decode(command,source,target):(target/'metadata.ymt.xml').write_bytes(source.read_bytes())
   with patch.object(expressions.native,'bridge',side_effect=decode):
    item={'component':'feet','gender':'female','sourceName':'mp_f_freemode_01_demo^feet_004_r.ydd','sourceResource':'pack'}
    self.assertEqual(expressions.resolve(item['sourceName'],'female','pack',records,files.__getitem__,root/'cache'),{'heelOffset':.05,'heelExpression':4})
    self.assertEqual(expressions.metadata(item,records,files.__getitem__,root/'cache'),{'heelHeight':5})

 def test_explicit_collection_link_drawable_gender_scope_and_decode_cache(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);files={};records=[]
   def add(identity,name,data,resource='pack'):
    file=root/identity;file.write_bytes(data);files[identity]=file;records.append({'id':identity,'name':name,'resourceName':resource})
   shop=b'<ShopPedApparel><pedName>mp_f_freemode_01</pedName><fullDlcName>demo</fullDlcName><creatureMetaData>shoe_expression</creatureMetaData></ShopPedApparel>'
   creature='<CCreatureMetaData><pedCompExpressions><Item><pedCompID value="0x6"/><pedCompVarIndex value="0x4"/><pedCompExpressionIndex value="0x4"/><tracks>33</tracks><ids>28462</ids><types>2</types><components>1</components></Item></pedCompExpressions></CCreatureMetaData>'
   add('shop','arbitrary_shop.meta',shop);add('creature','shoe_expression.ymt',b'original binary')
   def decode(command,source,target):
    self.assertEqual(command,'decode');self.assertEqual(source.read_bytes(),b'original binary');(target/'metadata.ymt.xml').write_text(creature)
   source='mp_f_freemode_01_demo^feet_004_u.ydd'
   with patch.object(expressions.native,'bridge',side_effect=decode)as bridge:
    result=expressions.resolve(source,'female','pack',records,files.__getitem__,root/'cache');self.assertEqual(result,{'heelOffset':.1,'heelExpression':4})
    self.assertEqual(expressions.resolve(source,'female','pack',records,files.__getitem__,root/'cache'),result);self.assertEqual(bridge.call_count,1)
    for name,gender,resource in [(source.replace('004','005'),'female','pack'),(source.replace('_demo^','_other^'),'female','pack'),(source,'male','pack'),(source,'female','other')]:self.assertEqual(expressions.resolve(name,gender,resource,records,files.__getitem__,root/'cache'),{})
    item={'component':'feet','gender':'female','sourceName':source,'sourceResource':'pack'}
    self.assertEqual(expressions.metadata(item,records,files.__getitem__,root/'cache'),{'heelHeight':10})
    self.assertEqual(expressions.metadata(item|{'metadata':{'heelHeight':0,'label':'Flat override'}},records,files.__getitem__,root/'cache'),{'heelHeight':0,'label':'Flat override'})
    self.assertEqual(expressions.metadata({'component':'feet','stockEntry':'original-stock-shoe','nativeHeelOffset':.1},[],files.__getitem__,root/'cache'),{'heelHeight':10})
    self.assertEqual(files['creature'].read_bytes(),b'original binary')

 def test_unprefixed_multiple_collections_and_broken_metadata_do_not_guess(self):
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);records=[];files={}
   for number,collection in enumerate(['one','two']):
    identity=str(number);file=root/identity;file.write_text('<ShopPedApparel><pedName>mp_f_freemode_01</pedName><fullDlcName>'+collection+'</fullDlcName><creatureMetaData>same</creatureMetaData></ShopPedApparel>');files[identity]=file;records.append({'id':identity,'name':identity+'.meta'})
   with patch.object(expressions.native,'bridge')as bridge:
    self.assertEqual(expressions.resolve('feet_004_u.ydd','female',None,records,files.__getitem__,root/'cache'),{});bridge.assert_not_called()
    files['0'].write_text('<broken');self.assertEqual(expressions.resolve('mp_f_freemode_01_one^feet_004_u.ydd','female',None,records,files.__getitem__,root/'cache'),{})

if __name__=='__main__':unittest.main()
