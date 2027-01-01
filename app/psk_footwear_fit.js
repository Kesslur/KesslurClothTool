import {Box3,MathUtils,Quaternion,Vector3} from 'three';
import {bindJointPosition,pskFitReference} from './limb_skeleton.js';

const sides=[['L','LE','left'],['R','RI','right']];
const sourceAliases=[['calf','lowerleg','shin'],['foot','ankle'],['ball','toe','toe0']];
const targetRoles=['Calf','Foot','Toe0'];
const up=new Vector3(0,1,0);

function sourceChain(bones,side){
 const markers=side.map(key=>key.toLowerCase());
 const joints=sourceAliases.map(aliases=>bones.find(bone=>{
  const name=bone.name.toLowerCase().replace(/[^a-z0-9]/g,'').replace(/^(skel|bip\d+)/,'');
  return markers.some(marker=>aliases.some(alias=>name===alias+marker||name===marker+alias));
 }));
 if(!joints[1]||!joints[2])return null;
 for(let i=1;i<joints.length;i++){
  if(!joints[i-1])continue;
  let parent=joints[i].parent;
  while(parent&&parent!==joints[i-1])parent=parent.parent;
  if(!parent)return null;
 }
 return joints;
}

function footAxis(ankle,toe){
 const direction=toe.clone().sub(ankle);
 direction.y=0;
 return direction;
}

function shoePlacement(points,source,target,side,floor){
 const box=new Box3().setFromPoints(points);
 const span=box.getSize(new Vector3());
 const sourceAxis=footAxis(source[1],source[2]),targetAxis=footAxis(target[1],target[2]);
 if(points.length<24||span.x<.04||span.x>.23||span.y<.035||span.y>.37||span.z<.11||span.z>.48||
    sourceAxis.length()<.06||sourceAxis.length()>.26||targetAxis.length()<.06||
    Math.abs(source[1].x-target[1].x)>.18||Math.abs(source[1].z-target[1].z)>.19||
    box.min.y<floor-.12||box.min.y>floor+.19)return null;
 // Foot orientation is independent on each side. Align yaw and the sole
 // without tilting the authored tread toward a different ankle or toe pivot.
 sourceAxis.normalize();
 targetAxis.normalize();
 const yaw=Math.atan2(new Vector3().crossVectors(sourceAxis,targetAxis).dot(up),sourceAxis.dot(targetAxis));
 if(Math.abs(yaw)>Math.PI*.55)return null;
 const rotation=new Quaternion().setFromAxisAngle(up,yaw);
 const origin=target[1].clone().setY(source[1].y+floor-box.min.y);
 const place=point=>point.sub(source[1]).applyQuaternion(rotation).add(origin);
 const fitted=points.map(point=>place(point.clone())),fittedBounds=new Box3().setFromPoints(fitted);
 if((side==='L'?1:-1)*fittedBounds.getCenter(new Vector3()).x>-.027)return null;
 return {place,fittedBounds};
}

function sectionAt(points,triangles,height,side){
 const section=[],bounds=new Box3();
 for(let i=0;i<triangles.length;i+=3){
  const cut=[];
  for(let corner=0;corner<3;corner++){
   const a=points[triangles[i+corner]],b=points[triangles[i+(corner+1)%3]];
   if((a.y>height)===(b.y>height))continue;
   const point=a.clone().lerp(b,(height-a.y)/(b.y-a.y));
   if(point.x*side<=0)continue;
   cut.push(point);
  }
  if(cut.length===2){
   section.push(cut);
   bounds.expandByPoint(cut[0]).expandByPoint(cut[1]);
  }
 }
 return {section,bounds};
}

function stockLegsAndSoles(room,bindToRoom,ankleHeight){
 const legs=[];
 let sole=Infinity;
 room.character?.traverse(mesh=>{
  if(!mesh.isMesh||!mesh.userData.body||mesh.userData.normalsOnly)return;
  const component=mesh.userData.component;
  if(component!=='lowr'&&component!=='feet')return;
  const {position}=mesh.geometry.attributes,{index}=mesh.geometry;
  const points=Array.from({length:position.count},(_,i)=>new Vector3().fromBufferAttribute(position,i).applyMatrix4(bindToRoom));
  if(component==='lowr'){
   const triangles=index?.array||Array.from({length:points.length},(_,i)=>i);
   legs.push({points,triangles});
  }else if(!room.nativeHeelOffset){
   for(const point of points)sole=Math.min(point.y,sole);
  }
 });
 const distance=ankleHeight-sole;
 const floor=distance>=.055&&distance<=.115?sole:ankleHeight-.087;
 return {legs,floor};
}

