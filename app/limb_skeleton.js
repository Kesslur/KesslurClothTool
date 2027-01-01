import {Box3,Line3,MathUtils,Matrix4,Vector3} from 'three';

const LIMB_JOINTS={
 arm:[['upperarm','humerus','arm'],['forearm','lowerarm','elbow'],['hand','wrist']],
 leg:[['thigh','upperleg','upleg','femur'],['calf','lowerleg','leg','knee','shin','tibia'],['foot','ankle']],
};
const foreignSide={left:'le',right:'ri'};
const pskFitSources=new WeakMap();

export function rememberPskFitSource(mesh,source){
 pskFitSources.set(mesh,source);
}

export function pskFitReference(mesh){
 return pskFitSources.get(mesh)||null;
}

function jointKey(name){
 return name.split(':').at(-1).toLowerCase().replace(/[^a-z0-9]/g,'')
  .replace(/^(mixamorig\d*|bip\d+|skel|def|org)/,'');
}

function matchesJoint(name,side,aliases){
 const local=jointKey(name);
 return [side,side[0]].some(prefix=>aliases.some(alias=>local===prefix+alias||local===alias+prefix));
}

function foreignJoint(bones,side,aliases){
 return bones.find(bone=>aliases.some(alias=>jointKey(bone.name)===alias+foreignSide[side]));
}

function descendantOf(bone,ancestor){
 for(let parent=bone;parent;parent=parent.parent)if(parent===ancestor)return true;
 return false;
}

export function pskArmSupport(mesh){
 const source=pskFitSources.get(mesh),pointIndex=mesh.geometry.attributes.pskSourcePoint;
 if(!source||!pointIndex)return null;
 const joints=['left','right'].map(side=>source.bones.find(bone=>matchesJoint(bone.name,side,LIMB_JOINTS.arm[0]))
  ||foreignJoint(source.bones,side,LIMB_JOINTS.arm[0]));
 if(joints.some(joint=>!joint)||joints[0]===joints[1])return null;
 const inArm=source.bones.map(bone=>joints.some(joint=>descendantOf(bone,joint)));
 const byPoint=source.weights.map((weights,i)=>source.totals[i]>0?MathUtils.clamp(
  weights.reduce((sum,{bone,weight})=>sum+(inArm[bone]?weight:0),0)/source.totals[i],0,1):null);
 return vertex=>byPoint[pointIndex.getX(vertex)];
}

function skinReference(room,mesh,worldInverse){
 const psk=pskFitSources.get(mesh),pointIndex=mesh.geometry.attributes.pskSourcePoint;
 if(psk&&pointIndex){
  const toRoom=worldInverse.clone().multiply(mesh.matrixWorld);
  return {skeleton:psk,position:bone=>bone.position.clone().applyMatrix4(toRoom),
   influence:(vertex,bones)=>{
    const point=pointIndex.getX(vertex);
    if(!psk.totals[point])return 0;
    return psk.weights[point].reduce((sum,{bone,weight})=>sum+(bones.has(bone)?weight:0),0)/psk.totals[point];
   }};
 }
 if(!mesh.isSkinnedMesh)return null;
 const saved=room.originalBindings?.get(mesh);
 const skeleton=saved?.skeleton||mesh.skeleton;
 const bind=saved?.bind||mesh.bindMatrix;
 const {skinIndex,skinWeight,position:vertices}=mesh.geometry.attributes;
 if(!skeleton||!bind)return null;
 const weighted=skinIndex?.itemSize===4&&skinWeight?.itemSize===4&&
  skinIndex.count===vertices.count&&skinWeight.count===vertices.count;
 const toRoom=worldInverse.clone().multiply(mesh.matrixWorld).multiply(bind.clone().invert());
 return {skeleton,position:bone=>{
  const inverse=skeleton.boneInverses[skeleton.bones.indexOf(bone)];
  return inverse&&new Vector3().setFromMatrixPosition(inverse.clone().invert()).applyMatrix4(toRoom);
 },influence:weighted?(vertex,bones)=>{
  let amount=0;
  for(let component=0;component<4;component++){
   if(bones.has(skinIndex.getComponent(vertex,component)))amount+=skinWeight.getComponent(vertex,component);
  }
  return amount;
 }:null};
}

