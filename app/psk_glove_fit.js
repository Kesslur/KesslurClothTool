import {MathUtils,Matrix4,Quaternion,Vector3} from 'three';
import {bindJointPosition,pskFitReference} from './limb_skeleton.js';

const digits=['thumb','index','middle','ring','pinky'];
const sides=[['L','le'],['R','ri']];
const bareArms=/^m_player_arms_bare(?:_master)?$/i;
const gloveMaterial=/(?:^|[_ -])gloves?(?:[_ -]|$)|^mi_swat99_arms_\d+$/i;
const gloveOnlyMaterial=/(?:^|[_ -])hazmat[_ -]arms$/i;
const proximalThumb=/_Finger0[01]$/;
const fingerJoint=/_Finger\d[012]$/;

function atPivot(linear,source,target){
 return linear.setPosition(target.clone().sub(source.clone().applyMatrix4(linear)));
}

function palmFrame(wrist,index,middle,pinky){
 const forward=middle.clone().sub(wrist).normalize();
 const across=pinky.clone().sub(index);
 across.addScaledVector(forward,-across.dot(forward)).normalize();
 return new Matrix4().makeBasis(across,new Vector3().crossVectors(forward,across),forward);
}

function segment(from,tip,to,end,carry){
 const axis=tip.clone().sub(from),aim=end.clone().sub(to);
 const length=axis.length(),targetLength=aim.length();
 if(length<.004||targetLength<.004||targetLength/length<.40||targetLength/length>2.25)return null;
 axis.divideScalar(length);
 const roll=axis.clone().applyQuaternion(carry);
 const rotation=new Quaternion().setFromUnitVectors(roll,aim.normalize()).multiply(carry);
 const scale=MathUtils.clamp(targetLength/length,.57,1.65)-1;
 const {x,y,z}=axis;
 const stretch=new Matrix4().set(1+scale*x*x,scale*x*y,scale*x*z,0,
  scale*y*x,1+scale*y*y,scale*y*z,0,scale*z*x,scale*z*y,1+scale*z*z,0,0,0,0,1);
 return atPivot(new Matrix4().makeRotationFromQuaternion(rotation).multiply(stretch),from,to);
}

function sideRig(room,bones,sourceToRoom,bindToRoom,side,suffix){
 const source={};
 for(const bone of bones){
  const name=bone.name.toLowerCase();
  if(name.endsWith('_'+suffix))source[name.slice(0,-3)]=bone.position.clone().applyMatrix4(sourceToRoom);
 }
 const prefix='SKEL_'+side+'_';
 const actual=name=>bindJointPosition(room,room.boneMap?.[prefix+name],bindToRoom);
 const wrist=source.hand,elbow=source.lowerarm,shoulder=source.upperarm;
 const hand=actual('Hand'),forearm=actual('Forearm'),upperarm=actual('UpperArm');
 if(!wrist||!elbow||!shoulder||!hand||!forearm||!upperarm||
    shoulder.distanceTo(upperarm)>.23||wrist.distanceTo(hand)>.28)return null;
 const palmKeys=['index','middle','pinky'];
 const sourceKnuckles=palmKeys.map(name=>source[name+'_2']);
 const targetKnuckles=[1,2,4].map(digit=>actual('Finger'+digit+'0'));
 if(sourceKnuckles.some(point=>!point)||targetKnuckles.some(point=>!point))return null;
 const fromPalm=palmFrame(wrist,...sourceKnuckles),toPalm=palmFrame(hand,...targetKnuckles);
 if(fromPalm.determinant()<.95||toPalm.determinant()<.95)return null;
 const palmBasisInverse=fromPalm.invert();
 const palmRotation=new Quaternion().setFromRotationMatrix(toPalm.clone().multiply(palmBasisInverse));
 const breadth=MathUtils.clamp(targetKnuckles[0].distanceTo(targetKnuckles[2])/
  sourceKnuckles[0].distanceTo(sourceKnuckles[2]),.75,1.32);
 const reach=MathUtils.clamp(targetKnuckles[1].distanceTo(hand)/sourceKnuckles[1].distanceTo(wrist),.73,1.42);
 const palm=atPivot(toPalm.clone().scale(new Vector3(breadth,1,reach)).multiply(palmBasisInverse),wrist,hand);
 // Match the cuff at the wrist and keep its twist aligned with the palm. The
 // wrist and knuckle weights then meet without turning the cuff independently.
 const cuff=segment(wrist,elbow,hand,forearm,palmRotation);
 if(!cuff)return null;
 const map=new Map([['hand',{name:prefix+'Hand',fit:palm}]]);
 const cuffJoint=prefix+'Forearm';
 for(const name of ['lowerarm','lowerarm_twist_1','lowerarm_twist_2','lowerarm_hlp_back']){
  if(source[name])map.set(name,{name:cuffJoint,fit:cuff});
 }
 for(const [index,digit] of digits.entries()){
  // ActorX's non-thumb joints start at the metacarpal. GTA's start at the
  // knuckle. Keep the source palm weights on the hand bone.
  const first=index===0?1:2;
  if(first===2)map.set(digit+'_1',{name:prefix+'Hand',fit:palm});
  const sourceBones=[first,first+1,first+2].map(part=>source[digit+'_'+part]);
  const names=[0,1,2].map(part=>'Finger'+index+part);
  const targetBones=names.map(actual);
  if(sourceBones.some(point=>!point)||targetBones.some(point=>!point))return null;
  for(const [part,name] of names.entries()){
   const from=sourceBones[part],to=targetBones[part];
   const tip=sourceBones[part+1]||from.clone().lerp(sourceBones[part-1],-1);
   const end=targetBones[part+1]||to.clone().lerp(targetBones[part-1],-1);
   const fit=segment(from,tip,to,end,palmRotation);
   if(!fit)return null;
   map.set(digit+'_'+(first+part),{name:prefix+name,fit});
  }
 }
 return map;
}