function bodySection(legs,height,side){
 const bounds=new Box3(),section=[];
 for(const leg of legs){
  const cut=sectionAt(leg.points,leg.triangles,height,side);
  bounds.union(cut.bounds);
  for(const edge of cut.section)section.push(edge);
 }
 const size=bounds.getSize(new Vector3());
 if(size.x<.036||size.x>.145||size.z<.036||size.z>.21)return null;
 return {section,center:bounds.getCenter(new Vector3())};
}

function outerRadius(section,center,x,z){
 let radius=0;
 for(const [a,b] of section){
  const dx=b.x-a.x,dz=b.z-a.z,ax=a.x-center.x,az=a.z-center.z;
  const determinant=dx*z-dz*x;
  if(Math.abs(determinant)<1e-8)continue;
  const t=(az*x-ax*z)/determinant;
  if(t>=0&&t<=1)radius=Math.max(radius,(ax+t*dx)*x+(az+t*dz)*z);
 }
 return radius;
}

function ankleClearance(side,placement,bootPoints,triangles,legs,ankle,floor){
 if(!legs.length)return bootPoints;
 // Use the actual heel and ankle surface. Bone pivots often sit off-center
 // relative to the outer shoe, especially when the authored sole is wide.
 const heelHeight=ankle.y-.006,heel=bodySection(legs,heelHeight,side);
 const heelCut=sectionAt(bootPoints,triangles,heelHeight,side);
 const heelCenter=heelCut.bounds.getCenter(new Vector3());
 const baseX=heel&&!heelCut.bounds.isEmpty()?MathUtils.clamp(heel.center.x-heelCenter.x,-.025,.025):0;
 for(const point of bootPoints)point.x+=baseX;
 const angleCount=48,angleStep=2*Math.PI/angleCount;
 const directions=Array.from({length:angleCount},(_,i)=>[Math.cos(i*angleStep),Math.sin(i*angleStep)]);
 const sections=[];
 const start=floor+.018,end=placement.fittedBounds.max.y-.024;
 for(let y=start;y<=end;y+=.010){
  const body=bodySection(legs,y,side);
  if(!body)continue;
  const {section:boot}=sectionAt(bootPoints,triangles,y,side);
  const growth=directions.map(([x,z])=>{
   const shell=outerRadius(boot,body.center,x,z),skin=outerRadius(body.section,body.center,x,z);
   // At the collar, some directions are above an intentionally low rim.
   if(shell<.022||skin<.022)return 0;
   return MathUtils.clamp(skin+.010-shell,0,.036);
  });
  const safeGrowth=growth.map((amount,i)=>Math.max(amount,
   growth[(i+1)%angleCount]*.83,growth[(i+angleCount-1)%angleCount]*.83,
   growth[(i+2)%angleCount]*.43,growth[(i+angleCount-2)%angleCount]*.43));
  sections.push({y,center:body.center,growth:safeGrowth});
 }
 if(sections.length<3)return bootPoints;
 const rowGrowth=sections.map(({growth},row)=>growth.map((amount,i)=>Math.max(amount,
  (sections[row-1]?.growth[i]||0)*.66,(sections[row+1]?.growth[i]||0)*.66)));
 for(const [row,section] of sections.entries())section.growth=rowGrowth[row];
 const shift=(section,point)=>{
  const dx=point.x-section.center.x,dz=point.z-section.center.z;
  const radius=Math.hypot(dx,dz);
  if(radius<.014)return;
  const angle=(Math.atan2(dz,dx)/angleStep+angleCount)%angleCount,i=Math.floor(angle);
  const amount=MathUtils.lerp(section.growth[i],section.growth[(i+1)%angleCount],angle-i);
  return [dx/radius*amount,dz/radius*amount];
 };
 for(const point of bootPoints){
  if(point.y<start-.022)continue;
  const next=sections.findIndex(section=>section.y>point.y);
  const last=sections.at(-1);
  const a=next>0?sections[next-1]:next===0?sections[0]:last;
  const b=next>=0?sections[next]:last;
  const t=a===b?0:(point.y-a.y)/(b.y-a.y);
  const weight=MathUtils.smoothstep(point.y,start-.022,start+.006);
  const [dx,dz]=shift(a,point)||[0,0],[ex,ez]=shift(b,point)||[0,0];
  point.x+=MathUtils.lerp(dx,ex,t)*weight;
  point.z+=MathUtils.lerp(dz,ez,t)*weight;
 }
 return bootPoints;
}

