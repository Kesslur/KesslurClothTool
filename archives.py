"""Offline ZIP/7z/RAR intake; extract file contents without writing archive paths."""
from pathlib import Path
import work_progress
from contextlib import nullcontext
import os, re, shutil, subprocess, zipfile, tempfile, tarfile, threading, zlib
MAX_FILES=20000
MAX_ARCHIVE_ENTRIES=100_000
MAX_FOLDER_FILES=100_000
MAX_FILE_GIB=100
MAX_FILE=MAX_FILE_GIB*1024**3
MAX_TOTAL=100*1024**3
ARCHIVE_TOTAL_ERROR="The archive expands past 100 GiB. Extract it and import the files in smaller batches."
ARCHIVE_COUNT_ERROR=f"The archive contains more than {MAX_ARCHIVE_ENTRIES:,} entries. Extract it and import the files in smaller batches."
EXTENSIONS={'.fbx','.psk','.blend','.bundle','.dae','.stl','.ply','.ydd','.ytd','.yft','.yld','.ymt','.meta','.lua','.glb','.gltf','.bin','.obj','.mtl','.png','.jpg','.jpeg','.webp','.dds','.json','.txt','.md','.xml','.fxap','.cfg','.dat','.js','.css','.html','.svg','.ogg','.wav'}

SINGLE_PLAYER_EXTENSIONS={'.oiv','.rpf'}
COMPRESSED_EXTENSIONS={'.zip','.7z','.rar'}
NESTED_ARCHIVES=COMPRESSED_EXTENSIONS|SINGLE_PLAYER_EXTENSIONS|{'.pak'}
MODEL_EXTENSIONS={'.ydd','.yft','.fbx','.psk','.blend','.bundle','.dae','.stl','.ply','.glb','.gltf','.obj'}
MODEL_EXTENSIONS.update({'.pskx','.usd','.usda','.usdc','.usdz','.abc','.vrm','.3mf'})
UNREAL_FILES={'.uasset','.uexp','.ubulk','.uptnl','.utoc','.ucas'}
EXTENSIONS.update(MODEL_EXTENSIONS|UNREAL_FILES|{'.tga','.tif','.tiff','.exr','.ktx2'})

def iostore_pak(name, tocs):
 return Path(name).suffix.lower()=='.pak' and str(Path(name).with_suffix('.utoc').as_posix()).casefold() in tocs

def clean_path(name):
 name=name.replace('\\','/')
 if name.startswith('./'):name=name[2:]
 if name.startswith('/')or any(part in ('..','')for part in name.split('/'))or ':'in name or '\x00'in name:raise ValueError('The archive contains an unsafe path: '+name[:120])
 return name

