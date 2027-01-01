"""Dedicated WebView2 Windows window; keeps the existing hardware-accelerated renderer."""
from pathlib import Path
import os,subprocess

def register_project_files(executable):
 import ctypes,winreg
 extension='.clothroom'
 prog_id='KesslurClothTool.Project'
 classes=r'Software\Classes'
 def set_value(key,name,value,kind=winreg.REG_SZ):
  with winreg.CreateKey(winreg.HKEY_CURRENT_USER,classes+chr(92)+key) as handle:
   winreg.SetValueEx(handle,name,0,kind,value)
 set_value(prog_id,'','KesslurClothTool Project')
 set_value(prog_id+r'\DefaultIcon','',f'"{executable}",0')
 set_value(prog_id+r'\shell\open\command','',f'"{executable}" -- "%1"')
 set_value(extension+r'\OpenWithProgids',prog_id,b'',winreg.REG_NONE)
 try:existing=winreg.QueryValue(winreg.HKEY_CLASSES_ROOT,extension)
 except FileNotFoundError:existing=''
 if not existing:set_value(extension,'',prog_id)
 ctypes.windll.shell32.SHChangeNotify(0x08000000,0,None,None)

def executable_for(root):
 root=Path(root);executable=next((file for file in (root/'tools/runtime/KesslurClothTool.Desktop.exe',root/'tools/desktop/bin/KesslurClothTool.Desktop.exe',root/'tools/desktop/publish/KesslurClothTool.Desktop.exe')if file.is_file()),None)
 if executable is None:raise RuntimeError('The standalone window is missing. Use the complete portable app folder.')
 return executable

def choose_workspace(root,suggested=None):
 command=[str(executable_for(root)),'--choose-workspace']
 if suggested is not None:
  command.append(str(suggested))
 result=subprocess.run(command,capture_output=True,encoding='utf-8',check=True)
 return Path(result.stdout.strip()).resolve() if result.stdout.strip() else None

def run(root,url,workspace,report=None):
 executable=executable_for(root)
 profile=Path(workspace)/'webview2-profile'
 command=[str(executable),url,str(profile),str(Path(report).resolve())if report else'']
 environment=dict(os.environ)
 # Use the installed Evergreen Runtime, never an inherited Fixed Version path.
 environment.pop('WEBVIEW2_BROWSER_EXECUTABLE_FOLDER',None)
 code=subprocess.call(command,env=environment,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 if code:raise RuntimeError('The standalone window could not start. Install Microsoft Edge WebView2 Evergreen Runtime; see PREREQUISITES.txt in the application folder.')