function relaxThumbWeb(sections,vertices){
 // The source and GTA thumb put different pivots beneath the web. Retarget
 // the authored weights, then limit exceptional distances across the web's
 // edges. Weld coincident points so material and UV seams remain closed.
 const welds=new Map(),byVertex=new Map();
 for(const [vertex,entry] of vertices){
  const key=entry.rest.toArray().map(value=>Math.round(value*1e5)).join(',');
  if(!welds.has(key))welds.set(key,{...entry,id:welds.size,correction:new Vector3(),step:new Vector3(),samples:0});
  const weld=welds.get(key);
  weld.editable&&=entry.editable;
  weld.thumb||=entry.thumb;
  byVertex.set(vertex,weld);
 }
 const edges=new Map();
 for(const section of sections)for(let i=0;i<section.length;i+=3){
  const corners=[0,1,2].map(offset=>byVertex.get(section[i+offset]));
  for(let edge=0;edge<3;edge++){
   const a=corners[edge],b=corners[(edge+1)%3];
   if(a===b||!a.editable&&!b.editable||!a.thumb&&!b.thumb)continue;
   const distance=a.rest.distanceTo(b.rest);
   // Keep the normal differences in finger breadth while capping sharp
   // displacements across tiny triangles in the transition.
   const limit=Math.max(distance*1.75,distance+.0035);
   if(distance>1e-5)edges.set(Math.min(a.id,b.id)+':'+Math.max(a.id,b.id),{a,b,limit});
  }
 }
 const direction=new Vector3();
 for(let iteration=0;iteration<9;iteration++){
  for(const {a,b,limit} of edges.values()){
   direction.copy(b.fitted).add(b.correction).sub(a.fitted).sub(a.correction);
   const distance=direction.length();
   if(distance<=limit)continue;
   const share=a.editable&&b.editable ? .5 : 1;
   direction.multiplyScalar((distance-limit)/distance*share);
   if(a.editable){a.step.add(direction);a.samples++;}
   if(b.editable){b.step.sub(direction);b.samples++;}
  }
  for(const weld of welds.values())if(weld.samples){
   weld.correction.addScaledVector(weld.step,.86/weld.samples).clampLength(0,.014);
   weld.step.set(0,0,0);weld.samples=0;
  }
 }
 return byVertex;
}

function groupIndices(index,group){
 return Array.from({length:group.count},(_,offset)=>index.getX(group.start+offset));
}

function bareFingerIndices(index,groups,sourceVertices,reference,targets){
 const belongsToFinger=new Uint8Array(reference.weights.length);
 for(const [point,weights] of reference.weights.entries()){
  if(!reference.totals[point])continue;
  const fingerWeight=weights.reduce((sum,{bone,weight})=>sum+
   (fingerJoint.test(targets[bone]?.name)?weight:0),0);
  belongsToFinger[point]=Number(fingerWeight>=.95*reference.totals[point]);
 }
 const selected=new Map();
 for(const group of groups){
  const retained=selected.get(group.materialIndex)||[];
  for(let i=group.start;i+2<group.start+group.count;i+=3){
   const triangle=[index.getX(i),index.getX(i+1),index.getX(i+2)];
   if(triangle.every(vertex=>belongsToFinger[sourceVertices.getX(vertex)]))retained.push(...triangle);
  }
  if(retained.length)selected.set(group.materialIndex,retained);
 }
 return selected;
}

