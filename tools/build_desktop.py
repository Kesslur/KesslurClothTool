"""Publish the standalone Windows host and include its WebView2 license."""
from pathlib import Path
import os,shutil,subprocess
ROOT=Path(__file__).resolve().parents[1]
sdk=ROOT/'build/dotnet-sdk/dotnet.exe';command=str(sdk)if sdk.is_file()else'dotnet'
subprocess.run([command,'publish',str(ROOT/'tools/desktop/Desktop.csproj'),'-c','Release','-r','win-x64','--self-contained','true','-p:NuGetAudit=false','--ignore-failed-sources','-o',str(ROOT/'tools/desktop/publish')],cwd=ROOT,check=True)
license=Path(os.environ.get('NUGET_PACKAGES',str(Path.home()/'.nuget/packages')))/'microsoft.web.webview2/1.0.4314.35/LICENSE.txt'
if license.is_file():shutil.copy2(license,ROOT/'tools/desktop/publish/WebView2-LICENSE.txt')
