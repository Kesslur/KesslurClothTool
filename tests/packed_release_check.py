import pathlib,json,hashlib,zipfile,urllib.request,time,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import preview_packet as packet
ROOT=pathlib.Path.cwd();dist=ROOT/'dist/Clothroom-v0.7';ws=dist/'workspace';project=json.loads((ws/'projects/9f130761-306f-4180-b3e8-dd18cc345dbb.json').read_text(encoding='utf-8'));refs={'id':project['id'],'items':{i['id']:{k:i.get(k)for k in ['model','nativeSource','texture','nativeTextureSource']}for i in project['items']}};assert refs==json.loads((ROOT/'tests/artifacts/release-0120-project-before.json').read_text());assert len(project['items'])==469
with zipfile.ZipFile(ROOT/'dist/KesslurClothTool-Windows.zip')as archive:
 assert not any('/workspace/'in name for name in archive.namelist())
 for folder in ['app','tools/desktop/publish']:
  destination='app'if folder=='app'else'tools/desktop/bin'
  for source in (ROOT/folder).rglob('*'):
   if not source.is_file():continue
   relative=source.relative_to(ROOT/folder);packaged=dist/'_internal'/destination/relative;assert source.read_bytes()==packaged.read_bytes(),str(source)
   assert archive.read('KesslurClothTool/_internal/'+destination+'/'+relative.as_posix())==source.read_bytes(),str(source)
url=json.loads((ws/'runtime.json').read_text())['url'].split('/?')[0];session=json.load(urllib.request.urlopen(url+'/api/session'));assert session['version']=='0.12.0';assert json.load(urllib.request.urlopen(url+'/api/desktop-capabilities'))['available']
byid={a['id']:a for a in project['assets']};item=max((i for i in project['items']if i.get('component')=='task'and i.get('nativeSource')in byid),key=lambda i:byid[i['nativeSource']].get('size',0));body={'id':item['nativeSource'],'name':item['sourceName'],'gender':item.get('gender')or'male','assets':[a for a in project['assets']if a.get('resourceName')==item.get('sourceResource')],'variation':item.get('nativeTextureSource'),'resource':item.get('sourceResource'),'lod':'High'}
def fetch():
 request=urllib.request.Request(url+'/api/native-preview',data=json.dumps(body).encode(),headers={'X-Clothroom-Token':session['token'],'Content-Type':'application/json','Accept':packet.MIME});at=time.perf_counter()
 with urllib.request.urlopen(request,timeout=90)as response:assert packet.MIME in response.headers['Content-Type'];blob=response.read()
 return blob,time.perf_counter()-at
blob,cold=fetch();warm_blob,warm=fetch();assert blob==warm_blob;data=packet.decode(blob);assert data['meshes']and all(not m.get('image','').startswith('data:')for m in data['meshes']);texture=next(m['image']for m in data['meshes']if m.get('image'));assert urllib.request.urlopen(url+texture).read(8)==b'\x89PNG\r\n\x1a\n'
report={'version':session['version'],'preserved_original_items':469,'binary_preview_bytes':len(blob),'first_request_seconds':round(cold,4),'cached_request_seconds':round(warm,4),'zip_has_no_workspace':True,'source_package_zip_match':True,'desktop_included':True};(ROOT/'tests/artifacts/packed-release-check.json').write_text(json.dumps(report,indent=2));print(report,flush=True)
