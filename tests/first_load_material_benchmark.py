"""Alternate serial/parallel cold conversion using identical local DDS pixels."""
from pathlib import Path
from concurrent.futures import Future
from unittest.mock import patch
import sys,tempfile,time,os,json,hashlib,statistics
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import native_assets as native
from PIL import Image
class Serial:
 def submit(self,fn,*args,**kwargs):
  future=Future()
  try:future.set_result(fn(*args,**kwargs))
  except Exception as error:future.set_exception(error)
  return future
with tempfile.TemporaryDirectory(prefix='cold-material-',dir=ROOT/'build')as tmp:
 root=Path(tmp);textures=root/'textures';textures.mkdir()
 for name in ['diff','normal','spec','detail']:Image.frombytes('RGBA',(2048,2048),os.urandom(2048*2048*4)).save(textures/(name+'.dds'),format='DDS')
 shader='<Item><Name>normal_spec_detail</Name><Parameters>'+''.join('<Item name="'+name+'"><Name>'+value+'</Name></Item>'for name,value in [('DiffuseSampler','diff'),('BumpSampler','normal'),('SpecSampler','spec'),('DetailSampler','detail')])+'</Parameters></Item>'
 geometry=[{'name':'test','lod':'High','_shader':shader}];times={'serial':[],'parallel':[]};hashes={};pool=native._IMAGE_CONVERTERS
 for i,mode in enumerate(['serial','parallel','parallel','serial']):
  print('Starting',i,mode,flush=True)
  with patch.object(native,'DEFAULTS',root/str(i)/'defaults'),patch.object(native,'_IMAGE_CONVERTERS',Serial()if mode=='serial'else pool):
   began=time.perf_counter();result=native.model_meshes('unused.xml',textures,[],'jbib_000_u.ydd',geometry=geometry);times[mode].append(round((time.perf_counter()-began)*1000,1))
   pixels=[hashlib.sha256(result[0][key].encode()).hexdigest()for key in ['image','normalMap','roughnessMap','detailMap']]
   if hashes:assert pixels==hashes['pixels'],'Conversion changed image bytes'
   hashes={'pixels':pixels}
 medians={mode:statistics.median(values)for mode,values in times.items()};report={'timesMs':times,'medianMs':medians,'reductionPercent':round((1-medians['parallel']/medians['serial'])*100,1),'identicalImages':True,'textureCount':4,'size':2048,'workers':4};(ROOT/'tests/artifacts/cold-material-01316.json').write_text(json.dumps(report,indent=2));print(report,flush=True)
