"""Resumable, non-destructive preparation of an existing FiveM clothing resource."""
from pathlib import Path
from collections import defaultdict,Counter
import argparse,json,re,xml.etree.ElementTree as ET
COMPONENTS='head berd hair uppr lowr hand feet teef accs task decl jbib'.split()
PROPS={0:'p_head',1:'p_eyes',2:'p_ears',6:'p_lwrist',7:'p_rwrist'}
def registration_audit(source,decoded):
 source=Path(source);decoded=Path(decoded);models=defaultdict(list);textures=defaultdict(list);issues=[];collections=[];claimed=set()
 for file in source.rglob('*'):
  if not file.is_file()or file.suffix.lower()not in('.ydd','.ytd'):continue
  m=re.match(r'(.+)\^(p_head|p_eyes|p_ears|p_lwrist|p_rwrist|[a-z]+)_(diff_)?(\d+)(?:_([a-z]))?',file.name,re.I)
  if not m:issues.append({'code':'unrecognized-name','file':file.name});continue
  key=(m[1].casefold(),m[2].casefold(),int(m[4]));(textures if file.suffix.lower()=='.ytd'else models)[key].append({'name':file.name,'letter':m[5]})
 for shop in sorted(source.glob('*.meta')):
  node=ET.parse(shop).getroot()
  if node.tag!='ShopPedApparel':continue
  ped=node.findtext('pedName');dlc=node.findtext('dlcName');full=node.findtext('fullDlcName');xml=decoded/(full+'.ymt.xml')
  if not xml.is_file():issues.append({'code':'missing-collection','meta':shop.name,'expected':full+'.ymt'});continue
  root=ET.parse(xml).getroot();body=full.casefold();props=(ped+'_p_'+dlc).casefold();avail=list(map(int,root.findtext('availComp').split()));component_nodes=root.findall('aComponentData3/Item');registered=[]
  for ci,component in enumerate(COMPONENTS):
   at=avail[ci]
   if at==255:continue
   for di,draw in enumerate(component_nodes[at].findall('aDrawblData3/Item')):registered.append((body,component,di,len(draw.findall('aTexData/Item'))))
  for entry in root.findall('propInfo/aPropMetaData/Item'):
   anchor=int(entry.find('anchorId').get('value'),0);drawable=int(entry.find('propId').get('value'),0);registered.append((props,PROPS.get(anchor,'unknown'),drawable,len(entry.findall('texData/Item'))))
  for space,component,drawable,count in registered:
   key=(space,component,drawable);claimed.add(key)
   if key not in models:issues.append({'code':'registered-model-missing','collection':dlc,'component':component,'drawable':drawable})
   records=textures[key];letters={ord(t['letter'])-97 for t in records if t['letter']};expected=set(range(count))
   if letters!=expected:issues.append({'code':'texture-registration-mismatch','collection':dlc,'component':component,'drawable':drawable,'registered':count,'letters':sorted(letters),'files':len(records)})
  creature=node.findtext('creatureMetaData')
  if creature and not(decoded/(creature+'.ymt.xml')).is_file():issues.append({'code':'missing-creature-reference','meta':shop.name,'reference':creature})
  expected_gender='SCR_CHAR_MULTIPLAYER_F'if ped.startswith('mp_f_')else'SCR_CHAR_MULTIPLAYER'
  if node.findtext('eCharacter')!=expected_gender:issues.append({'code':'character-enum','meta':shop.name,'expected':expected_gender,'actual':node.findtext('eCharacter')})
  collections.append({'collection':dlc,'registeredDrawables':len(registered),'registeredTextures':sum(v[3]for v in registered)})
 for key,records in models.items():
  if key not in claimed:issues.append({'code':'unregistered-model','files':[v['name']for v in records]})
 return {'collections':collections,'issues':issues,'issueCounts':dict(Counter(i['code']for i in issues)),'registeredScopes':len(claimed),'sourceScopes':len(models),'alternateModelScopes':[records for records in models.values()if len(records)>1]}