def read_archive(path,extension,sink=None,cancelled=lambda:False,stream_sink=None,*,source_name=None,warnings=None,data=None,depth=0):
 from sp_import import read_single_player
 if extension=='.pak':
  from unreal_import import read_pak
  return read_pak(path,source_name or Path(path).name,data,sink,cancelled)
 if extension in SINGLE_PLAYER_EXTENSIONS:
  return read_single_player(path,source_name or Path(path).name,sink,cancelled)

 with tempfile.TemporaryDirectory(prefix='clothroom-nested-') as directory:
  def collect(name,chunks):
   if Path(name).suffix.lower() in NESTED_ARCHIVES:
    with tempfile.NamedTemporaryFile(dir=directory,delete=False) as payload:
     payload.writelines(chunks)
    return Path(payload.name)
   if stream_sink:
    return stream_sink(name,chunks)
   with tempfile.NamedTemporaryFile(dir=directory,delete=False) as payload:
    payload.writelines(chunks)
   target=Path(payload.name)
   try:
    return sink(name,target) if sink else target.read_bytes()
   finally:
    target.unlink()

  failures=[]
  entries=_read_compressed(path,extension,cancelled,collect,failures)
  tocs={name.casefold() for name,_ in entries if name.lower().endswith('.utoc')}
  results=[]
  nested_count=sum(Path(name).suffix.lower() in NESTED_ARCHIVES for name,_ in entries)
  nested_index=0
  for name,result in entries:
   suffix=Path(name).suffix.lower()
   if iostore_pak(name,tocs):
    try:results.append((name,sink(Path(name).name,result) if sink else result.read_bytes()))
    finally:result.unlink()
    continue
   if suffix not in NESTED_ARCHIVES:
    results.append((name,result))
    continue
   start=45+55*nested_index/nested_count
   nested_index+=1
   end=45+55*nested_index/nested_count
   try:
    with work_progress.phase(start,end):
     work_progress.update('Opening '+Path(name).name,0,1)
     if suffix in SINGLE_PLAYER_EXTENSIONS:
      nested=read_single_player(result,name,sink,cancelled,identity=f'{Path(path).resolve()}!{name}')
     else:
      if suffix in COMPRESSED_EXTENSIONS and depth>=1:raise ValueError('Extract deeply nested archives before importing.')
      nested_warnings=[]
      nested=read_archive(result,suffix,sink,cancelled,stream_sink,source_name=name,warnings=nested_warnings,data=data,depth=depth+1)
      failures.extend({'name':name+'/'+entry['name'],'reason':entry['reason']} for entry in nested_warnings)
   except (OSError,ValueError,RuntimeError,zipfile.BadZipFile) as error:
    if cancelled():raise
    reason=('The nested GTA archive could not be decoded' if isinstance(error,FileNotFoundError) else str(error))
    failures.append({'name':name,'reason':reason})
   else:
    results.extend((entry if entry.startswith(name+'/') else name+'/'+entry,record) for entry,record in nested)
   finally:
    result.unlink()
  if failures and not any(Path(name).suffix.lower() in MODEL_EXTENSIONS|{'.uasset','.utoc'} for name,_ in results):
   raise ValueError(' '.join(f"{entry['name']}: {entry['reason']}" for entry in failures))
  if warnings is not None:warnings.extend(failures)
  return results


