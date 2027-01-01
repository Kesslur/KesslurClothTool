import {Line3, MathUtils, Vector3} from 'three';
import {limbSurfaceDistance,openingTracesToJoint,surfaceGraph} from './limb_paths.js';
import {compactLimbSurface} from './limb_mesh.js';

// Weld duplicate UV and material vertices before looking for open cuffs.
export function limbOpenings(meshes, worldInverse, heightRange){
 const [minHeight,maxHeight]=heightRange;
 const vertices=new Map(),points=[],edges=new Map(),parents=[],meshVertices=new Map();
 const faces=[];
 const point=new Vector3();
 const root=id=>{
  while(parents[id]!==id){
   parents[id]=parents[parents[id]];
   id=parents[id];
  }
  return id;
 };
 let remaining=240000;
 const triangleCount=mesh=>(mesh.geometry.index?.count??mesh.geometry.attributes.position.count)/3;
 if(meshes.reduce((total,mesh)=>total+triangleCount(mesh),0)>remaining){
  // Give smaller independent pieces a chance even if a dense shell is too
  // expensive for topology analysis. Only complete meshes enter the graph.
  meshes=[...meshes].sort((a,b)=>triangleCount(a)-triangleCount(b));
 }
 for(const mesh of meshes){
  let {position}=mesh.geometry.attributes,index=mesh.geometry.index;
  let count=index?.count??position.count;
  const toRoom=worldInverse.clone().multiply(mesh.matrixWorld);
  const proxy=count/3>remaining?compactLimbSurface(position,index,toRoom,heightRange,remaining):null;
  if(count/3>remaining&&!proxy)continue;
  if(proxy){position=proxy.position;index=proxy.index;count=index.count;}
  remaining-=count/3;
  const ids=new Int32Array(position.count).fill(-1),owners=new Int32Array(position.count).fill(-1);
  meshVertices.set(mesh,{ids,owners,source:proxy?.source});
  for(let i=0;i<position.count;i++){
   point.fromBufferAttribute(position,i);
   if(!proxy)point.applyMatrix4(toRoom);
   if(!Number.isFinite(point.lengthSq())||point.y<minHeight||point.y>maxHeight)continue;
   const key=[point.x,point.y,point.z].map(value=>Math.round(value*50000)).join(',');
   let id=vertices.get(key);
   if(id===undefined){
    id=points.length;
    vertices.set(key,id);
    points.push(point.clone());
   }
   ids[i]=id;
  }
  for(let i=0;i+2<count;i+=3){
   const original=[i,i+1,i+2].map(vertex=>index?index.getX(vertex):vertex);
   const triangle=original.map(vertex=>ids[vertex]??-1);
   const [first,second,third]=triangle;
   if(first<0||second<0||third<0||first===second||first===third||second===third)continue;
   const face=parents.length;
   parents.push(face);
   faces.push(...triangle);
   for(const vertex of original)if(owners[vertex]<0)owners[vertex]=face;
   for(let j=0;j<3;j++){
    const a=triangle[j],b=triangle[(j+1)%3];
    const key=Math.min(a,b)*2**25+Math.max(a,b);
    // Join faces over welded edges. Independent shells may touch at a vertex.
    const edge=edges.get(key);
    if(!edge){
     edges.set(key,{a,b,count:1,face});
     continue;
    }
    edge.count++;
    const ra=root(edge.face),rb=root(face);
    if(ra!==rb)parents[Math.max(ra,rb)]=Math.min(ra,rb);
   }
  }
 }
 const samples=new Map(),boundary=new Map(),partEdges=new Map();
 for(const edge of edges.values()){
  const {a,b,count,face}=edge;
  const component=root(face);
  if(!samples.has(component)){
   samples.set(component,new Set());
   partEdges.set(component,[]);
  }
  partEdges.get(component).push(edge);
  const vertices=samples.get(component);
  vertices.add(points[a]);vertices.add(points[b]);
  if(count===1){
   if(!boundary.has(component))boundary.set(component,[]);
   boundary.get(component).push({a,b,count});
  }
 }
 for(const [component,vertices] of samples)samples.set(component,[...vertices]);
 const parts=new Map();
 for(const [component,surface] of samples){
  let graph,sampled=false;
  const componentEdges=partEdges.get(component);
  const fillSparseSurface=()=>{
   if(sampled||surface.length>=2600)return;
   sampled=true;
   for(const {a,b,count} of componentEdges){
    if(count<2||points[a].distanceToSquared(points[b])<=.05**2)continue;
    const steps=Math.min(8,Math.ceil(points[a].distanceTo(points[b])/.035));
    for(let i=1;i<steps;i++)surface.push(points[a].clone().lerp(points[b],i/steps));
    if(surface.length>=4200)break;
   }
  };
  const graphScale=surface.length>24000?.008:0;
  const vertexOf=(mesh,index)=>{
   const part=meshVertices.get(mesh);
   const vertex=part?.source?part.source[index]:index;
   const owner=part?.owners[vertex]??-1;
   return owner>=0&&root(owner)===component?part.ids[vertex]:-1;
  };
  parts.set(component,{component,surface,fillSparseSurface,graph:()=>graph||=surfaceGraph(componentEdges,points,graphScale),
   contains:(mesh,index)=>vertexOf(mesh,index)>=0,vertexOf});
 }
 const openingOf=(ring,component)=>{
  const opening=measureOpening(ring.map(id=>points[id]));
  if(!opening||opening.center.y<=minHeight+opening.radius||opening.center.y>=maxHeight-opening.radius)return null;
  return {...opening,...parts.get(component),ring};
 };
 const open=[...boundary].flatMap(([component,edges])=>boundaryLoops(edges).map(ring=>openingOf(ring,component))).filter(Boolean);
 return {open,parts:[...parts.values()],
  findCaps:()=>planarCaps(faces,points,root).map(([ring,component])=>openingOf(ring,component))
   .filter(opening=>opening&&opening.circularity>.62).map(opening=>({...opening,planar:true}))};
}