def stage_resource(source,workspace,destination,audit,patches,report_folder):
 import hashlib,os,shutil,tempfile,time
 import server,pack_tools
 source=Path(source).resolve();workspace=Path(workspace).resolve();destination=Path(destination).resolve();audit=Path(audit);patches=Path(patches);report_folder=Path(report_folder);project_root=Path(__file__).resolve().parent
 for target in (workspace,destination):
  if not target.is_relative_to(project_root)or target==project_root or target.is_relative_to(source):raise ValueError('Output must stay in a separate project subdirectory')
 summary=json.loads((audit/'summary.json').read_text())
 if summary['errors']or summary['done']!=summary['total']:raise ValueError('Native audit must finish without errors')
 rows={}
 for line in (audit/'audit.jsonl').read_text().splitlines():
  row=json.loads(line);rows[row['relative']]=row
 if len(rows)!=summary['total']or not all(row['ok']for row in rows.values()):raise ValueError('Native audit has unresolved files')
 for target in (workspace,destination):
  target.mkdir(parents=True,exist_ok=True);owner=target/'.77eup-processing.json'
  if owner.is_file()and json.loads(owner.read_text())['source']!=str(source):raise ValueError('Output belongs to another source')
  if not owner.is_file()and any(target.iterdir()):raise ValueError('Refusing to reuse an unrelated nonempty output')
  owner.write_text(json.dumps({'source':str(source),'tool':'KesslurClothTool','purpose':'isolated pack processing'}),encoding='utf-8')
 assets_path=workspace/'assets';projects=workspace/'projects';assets_path.mkdir(exist_ok=True);projects.mkdir(exist_ok=True);resource=destination/'resources'/source.name;resource.mkdir(parents=True,exist_ok=True);report_folder.mkdir(parents=True,exist_ok=True)
 server.DATA=workspace;server.ASSETS=assets_path;server.PROJECTS=projects
 patched={file.name:file for file in patches.glob('*.meta')};patched.update({'stream/'+file.name:file for file in (patches/'compiled').glob('*.ymt')})
 def sha(file):
  digest=hashlib.sha256()
  with file.open('rb')as stream:
   for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
  return digest.hexdigest()
 verified=set();assets=[];manifest=[];excluded=[];began=time.monotonic();total=len(rows);progress=report_folder/'stage-progress.json'
 def checked_copy(input,output,expected):
  output.parent.mkdir(parents=True,exist_ok=True)
  if output.is_file()and sha(output)==expected:return
  temporary=output.with_name(output.name+'.part');shutil.copyfile(input,temporary)
  if sha(temporary)!=expected:raise ValueError('Copied asset hash mismatch: '+str(output))
  os.replace(temporary,output)
 for index,(relative,row)in enumerate(sorted(rows.items()),1):
  original=source/relative
  if not original.resolve().is_relative_to(source):raise ValueError('Source path escapes resource')
  stat=original.stat()
  if stat.st_size!=row['size']or 621355968000000000+stat.st_mtime_ns//100!=row['mtime']:raise ValueError('Source changed during processing: '+relative)
  if relative.casefold()=='resource.rpf':excluded.append({'file':relative,'reason':'Generated resource cache; server rebuilds it'});continue
  input=patched.get(relative,original);identity=sha(input)if relative in patched else row['sha256'];target=assets_path/identity
  if identity not in verified:checked_copy(input,target,identity);verified.add(identity)
  checked_copy(target,resource/relative,identity)
  asset={'id':identity,'name':input.name,'size':input.stat().st_size,'resourceName':source.name,'resourcePath':relative,'sourcePath':relative};assets.append(asset);manifest.append({'file':relative,'sha256':identity,'bytes':asset['size'],'sourceSha256':row['sha256'],'repaired':relative in patched})
  if index%100==0 or index==total:
   state={'done':index,'total':total,'bytes':sum(a['size']for a in assets),'elapsedSeconds':round(time.monotonic()-began,2),'current':relative};progress.write_text(json.dumps(state),encoding='utf-8');print(index,'/',total,'files staged',flush=True)
 texture_index=defaultdict(list)
 for asset in assets:
  if asset['name'].lower().endswith('.ytd'):
   info=pack_tools.classify(asset);texture_index[(info['collection'],info['component'],info['drawable'])].append(asset)
 items=[]
 for asset in assets:
  if not asset['name'].lower().endswith('.ydd'):continue
  info=pack_tools.classify(asset);textures=sorted(texture_index[(info['collection'],info['component'],info['drawable'])],key=lambda a:a['name'].casefold());item_id=__import__('hashlib').sha256(asset['resourcePath'].encode()).hexdigest()[:24]
  items.append({'id':item_id,'name':info['category']+' '+str(info['drawable']).zfill(3)+' · '+info['collection'],'slot':{'jbib':'tops','uppr':'tops','lowr':'legs','feet':'feet'}.get(info['component'],'accessories'),'model':asset['id'],'nativeSource':asset['id'],'sourceName':asset['name'],'sourceResource':source.name,'component':info['component'],'gender':info['gender'],'nativeTextureSource':textures[0]['id']if textures else None,'visible':False,'colour':'#ffffff','roughness':.8,'bound':True,'isResourceItem':True,'fit':{'position':[0,0,0],'rotation':[0,0,0],'scale':[1,1,1]}})
 project={'format':'clothroom/1','id':'77eup-processed','name':'77eup · processed server pack','gender':'male','ped':None,'assets':assets,'items':items,'buildSettings':{'edition':'legacy','mode':'addon'},'processing':{'source':str(source),'nativeFilesValidated':len(rows),'resourceName':source.name}}
 server.validate_project(project);server.atomic_json(projects/(project['id']+'.json'),project,compact=True)
 analysis=pack_tools.analyse(project,lambda record:(assets_path/record['id']).read_bytes());(report_folder/'pack-analysis.json').write_text(json.dumps(analysis,indent=2),encoding='utf-8')
 if analysis['errors']:raise ValueError('Pack analysis errors: '+str(analysis['errors']))
 metadata=report_folder/'metadata';shutil.copytree(audit/'metadata',metadata,dirs_exist_ok=True)
 for xml in (patches/'validated').glob('*.xml'):shutil.copyfile(xml,metadata/xml.name)
 registration=registration_audit(resource,metadata);(report_folder/'registration-final.json').write_text(json.dumps(registration,indent=2),encoding='utf-8')
 if registration['issues']:raise ValueError('Registration errors remain: '+str(registration['issueCounts']))
 with (report_folder/'checksums.jsonl').open('w',encoding='utf-8')as out:
  for row in manifest:out.write(json.dumps(row)+'\n')
 shutil.copyfile(patches.parent/'repairs.json',report_folder/'repairs.json');shutil.copyfile(audit/'summary.json',report_folder/'native-summary.json')
 state={'status':'staged-and-validated','resource':source.name,'files':len(assets),'models':len(items),'textures':sum(a['name'].lower().endswith('.ytd')for a in assets),'bytes':sum(a['size']for a in assets),'uniqueAssetBytes':sum((assets_path/i).stat().st_size for i in verified),'repairs':len(patched),'excluded':excluded,'nativeAuditErrors':0,'registrationErrors':0,'workspace':str(workspace),'project':project['id'],'serverResource':str(resource),'elapsedSeconds':round(time.monotonic()-began,2)}
 (report_folder/'build-summary.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
 (destination/'server.cfg.snippet').write_text('ensure '+source.name+'\n',encoding='utf-8')
 (destination/'INSTALL.txt').write_text('77eup - validated FiveM Legacy clothing resource\n\n1. Copy resources/77eup into your server resources folder.\n2. Add ensure 77eup to server.cfg and restart the server.\n3. Use your freemode clothing/appearance menu to select the mp_m_77eup_* and mp_f_77eup_* collections.\n\nDo not run another copy of this pack or another resource streaming the same filenames.\nThis export preserves the original collection names and drawable indices.\nAll native assets and registrations were checked locally. A live FiveM server/client test was not available; verify appearance and movement on your server.\nValidation reports and checksums are in reports/.\n\nManifest reference: https://docs.fivem.net/docs/scripting-reference/resource-manifest/\n',encoding='utf-8')
 print(json.dumps(state),flush=True);return state

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('--metadata',type=Path);parser.add_argument('--report',type=Path,required=True);parser.add_argument('--stage',action='store_true');parser.add_argument('--workspace',type=Path);parser.add_argument('--destination',type=Path);parser.add_argument('--audit',type=Path);parser.add_argument('--patches',type=Path);args=parser.parse_args()
 if args.stage:stage_resource(args.source,args.workspace,args.destination,args.audit,args.patches,args.report)
 else:
  report=registration_audit(args.source,args.metadata);args.report.parent.mkdir(parents=True,exist_ok=True);args.report.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in report.items()if k not in('issues','alternateModelScopes')},indent=2));print('First issues',json.dumps(report['issues'][:12]))
