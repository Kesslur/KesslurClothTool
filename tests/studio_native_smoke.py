"""Native surface/rig/prop/edition operations against real local game inputs."""
import pathlib,sys,tempfile,json,copy,xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets as n,tool_pipeline,stock_assets,pack_builder

def run():
 with tempfile.TemporaryDirectory()as temp:
  server.DATA=pathlib.Path(temp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
  records=[]
  for file in sorted((n.DEFAULTS/'male').glob('jbib*')):
   if file.suffix not in ('.ydd','.ytd'):continue
   if file.suffix=='.ytd'and'_a_'not in file.name:continue
   a=server.store_asset_file(file.name,file);a['resourceName']='test';records.append(a)
  source=next(a for a in records if a['name'].endswith('.ydd'));item={'id':'native-test','name':'Top','slot':'tops','component':'jbib','gender':'male','model':source['id'],'nativeSource':source['id'],'sourceName':source['name'],'sourceResource':'test','colour':'#ffffff','fit':{'position':[0,0,0],'rotation':[0,0,0],'scale':[1,1,1]}}
  project={'format':'clothroom/1','id':'studio-test','name':'Studio test','gender':'male','assets':records,'items':[item]}
  def operation(action,**options):
   result=tool_pipeline.run(project,project['items'][0],{'action':action,**options},server.DATA,server.asset_path,server.store_asset,server.store_asset_file,server.bake_native_item)
   if 'item'in result:project['items'][0]=result['item'];project['assets']+=result['assets']
   return result
  info=operation('inspect-materials');assert len(info['materials'])>=1 and info['embedded'];material=info['materials'][0];parameter=next(p for p in material['parameters']if p['name']=='bumpiness');parameter['values']['x']=.65;operation('materials',materials=info['materials']);updated=operation('inspect-materials');assert abs(next(p for p in updated['materials'][0]['parameters']if p['name']=='bumpiness')['values']['x']-.65)<.001
  texture=updated['embedded'][0];operation('embedded-rename',drawable=texture['drawable'],index=texture['index'],name='test_renamed_normal');assert any(t['name']=='test_renamed_normal'for t in operation('inspect-materials')['embedded']);operation('generate-maps',channel='normal');assert any(t['name'].startswith('cr_normal')for t in operation('inspect-materials')['embedded']);print('PASS real material parameters, embedded rename and generated normal maps',flush=True)
  operation('clean-model');operation('auto-rig');operation('fit-body',amount=.1);print('PASS native repair, full skin transfer and surface fit compile/reload',flush=True)
  folder=server.DATA/'edition';folder.mkdir()
  for a in records:
   source=folder/a['name'];source.write_bytes(server.asset_bytes(a));n.bridge('convert-enhanced',source,folder/'enhanced');enhanced=folder/'enhanced'/a['name'];assert int.from_bytes(enhanced.read_bytes()[4:8],'little')==(159 if source.suffix=='.ydd'else 5);n.bridge('decode',enhanced,folder/'decoded');n.bridge('convert-legacy',enhanced,folder/'legacy');n.bridge('decode',folder/'legacy'/a['name'],folder/'decoded-legacy')
  print('PASS Legacy → Enhanced → Legacy YDD/YTD native roundtrips',flush=True)
  entry=next(e for e in stock_assets.catalog()['models']if e['gender']=='male'and e['component']=='p_head'and e['baseGame']);prop=stock_assets.extract(entry['id'],server.store_asset_file);project['assets']+=prop['assets'];a=prop['model'];project['items']=[{'id':'hat','name':'Test hat','gender':'male','component':'p_head','slot':'accessories','nativeSource':a['id'],'model':a['id'],'sourceName':a['name'],'sourceResource':a['resourceName'],'forceNew':True,'metadata':{'price':25,'audio':'none'}}];files,_=pack_builder.build_collections(project,project['items'],server.asset_path,server.bake_native_item,server.DATA/'prop-pack');ymt=next(name for name in files if name.endswith('.ymt'));target=folder/'prop.ymt';target.write_bytes(files[ymt]);n.bridge('decode',target,folder);root=ET.parse(folder/'prop.ymt.xml').getroot();assert root.find('propInfo/numAvailProps').get('value')=='1';assert root.find('propInfo/aPropMetaData/Item/anchorId').get('value')=='0';assert any('_p_'in name and name.endswith('.ydd')for name in files);print('PASS new prop collection registration, anchor and shop metadata',flush=True)

if __name__=='__main__':run()