export function boundaryLoops(edges){
 const neighbors=new Map(),loops=[];
 for(const {a,b,count} of edges.values()){
  if(count!==1)continue;
  if(!neighbors.has(a))neighbors.set(a,[]);
  if(!neighbors.has(b))neighbors.set(b,[]);
  neighbors.get(a).push(b);
  neighbors.get(b).push(a);
 }
 for(const start of neighbors.keys()){
  const ring=[];
  let vertex=start,previous=-1;
  while(neighbors.get(vertex)?.length===2){
   ring.push(vertex);
   const next=neighbors.get(vertex).find(id=>id!==previous);
   neighbors.delete(vertex);
   previous=vertex;
   vertex=next;
  }
  if(vertex===start&&ring.length>=4)loops.push(ring);
 }
 return loops;
}

function planarCaps(faces,points,root){
 const planes=new Map();
 const ab=new Vector3(),ac=new Vector3(),normal=new Vector3();
 for(let i=0;i<faces.length;i+=3){
  const a=points[faces[i]],b=points[faces[i+1]],c=points[faces[i+2]];
  normal.crossVectors(ab.subVectors(b,a),ac.subVectors(c,a));
  if(normal.lengthSq()<1e-12)continue;
  normal.normalize();
  // Use one sign for both windings of the same plane.
  const major=[normal.x,normal.y,normal.z].reduce((best,value)=>Math.abs(value)>Math.abs(best)?value:best);
  if(major<0)normal.negate();
  const key=[root(i/3),Math.round(normal.x*80),Math.round(normal.y*80),Math.round(normal.z*80),Math.round(normal.dot(a)*500)].join(',');
  if(!planes.has(key))planes.set(key,[]);
  planes.get(key).push(i);
 }
 const loops=[];
 for(const patch of planes.values()){
  if(patch.length<2||patch.length>1400)continue;
  const edges=new Map();
  for(const offset of patch)for(let corner=0;corner<3;corner++){
   const a=faces[offset+corner],b=faces[offset+(corner+1)%3];
   const key=Math.min(a,b)*2**25+Math.max(a,b);
   const edge=edges.get(key);
   if(edge)edge.count++;
   else edges.set(key,{a,b,count:1});
  }
  for(const ring of boundaryLoops(edges))loops.push([ring,root(patch[0]/3)]);
 }
 return loops;
}

function measureOpening(ring){
 const center=new Vector3(),normal=new Vector3(),offset=new Vector3(),next=new Vector3();
 let perimeter=0;
 for(let i=0;i<ring.length;i++){
  const edge=ring[i].distanceTo(ring[(i+1)%ring.length]);
  center.addScaledVector(ring[i],edge/2).addScaledVector(ring[(i+1)%ring.length],edge/2);
  perimeter+=edge;
 }
 if(perimeter<.14||perimeter>1.1)return null;
 center.divideScalar(perimeter);
 for(let i=0;i<ring.length;i++){
  offset.copy(ring[i]).sub(center);
  next.copy(ring[(i+1)%ring.length]).sub(center);
  normal.add(offset.cross(next));
 }
 const circularity=2*Math.PI*normal.length()/perimeter**2;
 if(circularity<.40)return null;
 normal.normalize();
 const radius=perimeter/(2*Math.PI);
 const thickness=Math.sqrt(ring.reduce((sum,p)=>sum+offset.copy(p).sub(center).dot(normal)**2,0)/ring.length);
 return thickness<radius*.4?{center,normal,radius,circularity}:null;
}

