"""Load representative real pack assets through the app; originals are read only."""
import argparse,json,os,pathlib,sys,tempfile,threading,time,collections
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,native_assets as n
from native_smoke import wait,ART
from playwright.sync_api import sync_playwright
parser=argparse.ArgumentParser();parser.add_argument('folder',type=pathlib.Path);parser.add_argument('--samples',type=int,default=12);parser.add_argument('--label',default='0124');args=parser.parse_args();root=args.folder.resolve();assert root.is_dir()
started=time.perf_counter();files=[p for p in root.rglob('*')if p.is_file()];types=collections.Counter(p.suffix.lower()for p in files);models=[p for p in files if p.suffix.lower()=='.ydd'];textures={};groups={}
for path in files:
 if path.suffix.lower()=='.ytd':
  info=n.clothing_info(path.name);textures.setdefault((info['prefix'].casefold(),info['component'],info['number']),[]).append(path)
for path in models:
 info=n.clothing_info(path.name);gender='female'if path.name.lower().startswith('mp_f_')else'male';key=(gender,info['component']);previous=groups.get(key)
 if previous is None or path.stat().st_size>previous.stat().st_size:groups[key]=path
selected=[]
for component in ['jbib','lowr','hair','task','berd','p_head','p_eyes','feet','uppr','hand','teef','accs']:
 for gender in ['male','female']:
  if (gender,component)in groups:selected.append((gender,component,groups[gender,component]))
selected=selected[:args.samples];assert selected
report={'pack':root.name,'files':len(files),'models':len(models),'textureDictionaries':types['.ytd'],'scanSeconds':round(time.perf_counter()-started,3),'sampledModels':len(selected),'note':'Representative asset copies and disposable project; this is not a full-pack import timing.'};sources={}
with tempfile.TemporaryDirectory()as tmp:
 server.DATA=pathlib.Path(tmp);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir();fixtures=[]
 def store(path):
  sources[path]=(path.stat().st_size,path.stat().st_mtime_ns);record=server.store_asset_file(path.name,path);record['resourceName']=root.name;return record
 for gender,component,model in selected:
  info=n.clothing_info(model.name);companions=sorted(textures.get((info['prefix'].casefold(),component,info['number']),[]),key=lambda p:p.name)[:4];m=store(model);t=[store(p)for p in companions];fixtures.append({'model':m,'textures':t,'assets':[m,*t],'entry':{'id':m['id'],'gender':gender,'component':component}})
 report['copiedSourceBytes']=sum(size for size,mtime in sources.values());http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  with sync_playwright()as p:
   options={'headless':True,'args':['--enable-unsafe-swiftshader','--use-angle=swiftshader']}
   if os.environ.get('KCT_TEST_BROWSER'):options['executable_path']=os.environ['KCT_TEST_BROWSER']
   browser=p.chromium.launch(**options);page=browser.new_page(viewport={'width':1600,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://127.0.0.1:'+str(http.server_port));wait(page,'window.clothroom',180);packets=[]
   def packet(response):
    if response.url.endswith('/api/native-preview')and response.ok:packets.append({'materialsOnly':bool(response.request.post_data_json.get('materialsOnly')),'bytes':int(response.headers.get('content-length',0))})
   page.on('response',packet)
   results=[]
   for f in fixtures:
    result=page.evaluate("""async f=>{const r=clothroom.room,item={id:'real-pack-'+f.model.id,name:f.model.name,model:f.model.id,nativeSource:f.model.id,sourceName:f.model.name,sourceResource:f.model.resourceName,gender:f.entry.gender,component:f.entry.component,nativeTextureSource:f.textures[0]?.id,colour:'#ffffff',visible:true,fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]}};try{let t=performance.now();await r.thumbnail(item,f.assets);const cold=performance.now()-t;t=performance.now();await r.thumbnail(item,f.assets);const warm=performance.now()-t;return {name:f.model.name,bytes:f.model.size,gender:item.gender,component:item.component,coldThumbnailMs:Math.round(cold),warmThumbnailMs:Math.round(warm)};}catch(error){return {name:f.model.name,error:error.message};}}""",f);results.append(result);print(json.dumps(result),flush=True)
   variation=next((f for f in fixtures if len(f['textures'])>=3 and f['entry']['component']=='jbib'),None)
   if variation:
    report['variation']=page.evaluate("""async f=>{const r=clothroom.room,item={id:'pack-variation',name:f.model.name,model:f.model.id,nativeSource:f.model.id,sourceName:f.model.name,sourceResource:f.model.resourceName,gender:f.entry.gender,component:f.entry.component,nativeTextureSource:f.textures[0].id,colour:'#ffffff',visible:true,fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]}};await r.addItem(item,f.assets);const model=r.items.get(item.id).children[0],times=[];for(const texture of f.textures.slice(1,4)){item.nativeTextureSource=texture.id;const t=performance.now();await r.updateTextureVariation(item,f.assets);times.push(Math.round(performance.now()-t));if(model!==r.items.get(item.id).children[0])throw Error('Real pack variation rebuilt geometry');}r.removeItem(item.id);return {name:f.model.name,timesMs:times,retainedModel:true};}""",variation)
   report.update(results=results,previewPackets=packets,jsErrors=errors,timings=page.evaluate('clothroomPerformance.snapshot()'));browser.close();assert not errors,errors
 finally:http.shutdown();http.server_close()
for path,before in sources.items():assert before==(path.stat().st_size,path.stat().st_mtime_ns),'Original changed: '+str(path)
report['sourceFilesUnchanged']=True;(ART/('real-pack-'+root.name+'-'+args.label+'.json')).write_text(json.dumps(report,indent=2));print('REPORT',json.dumps({k:v for k,v in report.items()if k not in ('results','timings','previewPackets')}),flush=True)
assert not any('error'in r for r in report['results']),report['results']