export function fitPskFootwear(room,meshes,sourceToRoom,bindToRoom){
 // ActorX typically combines both boots and their material sections in one
 // shared skin. Require a standalone pair whose weighted points all belong
 // to the two authored foot chains.
 if(meshes.length!==1)return null;
 const [mesh]=meshes,reference=pskFitReference(mesh);
 const {attributes,index}=mesh.geometry;
 if(!reference||!attributes.pskSourcePoint||!index||index.count>720000)return null;
 const transform=sourceToRoom.clone().multiply(mesh.matrixWorld),inverse=transform.clone().invert();
 const sourceSides=new Map();
 const plans=sides.map((side,index)=>{
  const chain=sourceChain(reference.bones,side);
  const target=targetRoles.map(role=>bindJointPosition(room,room.boneMap['SKEL_'+side[0]+'_'+role],bindToRoom));
  if(!chain||target.some(point=>!point))return null;
  const source=chain.map(bone=>bone?.position.clone().applyMatrix4(transform));
  for(const bone of chain)if(bone)sourceSides.set(reference.bones.indexOf(bone),index);
  return {source,target,points:[],triangles:[]};
 });
 if(plans.some(plan=>!plan))return null;
 const position=attributes.position,used=new Set(index.array);
 const vertices=new Map(),local=new Vector3();
 for(const vertex of used){
  const sourcePoint=attributes.pskSourcePoint.getX(vertex);
  const original=reference.weights[sourcePoint];
  if(!original?.length)return null;
  const amount=[0,0];
  for(const {bone,weight} of original){
   const side=sourceSides.get(bone);
   if(side!==undefined)amount[side]+=weight;
  }
  const side=Number(amount[1]>amount[0]),total=amount[side],plan=plans[side];
  if(!total||total<.98*reference.totals[sourcePoint])return null;
  const point=local.fromBufferAttribute(position,vertex).clone().applyMatrix4(transform);
  vertices.set(vertex,{side,point,offset:plan.points.length});
  plan.points.push(point);
 }
 for(let i=0;i<index.count;i+=3){
  const face=[vertices.get(index.getX(i)),vertices.get(index.getX(i+1)),vertices.get(index.getX(i+2))];
  if(face.some(vertex=>vertex.side!==face[0].side))return null;
  plans[face[0].side].triangles.push(...face.map(vertex=>vertex.offset));
 }

 const ankleHeight=(plans[0].target[1].y+plans[1].target[1].y)/2;
 const {legs,floor}=stockLegsAndSoles(room,bindToRoom,ankleHeight);
 const placed=plans.map(({source,target,points,triangles},side)=>{
  const placement=shoePlacement(points,source,target,sides[side][0],floor);
  if(!placement)return null;
  const fitted=points.map(point=>placement.place(point.clone()));
  return ankleClearance(side===0?-1:1,placement,fitted,triangles,legs,target[1],floor);
 });
 if(placed.some(points=>!points))return null;
 const changes=[];
 for(const [vertex,{side,offset}] of vertices){
  const delta=placed[side][offset].applyMatrix4(inverse).sub(local.fromBufferAttribute(position,vertex));
  if(delta.lengthSq()>1e-12)changes.push(vertex*3,delta.x,delta.y,delta.z);
 }
 return {changes:[Float32Array.from(changes)]};
}