def _read_compressed(path,extension,cancelled,stream_sink,failures):
 accepted=EXTENSIONS|NESTED_ARCHIVES
 if extension in {'.7z','.rar'}:
  import sevenzip
  decoder=sevenzip.RAR_DECODER if extension=='.rar' else sevenzip.DECODER
  if decoder.is_file():return sevenzip.read(path,None,cancelled,stream_sink,extensions=accepted,rar=extension=='.rar')
 results=[];total=0;seen=set();expected_bytes=0;expected_files=0;completed=0
 nested=False
 def progress(name):
  with work_progress.phase(0,45) if nested else nullcontext():
   work_progress.update('Extracting '+Path(name).name,total if expected_bytes else completed,expected_bytes or expected_files or 1)
 def accept(name,stream):
  nonlocal total,completed
  if cancelled():raise ValueError('Import cancelled')
  name=clean_path(name)
  if name.casefold()in seen:raise ValueError('The archive contains duplicate paths: '+name)
  seen.add(name.casefold())
  def chunks():
   nonlocal total
   size=0
   while True:
    if cancelled():raise ValueError('Import cancelled')
    chunk=stream.read(1024*1024)
    if not chunk:break
    size+=len(chunk);total+=len(chunk)
    if size>MAX_FILE:raise ValueError(f'{name} exceeds the {MAX_FILE_GIB} GiB per-file import limit.')
    if total>MAX_TOTAL:raise ValueError(ARCHIVE_TOTAL_ERROR)
    yield chunk
    if expected_bytes:progress(name)
  result=stream_sink(Path(name).name,chunks())
  results.append((name,result))
  completed+=1;progress(name)
 if extension=='.zip':
  with zipfile.ZipFile(path)as archive:
   nested=any(not m.is_dir() and Path(m.filename).suffix.lower() in NESTED_ARCHIVES for m in archive.infolist())
   expected_bytes=sum(m.file_size for m in archive.infolist()if not m.is_dir()and Path(m.filename).suffix.lower()in accepted)
   if len(archive.infolist())>MAX_ARCHIVE_ENTRIES:raise ValueError(ARCHIVE_COUNT_ERROR)
   for member in archive.infolist():
    if cancelled():raise ValueError('Import cancelled')
    if member.is_dir():continue
    name=clean_path(member.filename)
    if Path(name).suffix.lower()not in accepted:continue
    if member.file_size>MAX_FILE:raise ValueError(f'{name} exceeds the {MAX_FILE_GIB} GiB per-file import limit.')
    if total+member.file_size>MAX_TOTAL:raise ValueError(ARCHIVE_TOTAL_ERROR)
    if (member.external_attr>>16)&0o170000==0o120000:raise ValueError('Archive symbolic links are not supported')
    with archive.open(member)as stream:
     try:accept(name,stream)
     except (zipfile.BadZipFile,zlib.error,EOFError) as error:
      if cancelled():raise ValueError('Import cancelled') from error
      failures.append({'name':name,'reason':str(error) or 'The compressed file ended unexpectedly.'})
 else:
  tar=shutil.which('tar.exe')or shutil.which('bsdtar')or shutil.which('tar')
  if not tar:raise ValueError('RAR and 7z support requires the local Windows tar/libarchive tool')
  flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
  work_progress.update('Reading compressed pack directory',0,1)
  try:listing=subprocess.run([tar,'-tf',str(Path(path).resolve())],capture_output=True,creationflags=flags,timeout=120)
  except subprocess.TimeoutExpired as error:raise ValueError('Reading the archive directory took more than two minutes. Extract this pack to a folder and import that folder instead.')from error
  if listing.returncode:raise ValueError('Could not read archive directory: '+listing.stderr.decode('utf-8','replace')[-300:])
  names=listing.stdout.decode('utf-8','replace').splitlines()
  nested=any(Path(name).suffix.lower() in SINGLE_PLAYER_EXTENSIONS for name in names)
  expected_files=sum(1 for name in names if Path(name).suffix.lower()in accepted)
  if len(names)>MAX_ARCHIVE_ENTRIES:raise ValueError(ARCHIVE_COUNT_ERROR)
  # libarchive converts the source into a tar stream in one pass. No archive
  # entry is restored to its own path, and solid RAR/7z packs are read once.
  with tempfile.TemporaryFile()as errors:
   process=subprocess.Popen([tar,'-cf','-','--format=pax','@'+str(Path(path).resolve())],stdout=subprocess.PIPE,stderr=errors,creationflags=flags)
   done=threading.Event()
   def stop_cancelled():
    while not done.wait(.1):
     if cancelled():
      if process.poll()is None:process.kill()
      return
   threading.Thread(target=stop_cancelled,daemon=True).start()
   try:
    with tarfile.open(fileobj=process.stdout,mode='r|',bufsize=1024*1024)as archive:
     for count,member in enumerate(archive,1):
      if cancelled():raise ValueError('Import cancelled')
      if count>MAX_ARCHIVE_ENTRIES:raise ValueError(ARCHIVE_COUNT_ERROR)
      if member.isdir():continue
      name=clean_path(member.name)
      if not member.isfile():raise ValueError('Archive links and special files are not supported')
      if Path(name).suffix.lower()not in accepted:continue
      if member.size>MAX_FILE:raise ValueError(f'{name} exceeds the {MAX_FILE_GIB} GiB per-file import limit.')
      if total+member.size>MAX_TOTAL:raise ValueError(ARCHIVE_TOTAL_ERROR)
      with archive.extractfile(member)as stream:accept(name,stream)
    process.stdout.close();process.wait(timeout=60)
    if process.returncode:
     errors.seek(0,2);errors.seek(max(0,errors.tell()-500));raise ValueError('Could not extract archive: '+errors.read().decode('utf-8','replace'))
   except subprocess.TimeoutExpired as error:raise ValueError('Finishing archive extraction took too long. Extract the pack to a folder and import that folder instead.')from error
   except tarfile.TarError as error:raise ValueError('Could not read compressed archive: '+str(error))from error
   finally:
    done.set()
    if process.poll()is None:process.kill();process.wait()
    process.stdout.close()

 if not results and not failures:raise ValueError('No supported clothing, texture, model or FiveM resource files were found')
 return results


