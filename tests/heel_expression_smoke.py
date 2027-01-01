"""Exercise a real RBF shoe expression through import preview and addon export."""
from pathlib import Path
import json,os,sys,tempfile,threading,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
import server,native_assets as native,stock_assets,pack_builder
from native_smoke import wait
from playwright.sync_api import sync_playwright

with tempfile.TemporaryDirectory(prefix='heel-expression-',dir=ROOT/'build')as tmp:
 root=Path(tmp);server.DATA=root;server.ASSETS=root/'assets';server.PROJECTS=root/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
 stock=next(m for m in stock_assets.catalog()['models']if m['gender']=='female'and m['component']=='feet'and m['drawable']==0 and m['asset']['space']=='mp_f_freemode_01')
 extracted=stock_assets.extract(stock['id'],server.store_asset_file);records=extracted['assets'];prefix='mp_f_freemode_01_customheels^'
 for record in records:
  record['resourceName']='customheels';record['name']=prefix+record['name'].split('^')[-1].replace('_000','_004')
 model=records[0];original=server.asset_path(model['id']).read_bytes()
 shop=server.store_asset('heels.meta',b'<ShopPedApparel><pedName>mp_f_freemode_01</pedName><fullDlcName>customheels</fullDlcName><creatureMetaData>custom_creature</creatureMetaData></ShopPedApparel>');shop['resourceName']='customheels';records.append(shop)
 creature=ET.Element('CCreatureMetaData');comp=ET.SubElement(creature,'pedCompExpressions');ET.SubElement(creature,'pedPropExpressions');entry=ET.SubElement(comp,'Item')
 for key,value in [('pedCompID','0x6'),('pedCompVarIndex','0x4'),('pedCompExpressionIndex','0x4')]:ET.SubElement(entry,key,value=value)
 for key,kind,value in [('tracks','char_array','33'),('ids','short_array','28462'),('types','char_array','2'),('components','char_array','1')]:ET.SubElement(entry,key,content=kind).text=value
 xml=root/'custom_creature.ymt.xml';ET.ElementTree(creature).write(xml);native.bridge('encode-rbf',xml,root/'compiled');record=server.store_asset_file('custom_creature.ymt',root/'compiled/custom_creature.ymt');record['resourceName']='customheels';records.append(record)
 item={'id':'custom-heel','name':'Custom heels','component':'feet','slot':'feet','gender':'female','model':model['id'],'nativeSource':model['id'],'sourceName':model['name'],'sourceResource':'customheels','visible':True,'bound':True,'forceNew':True,'colour':'#ffffff','fit':{'position':[0,0,0],'rotation':[0,0,0],'scale':[1,1,1]}}
 defaults=native.appearance_defaults();project={'format':'clothroom/1','id':'custom-heels','name':'Heel Parity Fixed','gender':'female','items':[item],'assets':records,'bodyParts':defaults,'previewLighting':'daylight'};server.atomic_json(server.PROJECTS/'custom-heels.json',project)
 http=server.create_server(0);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   browser=p.chromium.launch(executable_path=os.environ['KCT_TEST_BROWSER'],headless=True,args=['--enable-gpu','--use-angle=d3d11','--disable-software-rasterizer']);page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://127.0.0.1:'+str(http.server_port)+'/?project=custom-heels')
   wait(page,"window.clothroom&&clothroom.room.items.has('custom-heel')&&!clothroom.room.loading",180)
   state=page.evaluate("""()=>{const r=clothroom.room,item=clothroom.project.items[0];const native=r.scene.userData.gtaHeelOffset;item.metadata={heelHeight:0};r.syncBaseOutfit(clothroom.project.items);const disabled=r.scene.userData.gtaHeelOffset;delete item.metadata;r.syncBaseOutfit(clothroom.project.items);return {native,disabled,restored:r.scene.userData.gtaHeelOffset,itemOffset:item.nativeHeelOffset,profile:r.items.get(item.id).userData.renderExpressions};}""")
   assert state['native']==state['restored']==state['itemOffset']==.1 and state['disabled']==0,state
   heights=page.evaluate("""()=>{const r=clothroom.room,item=clothroom.project.items[0];const values=[0,5,10,20,0].map(height=>{item.metadata={heelHeight:height};r.syncBaseOutfit(clothroom.project.items);return r.scene.userData.gtaHeelOffset;});delete item.metadata;r.syncBaseOutfit(clothroom.project.items);return values;}""")
   assert heights==[0,.05,.1,.2,0],heights
   page.wait_for_function("document.getElementById('lighting-help').textContent.startsWith('Fixed clear-noon')",timeout=30000)
   assert not errors,errors;browser.close();print('PASS actual imported RBF heel expression, explicit override, restore, startup lighting help:',state,flush=True)
  files,resources=pack_builder.build_collections(project,[item],server.asset_path,lambda i,p:(original,{}),root/'export')
  catalog=json.loads(files['clothing-catalog.json']);assert catalog[0]['metadata']['heelHeight']==10,catalog
  proof=ROOT/'build/heel-export-proof'
  for name,data in files.items():
   target=proof/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
  name=next(name for name in files if 'mp_creaturemetadata_'in name and name.endswith('.ymt'));export=root/'exported.ymt';export.write_bytes(files[name]);native.bridge('decode',export,root/'decoded');tree=ET.parse(root/'decoded/exported.ymt.xml')
  assert tree.getroot().find('pedCompExpressions/Item/pedCompVarIndex').get('value')in('0','0x0')
  variation=next(name for name in files if name.endswith('.ymt')and'mp_creaturemetadata_'not in name);target=root/'registration.ymt';target.write_bytes(files[variation]);native.bridge('decode',target,root/'registration');data=ET.parse(root/'registration/registration.ymt.xml').getroot().find('aComponentData3/Item/aDrawblData3/Item')
  assert int(data.find('propMask').get('value'),0)&0x30==0x10
  assert all(int(t.find('texId').get('value'),0)==1 for t in data.findall('aTexData/Item'))
  assert server.asset_path(model['id']).read_bytes()==original
  print('PASS addon export preserves source heel behavior and remaps its drawable selector without modifying source assets',flush=True)
 finally:http.shutdown();http.server_close()
