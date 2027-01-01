"""Local build planning, edition conversion, streaming splits and deployment audit."""
from pathlib import Path
from collections import Counter
import json,shutil,tempfile,zipfile
import native_assets as native
import work_progress

def plan(project):
 settings=project.get('buildSettings',{});__import__('export_profiles').validate(settings);groups=Counter((i.get('gender') or project.get('gender') or 'male',i.get('component') or 'unknown')for i in project.get('items',[])if i.get('nativeSource'))
 cap=int(settings.get('drawablesPerType',128))
 if not 1<=cap<=255:raise ValueError('Choose 1–255 drawables per category and collection')
 collections=[]
 slots=Counter()
 potential=Counter()
 footwear_genders=set()
 from pack_footwear import carrier_name, integrated_pants
 if settings.get('mode','addon')=='addon':
  from pack_builder import collection_slots
  items=[item for item in project.get('items',[]) if item.get('nativeSource') and not item.get('isPedBody')]
  planned=collection_slots(project,items) if items else ()
  for name,rows in planned:
   counts=Counter((gender,component) for gender,_,component,*_ in rows)
   footwear_genders.update(gender for gender,_,component,item,*_ in rows
                           if component=='lowr' and integrated_pants(item))
   genders={gender for gender,_ in counts}
   expression_genders={gender for gender,_,_,item,source,*_ in rows
                       if not item.get('reserveDrawable') and
                       ((item.get('metadata') or {}).get('heelHeight') or
                        (item.get('metadata') or {}).get('haircut') or source.get('resourcePath'))}
   slots.update(genders)
   potential.update(expression_genders)
   collections.append({'name':name,'items':len(rows),'reserved':sum(bool(row[3].get('reserveDrawable')) for row in rows),
                       'genders':sorted(genders),'extraExpressionYmtPossible':sorted(expression_genders),
                       'counts':[{'gender':gender,'component':component,'slots':count} for (gender,component),count in sorted(counts.items())]})
 else:
  footwear_genders.update(item.get('gender') or project.get('gender') or 'male' for item in project.get('items',[])
                          if item.get('component')=='lowr' and integrated_pants(item))
 footwear_genders=sorted(footwear_genders & {'male','female'})
 if footwear_genders:
  occupied=[row['name'] for row in collections]+[a['resourceName'] for a in project.get('assets',[]) if a.get('resourceName')]
  name=carrier_name(project,occupied)
  slots.update(footwear_genders)
  collections.append({'name':name,'items':len(footwear_genders),'reserved':0,'genders':footwear_genders,
                      'extraExpressionYmtPossible':[],'automaticFootwear':True,
                      'counts':[{'gender':gender,'component':'feet','slots':1} for gender in footwear_genders]})
 effective=cap if settings.get('liftedDrawableSync') and settings.get('edition','legacy')=='legacy' else min(cap,128)
 return {'mode':settings.get('mode','addon'),'gameBuild':settings.get('gameBuild'),'profile':settings.get('profile'),'edition':settings.get('edition','legacy'),'drawablesPerType':cap,'streamSizeMB':int(settings.get('streamSizeMB',512)),
  'groups':[{'gender':g,'component':c,'models':count,'collections':sum(any(row['gender']==g and row['component']==c for row in collection['counts']) for collection in collections)}for(g,c),count in sorted(groups.items())],
  'componentLimit':effective,'propLimitPerType':min(cap,128),'propLimitPerGender':255,
  'collections':collections,'collectionYmts':dict(slots),'possibleExtraExpressionYmts':dict(potential),
  'warnings':['Enhanced output is experimental; verify against your actual FiveM/client build.']if settings.get('edition')in ('enhanced','both')else[]}

NATIVE_STREAM_TYPES={'.ydd','.ytd','.yft','.ydr','.yld','.ymt','.ycd','.rpf'}
ALREADY_COMPRESSED={'.png','.jpg','.jpeg','.webp','.zip','.7z','.rar'}

def archive_compression(name,header):
 suffix=Path(name).suffix.lower()
 return zipfile.ZIP_STORED if suffix in ALREADY_COMPRESSED or (suffix in NATIVE_STREAM_TYPES and header[:4] in (b'RSC7',b'RSC8')) else zipfile.ZIP_DEFLATED

def stream_zip_entry(archive,name,stream,size,header=b''):
 entry=zipfile.ZipInfo(name)
 entry.file_size=size
 entry.compress_type=archive_compression(name,header)
 if hasattr(entry,'compress_level'):entry.compress_level=3
 else:entry._compresslevel=3
 with archive.open(entry,'w') as target:
  target.write(header)
  shutil.copyfileobj(stream,target,1024*1024)