def read_folders(folders,sink,cancelled,stream_sink=None,*,data=None,warnings=None):
 import stat,work_progress
 from gta6_import import export_root,read_export
 from unreal_import import installed_project,read_installed_game
 if not isinstance(folders,list) or not 1<=len(folders)<=128:raise ValueError('Choose between 1 and 128 folders')
 roots=[]
 for value in folders:
  if not isinstance(value,str) or not Path(value).is_absolute():raise ValueError('Choose a local folder')
  root=Path(value).resolve(strict=True)
  if not root.is_dir():raise ValueError('A selected folder is no longer available')
  if root not in roots:roots.append(root)
 entries=[];pending=[];total=0;scopes=set();games=set()
 archives=NESTED_ARCHIVES
 sixng_roots={root:export_root(root) for root in roots} if stream_sink else {}
 work_progress.update('Scanning selected folders',0,1)
 for root in roots:
  sixng_root=sixng_roots.get(root)
  if sixng_root and any(other!=root and root.is_relative_to(other) and sixng_roots.get(other)==sixng_root for other in roots):
   continue
  label=root.name or 'Clothing'
  base=label;index=2
  while label.casefold() in scopes:label=f'{base} ({index})';index+=1
  scopes.add(label.casefold())
  if sixng_root:
   def warn(name,reason):
    if warnings is None:raise ValueError(reason)
    warnings.append({'name':label+'/'+name,'reason':reason})
   decoded=read_export(sixng_root,root,sink,stream_sink,cancelled,warn,
    max_files=MAX_FOLDER_FILES-len(entries)-len(pending),max_bytes=MAX_TOTAL-total)
   total+=sum(record['size'] for _,record in decoded)
   # Keep the original catalog-relative paths for GLB companion resolution even
   # when the user selects one model directory instead of the export root.
   entries.extend((clean_path(label+'/'+name),record) for name,record in decoded)
   continue
  project=installed_project(root)
  if project:
   if project in games:continue
   games.add(project)
   try:
    decoded=read_installed_game(project,data,sink,cancelled)
   except (OSError,ValueError,RuntimeError) as error:
    if warnings is None or cancelled():raise
    warnings.append({'name':project.name,'reason':str(error)})
   else:
    entries.extend((clean_path(label+'/'+name),record) for name,record in decoded)
   continue
  for directory,subdirs,files in os.walk(root):
   if cancelled():raise ValueError('Import cancelled')
   folder=Path(directory)
   def reparse(path):
    info=path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)
   subdirs[:]=sorted(name for name in subdirs if not reparse(folder/name) and name.lower() not in ('.git','node_modules'))
   for name in sorted(files):
    path=folder/name
    if path.suffix.lower() not in EXTENSIONS|archives or reparse(path) or not path.is_file():continue
    size=path.stat().st_size;total+=size
    if size>MAX_FILE:raise ValueError(f'{path.name} exceeds the {MAX_FILE_GIB} GiB per-file import limit.')
    if total>MAX_TOTAL:raise ValueError('Selected folders exceed 100 GiB combined. Import fewer folders at a time.')
    if len(entries)+len(pending)>=MAX_FOLDER_FILES:raise ValueError(f'Selected folders contain more than {MAX_FOLDER_FILES:,} files. Import fewer files at a time.')
    pending.append((clean_path(label+'/'+path.relative_to(root).as_posix()),path))
 tocs={name.casefold() for name,path in pending if path.suffix.lower()=='.utoc'}
 for index,(name,path) in enumerate(pending):
  if cancelled():raise ValueError('Import cancelled')
  work_progress.update('Reading '+path.name,index,len(pending))
  if path.suffix.lower() in archives and not iostore_pak(name,tocs):
   nested_warnings=[]
   try:
    with work_progress.phase(100*index/len(pending),100*(index+1)/len(pending)):
     nested=read_archive(path,path.suffix.lower(),sink,cancelled,stream_sink,warnings=nested_warnings,data=data)
   except (OSError,ValueError,RuntimeError,zipfile.BadZipFile) as error:
    if warnings is None or cancelled():raise
    warnings.append({'name':name,'reason':str(error)})
    continue
   if warnings is not None:warnings.extend({'name':name+'/'+entry['name'],'reason':entry['reason']} for entry in nested_warnings)
   total+=sum(record['size'] for _,record in nested)
   if total>MAX_TOTAL:raise ValueError('Selected folders and extracted archives exceed 100 GiB combined. Import fewer folders or archives at a time.')
   for inner,record in nested:entries.append((clean_path(name+'/'+inner),record))
  else:entries.append((name,sink(path.name,path)))
  if len(entries)>MAX_FOLDER_FILES:raise ValueError(f'Selected folders and extracted archives contain more than {MAX_FOLDER_FILES:,} files. Import fewer files at a time.')
 work_progress.update('Folder files read',len(pending),len(pending))
 return entries