function pskGloveSource(meshes){
 // ActorX imports retain one mesh, one source point index per wedge, and
 // separate material ranges, including the original bare arms if present.
 if(meshes.length!==1)return null;
 const [mesh]=meshes,reference=pskFitReference(mesh),materials=mesh.material;
 const {attributes,index,groups}=mesh.geometry;
 if(!reference||!attributes.pskSourcePoint||!index||!Array.isArray(materials))return null;
 const armGroups=groups.filter(group=>bareArms.test(materials[group.materialIndex]?.name));
 const gloves=groups.filter(group=>{
  const name=materials[group.materialIndex]?.name;
  return gloveMaterial.test(name)||(!armGroups.length&&gloveOnlyMaterial.test(name));
 });
 if(!gloves.length||armGroups.length+gloves.length!==groups.length)return null;
 if(!armGroups.length&&reference.weights.some(weights=>weights.some(({bone,weight})=>weight>0&&
    !/^(?:hand|(?:thumb|index|middle|ring|pinky)_\d|lowerarm(?:_twist_\d|_hlp_back)?)_(?:le|ri)$/i.test(reference.bones[bone].name))))return null;
 return {mesh,reference,attributes,index,armGroups,gloves};
}

export function isPskGlovePair(meshes){
 return !!pskGloveSource(meshes);
}

export function fitPskGloves(room,meshes,sourceToRoom,bindToRoom){
 const source=pskGloveSource(meshes);
 if(!source)return null;
 const {mesh,reference,attributes,index,armGroups,gloves}=source;
 const transform=sourceToRoom.clone().multiply(mesh.matrixWorld);
 const plans=sides.map(([side,suffix])=>sideRig(room,reference.bones,transform,bindToRoom,side,suffix));
 if(plans.some(plan=>!plan))return null;
 const names=[],targets=reference.bones.map(bone=>{
  const name=bone.name.toLowerCase(),side=sides.findIndex(([,suffix])=>name.endsWith('_'+suffix));
  if(side<0)return null;
  const target=plans[side].get(name.slice(0,-3));
  if(!target)return null;
  if(!names.includes(target.name))names.push(target.name);
  return {...target,index:names.indexOf(target.name)};
 });
 // Fingerless variants can share one material across the original forearms
 // and the exposed fingertips. Keep the authored digit geometry in that
 // material even though the forearms are replaced by the freemode body.
 const drawIndices=bareFingerIndices(index,armGroups,attributes.pskSourcePoint,reference,targets);
 const sections=[...gloves.map(group=>groupIndices(index,group)),...drawIndices.values()];
 const points=new Set();
 for(const section of sections)for(const vertex of section)points.add(vertex);
 const position=attributes.position,indices=new Uint16Array(position.count*4),weights=new Float32Array(indices.length);
 const inverse=transform.clone().invert(),local=new Vector3(),point=new Vector3(),fitted=new Vector3(),sample=new Vector3();
 const coverage=new Uint32Array(names.length),vertices=new Map();
 for(const vertex of [...points].sort((a,b)=>a-b)){
  const pointIndex=attributes.pskSourcePoint.getX(vertex),original=reference.weights[pointIndex];
  if(!original?.length)return null;
  local.fromBufferAttribute(position,vertex);
  point.copy(local).applyMatrix4(transform);
  fitted.set(0,0,0);
  const merged=new Map();
  let valid=0;
  for(const {bone,weight} of original){
   const target=targets[bone];
   if(!target)continue;
   fitted.addScaledVector(sample.copy(point).applyMatrix4(target.fit),weight);
   valid+=weight;
   merged.set(target.index,(merged.get(target.index)||0)+weight);
  }
  if(!valid||valid/reference.totals[pointIndex]<.95)return null;
  const supported=[...merged].sort((a,b)=>b[1]-a[1]).slice(0,4);
  const total=supported.reduce((sum,part)=>sum+part[1],0);
  let thumb=0,web=0;
  for(const [offset,[joint,weight]] of supported.entries()){
   indices[vertex*4+offset]=joint;
   weights[vertex*4+offset]=weight/total;
   if(weight/total>.20)coverage[joint]++;
   if(proximalThumb.test(names[joint]))thumb+=weight/total;
   if(names[joint].endsWith('_Hand'))web+=weight/total;
  }
  vertices.set(vertex,{rest:local.clone(),fitted:fitted.divideScalar(valid).applyMatrix4(inverse).clone(),
   thumb:thumb>.12,editable:thumb+web>.66});
 }
 if(sides.some(([side])=>digits.some((_,digit)=>!(coverage[names.indexOf('SKEL_'+side+'_Finger'+digit+'2')]>=3))))return null;
 const welds=relaxThumbWeb(sections,vertices),deltas=[];
 for(const [vertex,{rest,fitted}] of vertices){
  sample.copy(fitted).add(welds.get(vertex).correction).sub(rest);
  if(sample.lengthSq()>1e-12)deltas.push(vertex*3,sample.x,sample.y,sample.z);
 }
 const components=values=>({getComponent:(vertex,slot)=>values[vertex*4+slot]});
 return {changes:[Float32Array.from(deltas)],skin:{names,skinIndex:components(indices),skinWeight:components(weights)},
  gloveGroups:[new Set([...gloves.map(group=>group.materialIndex),...drawIndices.keys()])],
  drawIndices,skinGroups:new Set(drawIndices.keys())};
}