def finalize(source,destination,project,data):
 settings=project.get('buildSettings',{});__import__('export_profiles').validate(settings);edition=settings.get('edition','legacy')
 if edition not in ('legacy','enhanced','both'):raise ValueError('Unknown GTA edition')
 limit=int(settings.get('streamSizeMB',512))*1024**2
 if not 4*1024**2<=limit<=10*1024**3:raise ValueError('Choose a stream resource size from 4 to 10,240 MB')
 from contextlib import ExitStack
 with zipfile.ZipFile(source)as input,zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED)as output:
  entries=input.infolist()
  occupied={entry.filename.split('/',1)[0].casefold() for entry in entries if '/' in entry.filename}
  editions=['legacy','enhanced']if edition=='both'else[edition];sizes={};parts={};extra=[];changes=[]
  for target in editions:
   prefix=target+'/'if edition=='both'else''
   taken=occupied.copy();siblings={};load_order=None
   for entry_index,entry in enumerate(entries):
    work_progress.update('Checking edition and splitting resources',editions.index(target)*len(entries)+entry_index,len(entries)*len(editions))
    name=entry.filename;suffix=Path(name).suffix.lower();payload_size=entry.file_size
    with ExitStack() as resources:
     stream=resources.enter_context(input.open(entry));header=stream.read(8)
     if suffix in ('.ydd','.ytd','.yft'):
      version=int.from_bytes(header[4:8],'little');expected=(159 if suffix=='.ydd'else 171 if suffix=='.yft'else 5)if target=='enhanced'else(165 if suffix=='.ydd'else 162 if suffix=='.yft'else 13)
      if header[:4]!=b'RSC7'and target=='enhanced':raise ValueError('An encrypted or unsupported native file cannot be converted to Enhanced: '+name)
      if target=='enhanced'and version not in (159,165,171,162,5,13):raise ValueError('Unsupported resource version for Enhanced conversion: '+name)
      if header[:4]==b'RSC7'and version in (159,165,171,162,5,13)and version!=expected:
       folder=Path(resources.enter_context(tempfile.TemporaryDirectory(dir=data,prefix='edition-')));file=folder/Path(name).name
       with file.open('wb') as staged:
        staged.write(header);shutil.copyfileobj(stream,staged,1024*1024)
       native.bridge('convert-'+target,file,folder/'converted');converted=folder/'converted'/file.name
       stream=resources.enter_context(converted.open('rb'));header=stream.read(8);payload_size=converted.stat().st_size
       changes.append({'file':name,'edition':target})
     # Additional stream resources retain collection filenames and spend no YMT slot.
     bits=name.split('/')
     if len(bits)>=3 and bits[1]=='stream'and bits[0].startswith('clothroom_')and suffix in ('.ydd','.ytd','.yld'):
      resource=bits[0];key=(target,resource);size=sizes.get(key,0);part=parts.get(key,0)
      if size and size+payload_size>limit:part+=1;size=0
      parts[key]=part;sizes[key]=size+payload_size
      if part:
       pair=(resource,part)
       if pair not in siblings:
        number=part
        while (resource+'_stream_'+str(number)).casefold() in taken:number+=1
        siblings[pair]=resource+'_stream_'+str(number)
        taken.add(siblings[pair].casefold())
        extra.append((target,resource,siblings[pair]))
       name=siblings[pair]+'/'+'/'.join(bits[1:])
     if name=='load-order.cfg':load_order=header+stream.read()
     else:stream_zip_entry(output,prefix+name,stream,payload_size,header)
   local=[e for e in extra if e[0]==target]
   additions=''.join('ensure '+sibling+'\n'for _,_,sibling in local)
   if load_order is not None:
    output.writestr(prefix+'load-order.cfg',load_order+b'\n'+additions.encode())
   for _,base,sibling in local:output.writestr(prefix+sibling+'/fxmanifest.lua',"fx_version 'cerulean'\ngame 'gta5'\ndependency '"+base+"'\n")
   output.writestr(prefix+'stream-parts.cfg',additions)
  if settings.get('gameBuild'):output.writestr('target-game-build.txt','Selected target: '+str(settings['gameBuild'])+' ('+edition+')\nServer setting: sv_enforceGameBuild '+str(settings['gameBuild'])+'\nSplit sizes are app recommendations, not universal engine limits.\n')
  output.writestr('build-plan.json',json.dumps(plan(project)|{'converted':changes,'streamParts':[{'edition':e,'base':b,'resource':r}for e,b,r in extra]},indent=2))
 return destination

def audit(folder):
 folder=Path(folder).expanduser().resolve()
 if not folder.is_dir():raise ValueError('Choose an existing local server resources folder')
 counts=Counter();resources={};duplicates={};seen={};large=[];total=0
 # Metadata is inspected as data. No manifest or resource script is executed.
 for file in folder.rglob('*'):
  if not file.is_file()or any(p in ('.git','node_modules')for p in file.relative_to(folder).parts):continue
  extension=file.suffix.lower()
  if extension not in ('.ydd','.ytd','.ymt','.yld'):continue
  size=file.stat().st_size;total+=size;counts[extension]+=1;relative=file.relative_to(folder);resource=relative.parts[0];resources[resource]=resources.get(resource,0)+size
  key=file.name.lower()
  if key in seen:duplicates.setdefault(key,[seen[key]]).append(str(relative))
  else:seen[key]=str(relative)
  if size>16*1024**2:large.append({'file':str(relative),'bytes':size})
 return {'folder':str(folder),'counts':dict(counts),'bytes':total,'resources':resources,'duplicateNames':duplicates,'largeStreamingFiles':large,'note':'Duplicate streamed names may override one another. Game limits depend on the enforced game build and client; this scan is not an in-game loading test.'}
