"""Alternate source-baseline and optimized runs without browser interception."""
from pathlib import Path
import os,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
files=['app/main.js','app/scene.js','app/thumbnail.js','app/index.html']
saved={name:(ROOT/name).read_bytes()for name in files}
env=dict(os.environ,KCT_TEST_GPU='1')
for key in ['KCT_BEFORE','KCT_FRONTEND_BUNDLE','KCT_COMPARE_BASELINE']:env.pop(key,None)
try:
 for i in range(1,4):
  try:
   for name in files:
    content=saved[name].replace(b'/app/runtime/main.js',b'/app/main.js')if name.endswith('index.html')else(ROOT/'build/performance-0132'/Path(name).name).read_bytes()
    (ROOT/name).write_bytes(content)
   with(ROOT/f'build/loading-0132-fair-before-{i}.log').open('w',encoding='utf-8')as log:subprocess.run([sys.executable,'tests/loading_pipeline_benchmark.py',f'0131-fair-gpu-before-{i}'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
  finally:
   for name,content in saved.items():(ROOT/name).write_bytes(content)
  with(ROOT/f'build/loading-0132-fair-after-{i}.log').open('w',encoding='utf-8')as log:subprocess.run([sys.executable,'tests/loading_pipeline_benchmark.py',f'0132-fair-gpu-after-{i}'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
  print('Completed alternating GPU pair',i,flush=True)
finally:
 for name,content in saved.items():(ROOT/name).write_bytes(content)