export function authoredBodyBasis(room,mesh,worldInverse){
 const source=skinReference(room,mesh,worldInverse);
 if(!source)return null;
 const {skeleton,position}=source;
 const sides=['left','right'];
 let [left,right]=sides.map(side=>
  skeleton.bones.find(bone=>matchesJoint(bone.name,side,LIMB_JOINTS.arm[0])));
 // The standalone GLTF conversion and ActorX use opposite forward conventions.
 if(!left&&!right)[left,right]=(pskFitSources.has(mesh)?sides:[...sides].reverse()).map(side=>
  foreignJoint(skeleton.bones,side,LIMB_JOINTS.arm[0]));
 const pelvis=skeleton.bones.find(bone=>['hips','hip','pelvis'].includes(jointKey(bone.name)));
 if(!left||!right||!pelvis||!descendantOf(left,pelvis)||!descendantOf(right,pelvis))return null;
 const [a,b,hips]=[left,right,pelvis].map(position);
 if(!a||!b||!hips)return null;
 const shoulders=a.clone().lerp(b,.5),rightward=b.clone().sub(a);
 const width=rightward.length();
 if(width<1e-5)return null;
 rightward.divideScalar(width);
 const upward=shoulders.clone().sub(hips);
 upward.addScaledVector(rightward,-upward.dot(rightward));
 const height=upward.length();
 if(height<1e-5)return null;
 upward.divideScalar(height);
 const rearward=new Vector3().crossVectors(rightward,upward).normalize();
 return {hips,shoulders,width,height,rotation:new Matrix4().makeBasis(rightward,upward,rearward).invert()};
}

export function bindJointPosition(room,joint,bindToRoom){
 if(!room.rest.has(joint))return null;
 const matrix=new Matrix4(),local=new Matrix4();
 for(let bone=joint;bone?.isBone;bone=bone.parent){
  const rest=room.rest.get(bone);
  if(!rest)return null;
  matrix.premultiply(local.compose(rest.p,rest.q,bone.scale));
 }
 return new Vector3().setFromMatrixPosition(matrix).applyMatrix4(bindToRoom);
}

function authoredCuff(mesh,vertices,toRoom,points,weight){
 const wrist=points[2],axis=wrist.clone().sub(points[1]).normalize();
 const sample=new Vector3(),relative=new Vector3(),near=[];
 let end=-Infinity;
 for(let i=0;i<vertices.count;i++){
  if(weight(mesh,i)<.7)continue;
  sample.fromBufferAttribute(vertices,i).applyMatrix4(toRoom);
  relative.subVectors(sample,wrist);
  const distance=relative.dot(axis);
  if(distance<-.09||distance>.085||relative.addScaledVector(axis,-distance).lengthSq()>.115**2)continue;
  near.push({point:sample.clone(),distance});
  end=Math.max(end,distance);
 }
 // Only align full-length cuffs. Preserve a sleeve that ends above the wrist.
 if(near.length<12||end<-.041||end>.065)return null;
 const bounds=new Box3();
 for(const {point,distance} of near)if(distance>=end-.026)bounds.expandByPoint(point);
 if(bounds.isEmpty()||bounds.getSize(new Vector3()).length()<.028)return null;
 const center=bounds.getCenter(new Vector3());
 return center.distanceTo(wrist)<.05?center:null;
}

