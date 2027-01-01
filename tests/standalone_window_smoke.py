"""Verify the packaged standalone window, real GPU and native streamed ZIP output."""
from pathlib import Path
import json,os,subprocess,sys,zipfile
ROOT=Path(__file__).resolve().parents[1];report=ROOT/'tests/artifacts/standalone-packaged.json';workspace=Path(os.environ.get('KCT_TEST_WORKSPACE',ROOT/'build/standalone-packaged-test'))
DIST=Path(os.environ.get('KCT_TEST_DIST',ROOT/'dist/Clothroom-v0.7'))
process=subprocess.Popen([str(DIST/'KesslurClothTool.exe'),'--workspace',str(workspace),'--port','0','--desktop-test',str(report)],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
assert process.wait(timeout=180)==0
value=json.loads(report.read_text());assert value['ready']and value['standalone']and value['nativeExport']and not value['nativeExportError'],value
assert 'v'+(ROOT/'VERSION').read_text(encoding='ascii').strip()==value['version']and 'SwiftShader'not in value['gpu'],value
assert value['runtimeMode']=='installed-evergreen',value
assert value['windowChrome']=={'openedMaximized':True,'borderless':True,'fitsWorkArea':True,'buttons':3,'restored':True,'maximizedAgain':True,'roundedRestored':True,'squareMaximized':True},value
assert value['zoomIndicator']=={'zoomIn':'UI zoom 125%','zoomOut':'UI zoom 90%','zoomReset':'UI zoom 100%','hidden':True},value
assert value['exportFinished'] and value['exportFolderAction'] and 'Open KesslurClothTool' in value['exportInstructions'],value
assert not Path(value['browserProcessPath']).resolve().is_relative_to(DIST.resolve()),value
assert Path(value['browserProcessPath']).name=='msedgewebview2.exe',value
assert not(DIST/'WebView2').exists(),DIST
with zipfile.ZipFile(str(report)+'.export.zip')as pack:
 assert 'project.clothroom.json'in pack.namelist();project=json.loads(pack.read('project.clothroom.json'));assert len(project['items'])==0
print('PASS packaged standalone GPU window and native streaming export:',value['gpu'])
