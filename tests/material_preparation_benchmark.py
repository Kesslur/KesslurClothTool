"""Same-pixel material preparation benchmark; saves the unmodified baseline for comparison."""
from pathlib import Path
import hashlib,importlib.util,json,statistics,sys,time,random
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'vendor/python'))
from PIL import Image
import native_assets as current
folder=ROOT/'build/performance-0130';spec=importlib.util.spec_from_file_location('native_before',folder/'native_before.py');before=importlib.util.module_from_spec(spec);spec.loader.exec_module(before)
texture=folder/'fabric.dds'
if not texture.exists():
 image=Image.frombytes('RGB',(1024,1024),random.Random(13).randbytes(1024*1024*3)).convert('RGBA');image.save(texture)
report={}
for label,module in [('before',before),('after',current)]:
 module.DEFAULTS=folder/label/'defaults';meshes=[{'name':'surface-'+str(i),'source':[0,0,i],'component':'jbib','colour':'#ffffff','lod':'High','_shader':'<Item><Name>ped</Name><RenderBucket value="0"/><Parameters><Item name="DiffuseSampler"><Name>fabric</Name></Item></Parameters></Item>'}for i in range(16)]
 samples=[];result=None
 for i in range(4):
  start=time.perf_counter();result=module.model_meshes(folder/'model.xml',folder,[],'jbib_000_u.ydd',geometry=meshes,materials_only=True);samples.append(round((time.perf_counter()-start)*1000,3))
 report[label]={'samplesMs':samples,'warmMedianMs':statistics.median(samples[1:]),'resultSha256':hashlib.sha256(json.dumps(result,sort_keys=True).encode()).hexdigest()}
assert report['before']['resultSha256']==report['after']['resultSha256'],'Pixels or material properties changed'
report['warmReductionPercent']=round(100*(1-report['after']['warmMedianMs']/report['before']['warmMedianMs']),1)
(ROOT/'tests/artifacts/material-preparation-0130.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
