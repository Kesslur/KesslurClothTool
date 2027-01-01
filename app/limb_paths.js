import {Vector3} from 'three';

export function surfaceGraph(edges,points,cellSize=0){
 const nodes=[],byPoint=new Map();
 for(const {a,b} of edges){
  for(const id of [a,b]){
   if(byPoint.has(id))continue;
   byPoint.set(id,nodes.length);
   nodes.push(points[id]);
  }
 }
 if(cellSize)return coarsenedGraph(edges,nodes,byPoint,cellSize);
 const links=nodes.map(()=>[]);
 for(const {a,b} of edges){
  const i=byPoint.get(a),j=byPoint.get(b),length=points[a].distanceTo(points[b]);
  links[i].push([j,length]);links[j].push([i,length]);
 }
 return {nodes,links,indexOf:id=>byPoint.get(id)};
}

function coarsenedGraph(edges,nodes,byPoint,cellSize){
 const cells=nodes.map(({x,y,z})=>[x,y,z].map(value=>Math.floor(value/cellSize)).join(','));
 const parent=Int32Array.from(nodes,(_point,i)=>i);
 const find=i=>{
  while(parent[i]!==i){
   parent[i]=parent[parent[i]];
   i=parent[i];
  }
  return i;
 };
 // Merge only connected edges within a cell. Crossing fabric can occupy the
 // same cell without belonging to the same branch.
 for(const {a,b} of edges){
  const i=byPoint.get(a),j=byPoint.get(b);
  if(cells[i]!==cells[j])continue;
  const first=find(i),second=find(j);
  if(first!==second)parent[Math.max(first,second)]=Math.min(first,second);
 }
 const remap=new Int32Array(nodes.length),clusters=new Map(),reduced=[],counts=[];
 for(let i=0;i<nodes.length;i++){
  const root=find(i);
  if(!clusters.has(root)){
   clusters.set(root,reduced.length);
   reduced.push(new Vector3());counts.push(0);
  }
  const index=clusters.get(root);
  remap[i]=index;
  reduced[index].add(nodes[i]);counts[index]++;
 }
 reduced.forEach((point,index)=>point.divideScalar(counts[index]));
 const links=reduced.map(()=>[]),seen=new Set();
 for(const {a,b} of edges){
  const i=remap[byPoint.get(a)],j=remap[byPoint.get(b)];
  const key=Math.min(i,j)*2**21+Math.max(i,j);
  if(i===j||seen.has(key))continue;
  seen.add(key);
  const length=reduced[i].distanceTo(reduced[j]);
  links[i].push([j,length]);links[j].push([i,length]);
 }
 return {nodes:reduced,links,indexOf:id=>remap[byPoint.get(id)]};
}

function trace(graph,origin,length){
 const {nodes,links}=graph;
 const gap=nodes.map(point=>point.distanceTo(origin));
 const closest=gap.reduce((best,value)=>Math.min(best,value),Infinity);
 if(closest>length*.28)return null;
 const limit=Math.min(closest+length*.10,length*.28),starts=[];
 for(let i=0;i<gap.length;i++)if(gap[i]<=limit)starts.push([i,gap[i]]);
 return walkSurface(graph,starts,length*1.69);
}

function walkSurface({nodes,links},starts,ceiling){
 const distances=new Float32Array(nodes.length).fill(Infinity);
 const previous=new Int32Array(nodes.length).fill(-1);
 const step=.004;
 const bins=Array.from({length:Math.floor(ceiling/step)+2},()=>[]);
 for(const [index,distance] of starts){
  distances[index]=distance;
  bins[Math.floor(distances[index]/step)].push(index);
 }
 for(let bucket=0;bucket<bins.length;bucket++){
  const open=bins[bucket];
  while(open.length){
   const index=open.pop(),distance=distances[index];
   if(Math.floor(distance/step)!==bucket)continue;
   for(const [next,edge] of links[index]){
    const cost=Math.fround(distance+edge);
    if(cost>=distances[next]||cost>ceiling)continue;
    distances[next]=cost;previous[next]=index;
    bins[Math.floor(cost/step)].push(next);
   }
  }
 }
 return {distances,previous};
}

export function limbSurfaceDistance(opening,length){
 const graph=opening.graph();
 if(graph.nodes.length>24000)return null;
 const nodes=opening.ring?[...new Set(opening.ring.map(graph.indexOf))]:[opening.tipNode];
 const starts=nodes.filter(node=>node!==undefined).map(node=>[node,0]);
 if(!starts.length)return null;
 const lead=opening.virtual?opening.center.distanceTo(graph.nodes[opening.tipNode])*1.25:0;
 const {distances}=walkSurface(graph,starts,length*1.75+lead);
 return (mesh,index)=>{
  const node=graph.indexOf(opening.vertexOf(mesh,index));
  return node===undefined?null:Math.max(0,distances[node]-lead);
 };
}

