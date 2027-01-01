import {BufferAttribute,Vector3} from 'three';

// Reduce only the geometry used to find limb paths. Weld coincident seam
// vertices first, then merge connected neighbors within a small spatial cell.
export function compactLimbSurface(position,index,toRoom,heightRange,budget){
 if(budget<16000)return null;
 const count=index?.count??position.count;
 const at=i=>index?index.getX(i):i;
 const vertices=new Map(),point=new Vector3();
 const source=new Int32Array(position.count).fill(-1);
 const xyz=new Float32Array(position.count*3),cells=new Int32Array(position.count*3);
 const spacing=.008*Math.min(1.65,Math.sqrt(Math.max(1,count/(budget*3))));
 let welded=0;
 for(let i=0;i<position.count;i++){
  point.fromBufferAttribute(position,i).applyMatrix4(toRoom);
  if(!Number.isFinite(point.lengthSq())||point.y<heightRange[0]||point.y>heightRange[1])continue;
  const key=Math.round(point.x*50000)+','+Math.round(point.y*50000)+','+Math.round(point.z*50000);
  let id=vertices.get(key);
  if(id===undefined){
   id=welded++;
   vertices.set(key,id);
   point.toArray(xyz,id*3);
   cells.set([Math.floor(point.x/spacing),Math.floor(point.y/spacing),Math.floor(point.z/spacing)],id*3);
  }
  source[i]=id;
 }
 vertices.clear();
 const parents=Int32Array.from({length:welded},(_,i)=>i);
 const root=id=>{
  while(parents[id]!==id){parents[id]=parents[parents[id]];id=parents[id];}
  return id;
 };
 const join=(a,b)=>{
  if(a===b||a<0||b<0)return;
  const i=a*3,j=b*3;
  if(cells[i]!==cells[j]||cells[i+1]!==cells[j+1]||cells[i+2]!==cells[j+2])return;
  const first=root(a),second=root(b);
  if(first!==second)parents[Math.max(first,second)]=Math.min(first,second);
 };
 for(let i=0;i+2<count;i+=3){
  const a=source[at(i)]??-1,b=source[at(i+1)]??-1,c=source[at(i+2)]??-1;
  if(a<0||b<0||c<0)continue;
  join(a,b);join(b,c);join(c,a);
 }
 const mapping=new Int32Array(welded).fill(-1);
 const compact=new Float32Array(welded*3),samples=new Uint32Array(welded);
 let groups=0;
 for(let i=0;i<welded;i++){
  const anchor=root(i);
  if(mapping[anchor]<0)mapping[anchor]=groups++;
  const id=mapping[anchor],offset=id*3;
  mapping[i]=id;
  samples[id]++;
  for(let axis=0;axis<3;axis++)compact[offset+axis]+=xyz[i*3+axis];
 }
 for(let i=0;i<groups;i++)for(let axis=0;axis<3;axis++)compact[i*3+axis]/=samples[i];
 for(let i=0;i<source.length;i++)if(source[i]>=0)source[i]=mapping[source[i]];
 const triangles=[],seen=new Set();
 for(let i=0;i+2<count;i+=3){
  const a=source[at(i)]??-1,b=source[at(i+1)]??-1,c=source[at(i+2)]??-1;
  if(a<0||b<0||c<0||a===b||b===c||c===a)continue;
  const first=Math.min(a,b,c),last=Math.max(a,b,c),middle=a+b+c-first-last;
  const key=groups<=200000?(first*groups+middle)*groups+last:`${first},${middle},${last}`;
  if(seen.has(key))continue;
  seen.add(key);
  triangles.push(a,b,c);
  if(triangles.length>budget*3)return null;
 }
 if(!triangles.length)return null;
 return {position:new BufferAttribute(compact.subarray(0,groups*3),3),
  index:new BufferAttribute(Uint32Array.from(triangles),1),source};
}
