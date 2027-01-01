"""Reproducible offline frontend bundles. esbuild is a build-only dependency."""
from pathlib import Path
import base64,hashlib,io,json,subprocess,tarfile,urllib.request
ROOT=Path(__file__).resolve().parents[1]
VERSION='0.28.2'
INTEGRITY='5ebpxr3nWMzrL/rnUI755Jkuee0bHL/Gq0WTF9lvcpv73wAp5eu8MfBUgWK9bhWvZjj7yX8etf/8tI8Ney695g=='
folder=ROOT/'build'/'esbuild';exe=folder/'esbuild.exe'
if not exe.is_file():
 url='https://registry.npmjs.org/@esbuild/win32-x64/-/win32-x64-'+VERSION+'.tgz'
 with urllib.request.urlopen(url,timeout=60)as response:payload=response.read()
 if base64.b64encode(hashlib.sha512(payload).digest()).decode()!=INTEGRITY:raise ValueError('esbuild package integrity mismatch')
 folder.mkdir(parents=True,exist_ok=True)
 with tarfile.open(fileobj=io.BytesIO(payload),mode='r:gz')as archive:
  exe.write_bytes(archive.extractfile('package/esbuild.exe').read())
  (folder/'package.json').write_bytes(archive.extractfile('package/package.json').read())
 (folder/'package-integrity.txt').write_text(url+'\nsha512-'+INTEGRITY+'\n',encoding='utf-8')
if subprocess.check_output([str(exe),'--version'],text=True).strip()!=VERSION:raise ValueError('Unexpected esbuild version')
out=ROOT/'app/runtime';out.mkdir(exist_ok=True)
command=[str(exe),'app/main.js','app/viewer.js','--bundle','--format=esm','--splitting','--platform=browser','--target=chrome120','--minify','--keep-names','--legal-comments=eof','--alias:three=./vendor/three.module.js','--alias:three/addons=./vendor/addons','--external:/vendor/meshoptimizer/*','--outdir=app/runtime','--metafile=build/frontend-bundle.json']
subprocess.run(command,cwd=ROOT,check=True)
meta=json.loads((ROOT/'build/frontend-bundle.json').read_text('utf-8'))
# Retire only files previously generated in this exact build directory.
manifest=out/'manifest.json'
old=json.loads(manifest.read_text('utf-8'))if manifest.is_file()else{}
current={Path(name).name for name in meta['outputs']}
for name in old.get('outputs',[]):
 target=(out/name).resolve()
 if target.parent!=out.resolve():raise ValueError('Invalid frontend output path')
 if name not in current:target.unlink(missing_ok=True)
manifest.write_text(json.dumps({'esbuild':VERSION,'outputs':sorted(current),'inputs':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in meta['inputs']}},indent=2),encoding='utf-8')
print('Bundled',len(meta['inputs']),'modules into',len(current),'files')