export function openingTracesToJoint(opening,joint,oppositeJoint,length){
 if(!opening.ring)return false;
 const graph=opening.graph();
 if(graph.nodes.length>24000)return false;
 const ring=[...new Set(opening.ring.map(graph.indexOf))].filter(node=>node!==undefined);
 if(ring.length<4)return false;
 const ringDistance=origin=>{
  const route=trace(graph,origin,length);
  if(!route)return Infinity;
  const distances=ring.map(node=>route.distances[node]).sort((a,b)=>a-b);
  return distances[Math.floor(distances.length*.50)];
 };
 const own=ringDistance(joint);
 return own>length*.55&&own<length*1.55&&ringDistance(oppositeJoint)>own+length*.19;
}

export function roundedLimbEnds(parts,target,otherShoulder,kind='arm'){
 const [shoulder,elbow,wrist]=target;
 const length=shoulder.distanceTo(elbow)+elbow.distanceTo(wrist);
 const side=Math.sign(shoulder.x-otherShoulder.x),mid=(shoulder.x+otherShoulder.x)/2;
 const offset=new Vector3(),ends=[];
 for(const part of parts){
  if(part.surface.length<42)continue;
  const graph=part.graph(),{nodes}=graph;
  if(nodes.length<42||nodes.length>24000)continue;
  const result=trace(graph,shoulder,length);
  if(!result)continue;
  const {distances,previous}=result;
  let opposite;
  const tips=[];
  for(let i=0;i<nodes.length;i++){
   const point=nodes[i],distance=distances[i];
   if(!Number.isFinite(distance)||distance<length*.79||distance>length*1.65)continue;
   if(graph.links[i].some(([neighbor])=>distances[neighbor]>distance+.0005))continue;
   if(side*(point.x-mid)<Math.abs(shoulder.x-mid)*.38){
    if(kind==='leg')continue;
    // A crossed wrist can sit on the other side of the torso. Let the path
    // back to the shoulder decide its side when that evidence is clear.
    if(opposite===undefined)opposite=trace(graph,otherShoulder,length);
    if(opposite&&opposite.distances[i]<distance+length*.20)continue;
   }
   const vertical=(point.y-shoulder.y)*(kind==='leg'?-.82:.82);
   const protrusion=Math.max(side*(point.x-shoulder.x),Math.abs(point.z-shoulder.z)*.68,vertical);
   if(protrusion<length*.22||point.distanceToSquared(shoulder)<(length*.63)**2)continue;
   tips.push(i);
  }
  tips.sort((a,b)=>distances[b]-distances[a]);
  const selected=[];
  for(const i of tips){
   if(selected.some(index=>nodes[index].distanceToSquared(nodes[i])<(length*.25)**2))continue;
   selected.push(i);
   if(selected.length>=5)break;
  }
  for(const tip of selected){
   const distalDistance=distances[tip];
   const cuffDistance=distalDistance-length*.135;
   const center=section(nodes,distances,previous,tip,cuffDistance,length);
   const past=section(nodes,distances,previous,tip,cuffDistance-length*.15,length);
   const hinge=section(nodes,distances,previous,tip,cuffDistance*.53,length);
   if(!center||!past||!hinge)continue;
   const normal=center.point.clone().sub(past.point).normalize();
   if(normal.lengthSq()<.99)continue;
   const radius=Math.max(...[center,past].map(({samples,point})=>Math.sqrt(samples.reduce((sum,vertex)=>{
    offset.subVectors(vertex,point);
    return sum+offset.lengthSq()-offset.dot(normal)**2;
   },0)/samples.length)));
   if(radius<length*.056||radius>length*.23)continue;
   if(ends.some(end=>end.component===part.component&&end.center.distanceToSquared(center.point)<(length*.11)**2))continue;
   const anchor=section(nodes,distances,previous,tip,length*.16,length);
   ends.push({...part,center:center.point,normal,radius:radius*1.10,circularity:.60,virtual:true,
    elbowHint:hinge.point,anchor:anchor?.point,tipNode:tip});
  }
 }
 return ends;
}

function section(nodes,distances,previous,tip,distance,length){
 let index=tip;
 while(previous[index]>=0&&distances[previous[index]]>distance)index=previous[index];
 const representative=nodes[index];
 const samples=nodes.filter((point,i)=>Math.abs(distances[i]-distance)<length*.075&&
  point.distanceToSquared(representative)<(length*.36)**2);
 if(samples.length<6)return null;
 const point=samples.reduce((sum,vertex)=>sum.add(vertex),new Vector3()).divideScalar(samples.length);
 return {point,samples};
}
