"""Developer-only live fixture: one shoe, four expression amounts."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import pack_builder
source=ROOT/'build/heel-export-proof/clothroom_heel_parity_fixed/stream'
paths=[*source.glob('*.ydd'),*source.glob('*.ytd')];records=[];byid={}
for path in paths:
 identity=hashlib.sha256(path.read_bytes()).hexdigest();byid[identity]=path;records.append({'id':identity,'name':path.name,'resourceName':'fixture'})
model=next(r for r in records if r['name'].endswith('.ydd'));items=[]
for order,height in enumerate([0,5,10,20]):items.append({'id':'lift-'+str(height),'name':'Lift '+str(height),'nativeSource':model['id'],'sourceName':model['name'],'sourceResource':'fixture','component':'feet','slot':'feet','gender':'female','order':order,'metadata':{'heelHeight':height,'audio':'shoe_heels'}})
project={'name':'Heel Lift Proof','assets':records,'items':items}
files,resources=pack_builder.build_collections(project,items,byid.__getitem__,lambda i,p:(byid[model['id']].read_bytes(),{}),ROOT/'build/heel-lift-compilation')
for name,data in files.items():
 target=ROOT/'build/heel-lift-proof'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
print(json.dumps({'resources':resources,'amounts':[0,5,10,20]}))