function pathSupport(samples,path,radius){
 let score=0;
 const widths=[];
 const axis=new Vector3(),offset=new Vector3();
 for(const [part,[a,b]] of path.entries()){
  const length=a.distanceTo(b);
  if(length<.04)return null;
  axis.subVectors(b,a).normalize();
  const sections=Array.from({length:3},()=>({count:0,radii:0,sum:new Vector3()}));
  const outer=Math.min(.18,radius*(part===0?2.70:2.12));
  let proximal=0;
  for(const p of samples){
   offset.subVectors(p,a);
   const along=offset.dot(axis)/length;
   if(along<.05||along>=.95)continue;
   offset.addScaledVector(axis,-along*length);
   const radial=offset.length();
   if(radial<radius*.27||radial>outer)continue;
   const section=sections[Math.min(2,Math.floor(along*3))];
   section.count++;
   section.radii+=radial;
   if(along<.25)proximal++;
   section.sum.addScaledVector(offset,1/radial);
  }
  if(proximal<3)return null;
  for(const {count,sum} of sections){
   if(count<3)return null;
   const surround=1-sum.length()/count;
   if(surround<.29)return null;
   score+=surround;
  }
  const sampled=sections.map(section=>section.radii/section.count).sort((a,b)=>a-b);
  widths.push(Math.max(radius,sampled[1]));
 }
 return {coverage:score/(path.length*3),widths};
}

