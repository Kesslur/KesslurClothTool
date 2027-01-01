"""Prepare the pinned, Microsoft-signed x64 Fixed Version WebView2 package."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,urllib.request
ROOT=Path(__file__).resolve().parents[1]
def prepare():
 lock=json.loads((ROOT/'tools/webview2-runtime.json').read_text('utf-8'));version=lock['version'];folder=ROOT/'build/webview2';folder.mkdir(parents=True,exist_ok=True)
 archive=folder/('Microsoft.WebView2.FixedVersionRuntime.'+version+'.x64.cab')
 if not archive.is_file():
  temporary=archive.with_suffix('.download')
  with urllib.request.urlopen(lock['url'],timeout=60)as response,temporary.open('wb')as output:
   while chunk:=response.read(1024*1024):output.write(chunk)
  temporary.replace(archive)
 with archive.open('rb')as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
 if digest!=lock['sha256']:raise ValueError('WebView2 package SHA256 does not match the pinned download')
 stage=folder/('extracted-'+version);stage.mkdir(exist_ok=True)
 marker=stage/'.expanded'
 if not marker.is_file():
  with(folder/'expand.log').open('w',encoding='utf-8')as log:subprocess.run(['expand.exe',str(archive),'-F:*',str(stage)],check=True,stdout=log,stderr=subprocess.STDOUT)
  marker.write_text(digest,encoding='utf-8')
 executables=list(stage.rglob('msedgewebview2.exe'))
 if len(executables)!=1:raise ValueError('WebView2 CAB did not contain exactly one runtime executable')
 runtime=executables[0].parent
 verify="$s=Get-AuthenticodeSignature -LiteralPath $env:KCT_VERIFY_WEBVIEW2; if($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'CN=Microsoft Corporation(?:,|$)'){throw 'Invalid Microsoft runtime signature'}; [pscustomobject]@{status=[string]$s.Status;signer=$s.SignerCertificate.Subject;thumbprint=$s.SignerCertificate.Thumbprint;version=(Get-Item -LiteralPath $env:KCT_VERIFY_WEBVIEW2).VersionInfo.FileVersion} | ConvertTo-Json -Compress"
 verification_env=dict(os.environ,KCT_VERIFY_WEBVIEW2=str(executables[0]));verification_env.pop('PSModulePath',None)
 signed=json.loads(subprocess.check_output([shutil.which('pwsh')or'powershell.exe','-NoProfile','-NonInteractive','-Command',verify],text=True,env=verification_env))
 if signed['version']!=version:raise ValueError('WebView2 signed version differs from the pinned package')
 if not(runtime/'msedge.dll').is_file()or not(runtime/'icudtl.dat').is_file():raise ValueError('Incomplete WebView2 runtime files')
 record={**lock,'signature':signed,'folder':str(runtime.relative_to(folder))}
 (folder/'runtime.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
 print('Verified Microsoft WebView2 '+version,flush=True)
 return runtime,record
if __name__=='__main__':print(prepare()[0])