export function authoredLimb(room,mesh,worldInverse,side,target,kind){
 const source=skinReference(room,mesh,worldInverse);
 if(!source?.influence)return null;
 const {position:vertices}=mesh.geometry.attributes;
 const {skeleton,position,influence}=source;
 const upperLength=target[0].distanceTo(target[1]),lowerLength=target[1].distanceTo(target[2]);
 const length=upperLength+lowerLength;
 const chains=LIMB_JOINTS[kind];
 function validatedChain(joints){
  if(joints.some(bone=>!bone)||!descendantOf(joints[1],joints[0])||!descendantOf(joints[2],joints[1]))return null;
  const points=joints.map(position);
  if(points.some(point=>!point))return null;
  const shoulderError=points[0].distanceTo(target[0]);
  if(shoulderError>length*.45)return null;
  for(const [i,expected] of [upperLength,lowerLength].entries()){
   const measured=points[i].distanceTo(points[i+1]);
   if(measured<expected*.45||measured>expected*1.72)return null;
  }
  return {joints,points,shoulderError};
 }
 const named=validatedChain(chains.map(aliases=>skeleton.bones.find(bone=>matchesJoint(bone.name,side,aliases))));
 const plan=named||['left','right'].map(candidate=>validatedChain(chains.map(aliases=>foreignJoint(skeleton.bones,candidate,aliases))))
  .filter(Boolean).sort((a,b)=>a.shoulderError-b.shoulderError)[0];
 if(!plan)return null;
 const {joints,points}=plan;
 const limbBones=new Set(skeleton.bones.map((bone,index)=>descendantOf(bone,joints[0])?index:-1));
 limbBones.delete(-1);
 const weight=(_mesh,index)=>MathUtils.smoothstep(influence(index,limbBones),.07,.50);
 // Confirm this mesh actually covers the limb. A shared character skeleton
 // can also be attached to a hat, bag or torso-only garment.
 const point=new Vector3();
 let weightedSamples=0,hasInfluence=false;
 for(let i=0;i<vertices.count&&weightedSamples<3;i++){
  const influence=weight(mesh,i);
  if(!Number.isFinite(influence))return null;
  hasInfluence||=influence>0;
  if(influence>.65)weightedSamples++;
 }
 if(!hasInfluence)return {needsFit:false};
 if(weightedSamples<3)return null;
 const cuff=kind==='arm'?authoredCuff(mesh,vertices,worldInverse.clone().multiply(mesh.matrixWorld),points,weight):null;
 if(cuff)points[2]=cuff;
 const closest=new Line3(target[0],target[1]).closestPointToPoint(points[1],true,point);
 const error=Math.max(closest.distanceTo(points[1]),points[2].distanceTo(target[2]));
 const tolerance=cuff ? .012 : kind==='leg' ? Math.min(length*.10,.022) : length*.10;
 return {points,goal:target,weight,radius:Math.min(.14,length*.23),needsFit:error>tolerance};
}

// Imported GTA-compatible weights use exact joint names. The geometric
// fitter can read aliases from other rigs without treating their weights
// as interchangeable with the target skeleton.
export function compatibleSourceSkin(room,mesh){
 if(!mesh.isSkinnedMesh)return null;
 const skeleton=room.originalBindings?.get(mesh)?.skeleton||mesh.skeleton;
 const {skinIndex,skinWeight,position}=mesh.geometry.attributes;
 if(!skeleton||!skinIndex||!skinWeight||skinIndex.itemSize!==4||skinWeight.itemSize!==4||
    skinIndex.count!==position.count||skinWeight.count!==position.count)return null;
 const targetNames=new Map(room.bones.map(bone=>[bone.name.toLowerCase(),bone.name]));
 const names=skeleton.bones.map(bone=>targetNames.get(bone.name.split(':').at(-1).toLowerCase())||'');
 if(names.filter(name=>/^SKEL_/.test(name)).length<4)return null;
 for(let i=0;i<position.count;i++){
  let sum=0;
  for(let j=0;j<4;j++){
   const weight=skinWeight.getComponent(i,j);
   if(!Number.isFinite(weight)||weight<0||weight>1)return null;
   if(weight===0)continue;
   const name=names[skinIndex.getComponent(i,j)];
   if(!name)return null;
   sum+=weight;
  }
  if(Math.abs(sum-1)>.035)return null;
 }
 return {names,skinIndex,skinWeight};
}