export function limbFromOpening(openings,target,otherShoulder,kind='arm'){
 const [shoulder,elbow,wrist]=target;
 const upperLength=shoulder.distanceTo(elbow),lowerLength=elbow.distanceTo(wrist);
 const armLength=upperLength+lowerLength;
 const mid=(shoulder.x+otherShoulder.x)/2,side=Math.sign(shoulder.x-mid);
 if(upperLength<.06||lowerLength<.06||!side)return null;
 const options=[];
 const toward=new Vector3(),direction=new Vector3();
 for(const opening of openings){
  const {center,normal,radius,circularity,component,surface,contains,virtual,planar,elbowHint,anchor,fillSparseSurface}=opening;
  const distance=center.distanceTo(shoulder);
  if(distance<upperLength*.55||distance>armLength*1.53||radius>armLength*.26)continue;
  if(planar&&(radius<armLength*.072&&circularity<.87||radius<armLength*.12&&circularity<.71))continue;
  if(kind==='leg'&&(center.y>shoulder.y-armLength*.13||radius>armLength*.19))continue;
  const maxAnchorOffset=upperLength*.90;
  const matchingAnchors=openings.filter(opening=>opening.component===component&&opening.center.distanceTo(shoulder)<maxAnchorOffset&&
   side*(opening.center.x-mid)>Math.abs(shoulder.x-mid)*.52&&
   (kind==='leg'||opening.center.y>shoulder.y-armLength*.28)&&
   opening.center.distanceTo(center)>upperLength*.55&&opening.radius>radius*.60);
  const alignedSide=side*(center.x-mid)>Math.abs(shoulder.x-mid)*.64;
  const traceAnchor=anchor&&anchor.distanceTo(shoulder)<maxAnchorOffset&&anchor.distanceTo(shoulder)<anchor.distanceTo(otherShoulder)*.72;
  const nearSide=side*(center.x-mid)>(kind==='leg'?radius*.22:-armLength*.25);
  // Near the center, a narrow measured loop can belong to one pant leg.
  // An estimated end alone also fits a continuous skirt and is too ambiguous.
  const distinctCuff=kind==='arm'||(opening.ring&&radius<armLength*.13);
  const crosses=!alignedSide&&nearSide&&distinctCuff&&
   (traceAnchor||matchingAnchors.some(anchor=>anchor.center.distanceTo(shoulder)<anchor.center.distanceTo(otherShoulder)*.62)||
    openingTracesToJoint(opening,shoulder,otherShoulder,armLength));
  if(!alignedSide&&!crosses)continue;
  toward.subVectors(center,shoulder).normalize();
  const outward=Math.abs(normal.dot(toward));
  if(outward<(crosses||traceAnchor||matchingAnchors.length?.20:.38))continue;
  direction.copy(normal).multiplyScalar(Math.sign(normal.dot(toward)));
  // Sleeves need lateral or depth clearance from the torso. A leg can
  // remain directly below its hip even when the knee has a bend to undo.
  const vertical=(center.y-shoulder.y)*(kind==='leg'?-1:1);
  const clearance=Math.max(side*(center.x-shoulder.x),Math.abs(center.z-shoulder.z)-radius*.5,vertical);
  if(clearance<Math.max(radius*.92,upperLength*.24))continue;
  const straight=outward>.82;
  const shorter=distance<upperLength*1.13&&straight;
  // Short sleeves should leave the side of the upper torso. Small chest
  // pockets can have a round opening and enough depth to resemble a cuff.
  if(shorter&&side*(center.x-mid)<Math.abs(shoulder.x-mid)*.93)continue;
  const elbows=shorter?[shoulder.clone().lerp(center,.5)]:
   [1,.82,1.18,.64].map(scale=>center.clone().addScaledVector(direction,-lowerLength*scale));
  if(!shorter&&straight)elbows.push(shoulder.clone().lerp(center,upperLength/armLength));
  const shoulders=[shoulder,...matchingAnchors.map(opening=>opening.center)];
  if(!shorter&&elbowHint)elbows.unshift(elbowHint);
  if(traceAnchor)shoulders.push(anchor);
  if(straight&&!shorter){
   const projected=center.clone().addScaledVector(direction,-armLength);
   if(projected.distanceTo(shoulder)<maxAnchorOffset&&side*(projected.x-mid)>Math.abs(shoulder.x-mid)*.52&&
    (kind==='leg'||projected.y>shoulder.y-armLength*.28))shoulders.push(projected);
  }
  fillSparseSurface();
  for(const sourceShoulder of shoulders)for(const joint of elbows){
   const upper=joint.distanceTo(sourceShoulder),lower=joint.distanceTo(center);
   if(!shorter&&(upper<upperLength*.44||upper>upperLength*1.65||side*(joint.x-mid)<Math.abs(shoulder.x-mid)*.45))continue;
   const support=pathSupport(surface,[[sourceShoulder,joint],[joint,center]],radius);
   if(!support||support.coverage<(virtual?.66:.48))continue;
   const arm=upper+lower;
   const scale=Math.min(1,arm/armLength);
   const coverage=Math.min(1,arm/upperLength);
   const goal=shorter?[shoulder,shoulder.clone().lerp(elbow,coverage*.5),
    shoulder.clone().lerp(elbow,coverage)]:
    [shoulder,elbow,elbow.clone().lerp(wrist,MathUtils.clamp((arm-upperLength)/lowerLength,.18,1))];
   const anatomy=shorter?0:Math.abs(upper-upperLength)/upperLength;
   const score=support.coverage*.55+circularity*.20+scale*.15+outward*.10-sourceShoulder.distanceTo(shoulder)*.22-anatomy*.08;
   options.push({points:[sourceShoulder,joint,center],goal,score,radius,widths:support.widths,contains,component,normal,opening});
  }
 }
 options.sort((a,b)=>b.score-a.score);
 const best=options[0];
 if(!best)return null;
 const other=options.find(option=>option.points[2].distanceTo(best.points[2])>best.radius*1.3);
 if(other&&other.score>best.score-.06)return null;
 // Work in metres relative to the arm length. An already aligned sleeve needs no geometry edits.
 const closest=new Vector3();
 const elbowError=Math.min(...[[shoulder,elbow],[elbow,wrist]].map(([a,b])=>
  new Line3(a,b).closestPointToPoint(best.points[1],true,closest).distanceTo(best.points[1])));
 const error=Math.max(elbowError,best.points[2].distanceTo(best.goal[2]));
 const layers=new Map([[best.component,best]]);
 for(const option of options){
  if(layers.has(option.component)||option.score<best.score-.14)continue;
  if(option.points[2].distanceTo(best.points[2])>Math.max(.018,best.radius*.55))continue;
  if(Math.abs(option.normal.dot(best.normal))<.91)continue;
  layers.set(option.component,option);
 }
 const supported=[...layers.values()];
 const radius=Math.max(...supported.map(layer=>layer.radius));
 const widths=best.widths.map((_,index)=>Math.max(...supported.map(layer=>layer.widths[index])));
 const needsFit=error>(kind==='leg'?Math.min(armLength*.13,.028):armLength*.13);
 const torso=kind==='arm'?{center:shoulder.clone().lerp(otherShoulder,.5),width:Math.abs(shoulder.x-otherShoulder.x)}:null;
 let measured;
 const surfaceDistance=(mesh,index)=>{
  measured||=supported.map(layer=>{
   const [start,hinge,end]=layer.points;
   return limbSurfaceDistance(layer.opening,Math.max(armLength,start.distanceTo(hinge)+hinge.distanceTo(end)));
  });
  const layer=supported.findIndex(option=>option.contains(mesh,index));
  return measured[layer]?.(mesh,index)??null;
 };
 return {...best,radius,widths,contains:(mesh,index)=>supported.some(layer=>layer.contains(mesh,index)),needsFit,surfaceDistance,torso};
}
