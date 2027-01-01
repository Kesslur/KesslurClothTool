"""Build a portable, offline Windows app. Run after publishing tools/native/publish; the desktop host is built automatically."""
from pathlib import Path
import argparse,json,os,shutil,subprocess,sys,zipfile,hashlib,tempfile,re
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.parse_args()
archive=ROOT/'dist'/'KesslurClothTool-Windows.zip'
version=(ROOT/'VERSION').read_text(encoding='ascii').strip()
if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',version):
 raise ValueError('VERSION must use major.minor.patch')

build_root=ROOT/'build'
build_root.mkdir(exist_ok=True)
mapping_requirements=ROOT/'tools/unreal-mapping-requirements.txt'
mapping_deps=build_root/'unreal-mapping-deps'
mapping_stamp=mapping_deps/'requirements.sha256'
mapping_digest=hashlib.sha256(mapping_requirements.read_bytes()).hexdigest()
if not mapping_stamp.is_file() or mapping_stamp.read_text()!=mapping_digest:
 subprocess.run([sys.executable,'-m','pip','install','--require-hashes','--no-deps','--only-binary=:all:',
                 '--upgrade','--target',str(mapping_deps),'-r',str(mapping_requirements)],cwd=ROOT,check=True)
 mapping_stamp.write_text(mapping_digest)
with tempfile.TemporaryDirectory(prefix='windows-release-',dir=build_root) as directory:
 staging=Path(directory)
 portable=staging/'KesslurClothTool'
 subprocess.run([sys.executable,str(ROOT/'tools/build_frontend.py')],cwd=ROOT,check=True)
 subprocess.run([sys.executable,str(ROOT/'tools/build_desktop.py')],cwd=ROOT,check=True)
 archive_helper=ROOT/'tools/archive';archive_manifest=json.loads((archive_helper/'manifest.json').read_text('utf-8'))
 for name,digest in archive_manifest['files'].items():
  if hashlib.sha256((archive_helper/name).read_bytes()).hexdigest()!=digest:raise ValueError('Archive helper checksum mismatch: '+name)
 command=[sys.executable,'-m','PyInstaller','--noconfirm','--onedir','--windowed','--icon',str(ROOT/'tools/desktop/KesslurClothTool.ico'),'--name','KesslurClothTool','--paths',str(ROOT/'vendor'/'python'),'--distpath',str(staging),'--workpath',str(staging/'work'),'--specpath',str(staging),'--exclude-module','playwright','--exclude-module','pytest','--exclude-module','tkinter']
 command+=['--paths',str(mapping_deps),'--collect-data','usmap_generator','--collect-all','capstone','--copy-metadata','marauder']
 for package in ('marauder','numpy','scipy','capstone','cryptography','cffi','pycparser'):
  metadata=next(mapping_deps.glob(package+'-*.dist-info'))
  for license_file in metadata.glob('LICENSE*'):
   if license_file.is_file():
    command+=['--add-data',str(license_file)+';'+str(Path('licenses/unreal-mappings')/package)]
  for license_file in (metadata/'licenses').rglob('*'):
   if license_file.is_file():
    relative=license_file.relative_to(metadata/'licenses')
    command+=['--add-data',str(license_file)+';'+str(Path('licenses/unreal-mappings')/package/relative.parent)]
 for source,dest in [('app','app'),('VERSION','.'),('fivem','fivem'),('tools/archive','tools/archive'),('tools/native/deps/CodeWalker-NOTICE.txt','licenses')]:command+=['--add-data',str(ROOT/source)+';'+dest]
 # UnityPy loads its type database from disk, and its export package imports the audio runtime.
 command+=['--collect-data','UnityPy','--collect-data','archspec','--collect-all','astc_encoder','--collect-binaries','fmod_toolkit']
 # fsspec's optional spreadsheet backends are not used by the local bundle reader.
 command+=['--exclude-module','pandas','--exclude-module','openpyxl']
 for package in ('UnityPy','tpk-ar','lz4','brotli','texture2ddecoder','etcpak','astc-encoder-py','fmod_toolkit','pyfmodex','fsspec','attrs','archspec'):
  command+=['--copy-metadata',package]
 # PyInstaller already collects Pillow and its image codecs through the import hooks.
 for entry in (ROOT/'vendor').iterdir():
  if entry.name!='python':command+=['--add-data',str(entry)+';'+('vendor/'+entry.name if entry.is_dir() else 'vendor')]
 sdk=ROOT/'build/dotnet-sdk/dotnet.exe'
 with tempfile.TemporaryDirectory(prefix='shared-runtime-',dir=ROOT/'build') as shared_directory:
  shared=Path(shared_directory)/'runtime'
  shutil.copytree(ROOT/'tools/desktop/publish',shared,ignore=shutil.ignore_patterns('*.pdb'))
  native=Path(shared_directory)/'native'
  subprocess.run([str(sdk) if sdk.is_file() else 'dotnet','publish',str(ROOT/'tools/native/Native.csproj'),'-c','Release','-r','win-x64','--self-contained','true','-p:SharedDesktopRuntime=true','-p:NuGetAudit=false','--ignore-failed-sources','-o',str(native)],cwd=ROOT,check=True)
  for path in native.rglob('*'):
   if not path.is_file() or path.suffix.lower()=='.pdb':continue
   target=shared/path.relative_to(native)
   if target.exists():
    if path.read_bytes()!=target.read_bytes():raise ValueError(f'Shared runtime file differs: {path.relative_to(native)}')
   else:
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(path,target)
  command+=['--add-data',str(shared)+';tools/runtime',str(ROOT/'server.py')]
  env={**os.environ,'PYTHONPATH':os.pathsep.join(filter(None,(str(mapping_deps),os.environ.get('PYTHONPATH'))))}
  subprocess.run(command,cwd=ROOT,check=True,env=env)
 for name in ['README.md','LICENSE','PREREQUISITES.txt']:shutil.copy2(ROOT/name,portable/name)
 shutil.copytree(ROOT/'docs',portable/'docs',dirs_exist_ok=True)
 shutil.copytree(ROOT/'fivem/clothroom_reference',portable/'reference/clothroom_reference',dirs_exist_ok=True)
 shutil.copytree(ROOT/'fivem/clothroom_capture',portable/'reference/clothroom_capture',dirs_exist_ok=True)
 shutil.copytree(ROOT/'tools/licenses',portable/'licenses',dirs_exist_ok=True)

 temporary=staging/archive.name
 with zipfile.ZipFile(temporary,'x',zipfile.ZIP_DEFLATED,compresslevel=7) as output:
  output.mkdir('KesslurClothTool/workspace/')
  for path in portable.rglob('*'):
   if path.is_file() and not path.is_relative_to(portable/'_internal/vendor/python') and path.suffix.lower()!='.pdb':
    output.write(path,'KesslurClothTool/'+path.relative_to(portable).as_posix())
 archive.parent.mkdir(parents=True,exist_ok=True)
 temporary.replace(archive)

print('Compressed download v'+version+': '+str(archive)+' ('+str(round(archive.stat().st_size/1024/1024,1))+' MB)')
