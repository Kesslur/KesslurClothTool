import * as T from 'three';
import {fitPantsWithBoots} from './pant_fit.js';
import {limbFromOpening, limbOpenings} from './limb_openings.js';
import {authoredLimb,bindJointPosition} from './limb_skeleton.js';
import {roundedLimbEnds} from './limb_paths.js';

const regionDefinitions=[
 ['Whole limbs',[
  ['Arm',['Clavicle','UpperArm','Forearm','Hand']],
  ['Leg',['Thigh','Calf','Foot']],
  ['Foot',['Foot','Toe0']],
 ]],
 ['Arms',[
  ['Shoulder',['Clavicle','UpperArm'],'Arm'],
  ['Upper arm',['UpperArm','Forearm'],'Arm'],
  ['Forearm',['Forearm','Hand'],'Arm'],
  ['Wrist and hand',['Hand'],'Arm'],
 ]],
 ['Hands and fingers',[
  ['Palm',['Hand','Finger20'],'WristAndHand'],
  ...['Thumb','Index finger','Middle finger','Ring finger','Pinky finger'].map((part,index)=>[
   part,[0,1,2].map(joint=>'Finger'+index+joint),'WristAndHand',
  ]),
 ]],
 ['Legs',[
  ['Thigh',['Thigh','Calf'],'Leg'],
  ['Calf and ankle',['Calf','Foot'],'Leg'],
 ]],
];

export const limbRegionGroups=regionDefinitions.map(([label,definitions])=>({
 label,
 options:['left','right'].flatMap(side=>definitions.map(([part,joints,parent])=>{
  const prefix=side==='left'?'L_':'R_';
  const suffix=part[0].toUpperCase()+part.slice(1).replace(/ ([a-z])/g,(_,letter)=>letter.toUpperCase());
  return {
   key:side+suffix,label:side[0].toUpperCase()+side.slice(1)+' '+part.toLowerCase(),
   names:joints.map(joint=>prefix+joint),parent:parent?side+parent:null,
  };
 })),
}));
export const limbRegions=Object.fromEntries(limbRegionGroups.flatMap(group=>group.options.map(region=>[region.key,region])));

export function limbHandlePosition(room,key){
 const {names,parent}=limbRegions[key];
 const joints=names.map(name=>room.boneMap?.['SKEL_'+name]).filter(Boolean);
 if(!joints.length)return null;
 if(names[0].includes('_Finger'))return room.world.worldToLocal(joints[Math.floor(joints.length/2)].getWorldPosition(new T.Vector3()));
 const point=(parent?joints[0]:joints[Math.max(0,joints.length-2)]).getWorldPosition(new T.Vector3());
 if(parent&&joints.length>1)point.lerp(joints[1].getWorldPosition(new T.Vector3()),.5);
 return room.world.worldToLocal(point);
}

export function automaticAttachmentBone(room,item){
 const component=item.component||item.slot;
 const side=/(?:^|[ _-])(?:right|r)(?=[ _.-]|$)/i.test(item.name)?'R':'L';
 const candidates=(['head','hair','berd','p_head','p_eyes','p_ears'].includes(component)||/helmet|goggles|mask/i.test(item.name))
  ?['SKEL_Head']:component==='feet'||/boot|shoe/i.test(item.name)
  ?['SKEL_'+side+'_Foot']:['lowr','legs'].includes(component)||/belt/i.test(item.name)
  ?['SKEL_Pelvis']:component==='p_lwrist'||component==='p_rwrist'
  ?['SKEL_'+(component==='p_lwrist'?'L':'R')+'_Hand']:['SKEL_Spine2','SKEL_Spine1'];
 return candidates.find(name=>room.boneMap?.[name])||room.bones.find(bone=>bone.name)?.name||'';
}

export function prepareLimbFit(room,group){
 room.world.updateWorldMatrix(true,true);
 const worldInverse=room.world.matrixWorld.clone().invert(),bonePositions=new Map();
 for(const name of new Set(Object.values(limbRegions).flatMap(region=>region.names))){
  const bone=room.boneMap?.['SKEL_'+name];
  if(bone)bonePositions.set(name,bone.getWorldPosition(new T.Vector3()).applyMatrix4(worldInverse));
 }
 const regions=Object.values(limbRegions).flatMap(region=>{
  const joints=region.names.map(name=>bonePositions.get(name)).filter(Boolean);
  return joints.length<(region.parent?1:2)?[]:[{...region,joints,radius:region.key.endsWith('Leg')?.23:.18}];
 });
 const whole=[],children=new Map(),boneMasks=new Map(),regionIndices=new Map(regions.map(({key},index)=>[key,index]));
 regions.forEach(({key,parent,names},index)=>{
  if(parent){
   if(!children.has(parent))children.set(parent,[]);
   children.get(parent).push(index);
  }else whole.push(index);
  const finger=names[0].includes('_Finger');
  const bones=parent&&!finger?names.slice(0,1):key.endsWith('Leg')?names.slice(0,-1):names;
  for(const bone of bones){
   if(!bonePositions.has(bone))continue;
   if(!boneMasks.has(bone))boneMasks.set(bone,[]);
   const masks=boneMasks.get(bone);
   for(let part=index;part!==undefined;part=regionIndices.get(regions[part].parent)){
    if(!masks.includes(part))masks.push(part);
   }
  }
 });
 const meshes=[];
 group.traverse(mesh=>{
  if(!mesh.isMesh)return;
  const geometry=mesh.geometry,position=geometry.attributes.position;
  const baseline=position.array.slice(),toWorld=worldInverse.clone().multiply(mesh.matrixWorld);
  const toMesh=new T.Matrix3().setFromMatrix4(toWorld).invert();
  const index=geometry.attributes.skinIndex,weight=geometry.attributes.skinWeight;
  const masks=regions.map(()=>new Float32Array(position.count));
  const point=new T.Vector3(),nearest=new T.Vector3();
  const segments=regions.map(({key,joints})=>joints.length===1?[new T.Line3(joints[0],joints[0])]:joints.slice(1).map((end,i)=>{
   const start=joints[i];
   const target=key.endsWith('Leg')&&i===joints.length-2?start.clone().lerp(end,.8):end;
   return new T.Line3(start,target);
  }));
  // A wrist/hand region includes the fingers for positioning and spatial masks.
  for(const [key,parts] of children){
   if(!key.endsWith('WristAndHand'))continue;
   const hand=regionIndices.get(key);
   if(hand===undefined)continue;
   const handSegments=parts.flatMap(part=>segments[part]);
   segments[hand].push(...handSegments);
   const arm=regionIndices.get(regions[hand].parent);
   if(arm!==undefined)segments[arm].push(...handSegments);
  }
  const distanceToRegion=region=>{
   let distance=Infinity;
   for(const line of segments[region]){
    if(line.start.equals(line.end))nearest.copy(line.start);
    else line.closestPointToPoint(point,true,nearest);
    distance=Math.min(distance,nearest.distanceToSquared(point));
   }
   return distance;
  };
  function applySpatialMask(vertex,region,influence){
   masks[region][vertex]=influence;
   const {key}=regions[region],parts=children.get(key);
   if(!parts||!influence)return;
   const blend=key.endsWith('WristAndHand')?.012:.075;
   const distances=parts.map(part=>Math.sqrt(distanceToRegion(part)));
   const closestPart=Math.min(...distances);
   const shares=distances.map(distance=>1-T.MathUtils.smoothstep(distance-closestPart,0,blend));
   const total=shares.reduce((sum,share)=>sum+share,0);
   parts.forEach((part,index)=>applySpatialMask(vertex,part,influence*shares[index]/total));
  }
  for(let vertex=0;vertex<position.count;vertex++){
   if(index&&weight&&mesh.skeleton){
    for(let influence=0;influence<4;influence++){
     const bone=mesh.skeleton.bones[index.getComponent(vertex,influence)]?.name;
     if(!bone)continue;
     for(const region of boneMasks.get(bone.replace(/^SKEL_/i,''))||[]){
      masks[region][vertex]+=weight.getComponent(vertex,influence);
     }
    }
    continue;
   }
   point.fromBufferAttribute(position,vertex).applyMatrix4(toWorld);
   let closest=-1,best=Infinity;
   for(const region of whole){
    const distance=distanceToRegion(region);
    if(distance<best){best=distance;closest=region;}
   }
   if(closest!==-1){
    const {joints,radius}=regions[closest],root=joints[0];
    const rootFade=regions[closest].key.endsWith('Foot')?1:T.MathUtils.smoothstep(point.distanceTo(root),.035,.16);
    const influence=(1-T.MathUtils.smoothstep(Math.sqrt(best),radius*.45,radius))*rootFade;
    applySpatialMask(vertex,closest,influence);
   }
  }
  meshes.push({mesh,baseline,normals:geometry.attributes.normal?.array.slice(),toMesh,masks});
 });
 return {regions,meshes};
}

export function restoreLimbNormals(prepared){
 for(const {mesh,normals} of prepared.meshes){
  const attribute=mesh.geometry.attributes.normal;
  if(attribute&&normals){attribute.array.set(normals);attribute.needsUpdate=true;}
 }
}

export function limbFitPositions(prepared,offsets,alignments=[]){
 return prepared.meshes.map(({baseline,toMesh,masks},meshIndex)=>{
  const positions=Array.from(baseline);
  for(const [index,{key}] of prepared.regions.entries()){
   const offset=offsets[key];
   if(!offset?.some(Boolean))continue;
   const direction=new T.Vector3().fromArray(offset).applyMatrix3(toMesh),mask=masks[index];
   for(let vertex=0;vertex<mask.length;vertex++){
    positions[vertex*3]+=direction.x*mask[vertex];
    positions[vertex*3+1]+=direction.y*mask[vertex];
    positions[vertex*3+2]+=direction.z*mask[vertex];
   }
  }
  for(const alignment of alignments){
   const changes=alignment[meshIndex];
   for(let i=0;i<changes.length;i+=4){
    const at=changes[i];
    for(let axis=0;axis<3;axis++)positions[at+axis]+=changes[i+axis+1];
   }
  }
  return positions;
 });
}

export function pickSleevePoint(room,group,clientX,clientY){
 const rect=room.renderer.domElement.getBoundingClientRect();
 const pointer=new T.Vector2((clientX-rect.left)/rect.width*2-1,1-(clientY-rect.top)/rect.height*2);
 const ray=new T.Raycaster();
 room.world.updateWorldMatrix(true,true);
 ray.setFromCamera(pointer,room.camera);
 const hit=ray.intersectObject(group,true).find(({object})=>object.isMesh&&object.visible);
 return hit?room.world.worldToLocal(hit.point):null;
}

function limbJoints(room,side,kind='arm'){
 const prefix=side==='left'?'SKEL_L_':'SKEL_R_';
 const joints=kind==='leg'?['Thigh','Calf','Foot']:['UpperArm','Forearm','Hand'];
 return joints.map(name=>room.boneMap?.[prefix+name]);
}

// The weight transfer samples the GTA bind mesh, even if the viewport is playing a clip.
function bindLimbTarget(room,side,bindToRoom,kind){
 return limbJoints(room,side,kind).map(joint=>bindJointPosition(room,joint,bindToRoom));
}

function forwardSleeveLandmarks(samples,target){
 const [shoulder,elbow,wrist]=target;
 const length=shoulder.distanceTo(elbow)+elbow.distanceTo(wrist);
 if(shoulder.distanceTo(elbow)<.035||elbow.distanceTo(wrist)<.035)return null;
 const side=Math.sign(shoulder.x);
 const band=samples.filter(p=>side*p.x>Math.abs(shoulder.x)*.72&&
  Math.abs(p.x-shoulder.x)<length*.55&&Math.abs(p.y-shoulder.y)<length*.46&&
  p.z<shoulder.z+length*.16&&p.z>shoulder.z-length*1.55).sort((a,b)=>b.z-a.z);
 if(band.length<24)return null;
 const near=Math.min(band[Math.floor(band.length*.035)].z,shoulder.z);
 const far=band[Math.floor(band.length*.96)].z;
 const depth=near-far;
 if(depth<length*.58||far>shoulder.z-length*.65)return null;
 const centers=[0,.50,.96].map(t=>{
  const section=band.filter(p=>Math.abs(p.z-(near-depth*t))<=depth*.10);
  if(section.length<5)return null;
  const center=section.reduce((sum,p)=>sum.add(p),new T.Vector3()).divideScalar(section.length);
  // A sleeve forms a narrow cross section at each depth, even when its cuff is wide.
  const spread=section.reduce((sum,p)=>sum+(p.x-center.x)**2+(p.y-center.y)**2,0)/section.length;
  return spread<(length*.23)**2?center:null;
 });
 if(centers.some(point=>!point)||centers[0].distanceTo(shoulder)>length*.43)return null;
 return centers;
}

export function fitLimbsForRig(room,meshes,bindToRoom,kind='arm',sourceToRoom=null){
 if(!meshes.length)return null;
 const sides=['left','right'];
 const targets=sides.map(side=>bindLimbTarget(room,side,bindToRoom,kind));
 if(targets.some(target=>!target||target.some(point=>!point)))return null;
 const worldInverse=sourceToRoom||room.world.matrixWorld.clone().invert();
 if(kind==='leg'&&meshes.every(mesh=>!mesh.isSkinnedMesh)){
  const feet=targets.map((target,index)=>[...target,
   bindJointPosition(room,room.boneMap?.[index===0?'SKEL_L_Toe0':'SKEL_R_Toe0'],bindToRoom)]);
  const closed=fitPantsWithBoots(meshes,worldInverse,feet);
  if(closed)return sides.map((side,index)=>({side,changes:closed[index],integratedFootwear:true}));
 }
 const shoulders=targets.map(target=>target[0]);
 const authored=targets.map((target,index)=>meshes.map(mesh=>authoredLimb(room,mesh,worldInverse,sides[index],target,kind)));
 const needsGeometry=authored.map(parts=>parts.some(part=>!part));
 const reach=Math.max(...targets.map(([a,b,c])=>a.distanceTo(b)+b.distanceTo(c)));
 const range=[Math.min(...targets.map(target=>target[2].y))-.25,Math.max(...shoulders.map(p=>p.y))+reach*1.17];
 const boundaries=needsGeometry.some(Boolean)?limbOpenings(meshes,worldInverse,range):null;
 const proposed=targets.map((target,index)=>needsGeometry[index]?limbFromOpening(boundaries.open,target,shoulders[1-index],kind):null);
 const missing=index=>needsGeometry[index]&&!proposed[index];
 if(targets.some((_target,index)=>missing(index))){
  const additional=[...boundaries.open,...boundaries.findCaps()];
  for(const [index,target] of targets.entries()){
   if(missing(index))proposed[index]=limbFromOpening(additional,target,shoulders[1-index],kind);
  }
  for(const [index,target] of targets.entries()){
   if(!missing(index))continue;
   const rounded=roundedLimbEnds(boundaries.parts,target,shoulders[1-index],kind);
   if(rounded.length)proposed[index]=limbFromOpening([...rounded,...additional],target,shoulders[1-index],kind);
  }
 }
 if(proposed.every(Boolean)&&proposed[0].points[2].distanceTo(proposed[1].points[2])<Math.min(...proposed.map(fit=>fit.radius))){
  const scoreDifference=proposed[0].score-proposed[1].score;
  if(Math.abs(scoreDifference)<.10)proposed.fill(null);
  else proposed[scoreDifference>0?1:0]=null;
 }
 const byShape=kind==='arm'&&targets.some((_target,index)=>missing(index))?forwardSleevesByShape(meshes,worldInverse,targets):[null,null];
 // Closed sleeves have no cuff boundary. Require agreement on both sides when
 // the only evidence is a forward projection.
 const bilateral=byShape.every(Boolean);
 const fits=[];
 for(const [index,side] of sides.entries()){
  const fit=proposed[index];
  const points=fit?.points||(bilateral?byShape[index]:null);
  const target=targets[index];
  const fallback=points&&(!fit||fit.needsFit);
  const plans=authored[index].map(plan=>{
   if(plan)return plan.needsFit?plan:null;
   if(!fallback)return null;
   return fit||{points,goal:target};
  });
  const changes=meshes.map((mesh,index)=>{
   const plan=plans[index];
   if(!plan)return new Float32Array();
   const prepared={meshes:[{mesh}],worldInverse};
   return alignSleeve(room,prepared,side,plan.points,plan.goal,plan)[0];
  });
  if(changes.some(mesh=>mesh.length))fits.push({side,changes,plans});
 }
 if(fits.length===2)separateLimbChanges(fits,meshes,worldInverse);
 const active=fits.filter(fit=>fit.changes.some(mesh=>mesh.length)).map(({side,changes})=>({side,changes}));
 return active.length?active:null;
}

function separateLimbChanges(fits,meshes,worldInverse){
 const [left,right]=fits;
 const point=new T.Vector3(),closest=new T.Vector3();
 for(const [meshIndex,mesh] of meshes.entries()){
  const a=left.changes[meshIndex],b=right.changes[meshIndex];
  if(!a.length||!b.length)continue;
  const plans=fits.map(fit=>fit.plans[meshIndex]);
  const lines=plans.map(({points})=>[new T.Line3(points[0],points[1]),new T.Line3(points[1],points[2])]);
  const position=mesh.geometry.attributes.position;
  const toRoom=worldInverse.clone().multiply(mesh.matrixWorld);
  const discard=[new Set(),new Set()];
  let i=0,j=0;
  // Each sparse list is in source vertex order. When crossing sleeves share
  // a spatial neighbourhood, apply only the best supported deformation.
  while(i<a.length&&j<b.length){
   if(a[i]<b[j]){i+=4;continue;}
   if(a[i]>b[j]){j+=4;continue;}
   const vertex=a[i]/3;
   const bindings=plans.map(plan=>plan.weight?.(mesh,vertex)||0);
   let keep;
   if(Math.abs(bindings[0]-bindings[1])>.12)keep=bindings[0]>bindings[1]?0:1;
   else{
    point.fromBufferAttribute(position,vertex).applyMatrix4(toRoom);
    const distances=lines.map(limb=>Math.min(...limb.map(line=>line.closestPointToPoint(point,true,closest).distanceToSquared(point))));
    keep=distances[0]<=distances[1]?0:1;
   }
   if(keep===0)discard[1].add(j);
   else discard[0].add(i);
   i+=4;j+=4;
  }
  for(const [index,fit] of fits.entries()){
   if(discard[index].size)fit.changes[meshIndex]=fit.changes[meshIndex].filter((_value,i)=>!discard[index].has(i-i%4));
  }
 }
}

function forwardSleevesByShape(meshes,worldInverse,targets){
 const samples=[];
 for(const mesh of meshes){
  const positions=mesh.geometry.attributes.position;
  const toRoom=worldInverse.clone().multiply(mesh.matrixWorld);
  const stride=Math.max(1,Math.ceil(positions.count/12000));
  for(let i=0;i<positions.count;i+=stride)samples.push(new T.Vector3().fromBufferAttribute(positions,i).applyMatrix4(toRoom));
 }
 return targets.map(target=>forwardSleeveLandmarks(samples,target));
}

export function alignSleeve(room,prepared,side,points,target=null,opening=null){
 const guided=!target;
 if(guided)room.world.updateWorldMatrix(true,true);
 if(!target){
  const joints=limbJoints(room,side);
  if(joints.some(joint=>!joint))throw Error('The character needs shoulder, elbow and hand bones for sleeve alignment.');
  target=joints.map(joint=>room.world.worldToLocal(joint.getWorldPosition(new T.Vector3())));
 }
 const segments=points.slice(0,2).map((start,index)=>{
  const end=points[index+1],source=new T.Line3(start,end);
  const direction=source.delta(new T.Vector3());
  const goal=new T.Line3(target[index],target[index+1]);
  if(direction.length()<.035||goal.distance()<.035)throw Error('Pick distinct shoulder, elbow and cuff points in that order.');
  const rotation=new T.Quaternion().setFromUnitVectors(direction.normalize(),goal.delta(new T.Vector3()).normalize());
  return {source,goal,rotation};
 });
 const lengths=segments.map(part=>part.source.distance()),length=lengths[0]+lengths[1];
 const radius=T.MathUtils.clamp(opening?.radius?Math.max(opening.radius*1.6,length*.20):length*.27,.085,.21);
 const limits=opening?.widths?.map(width=>width>opening.radius*1.58?T.MathUtils.clamp(width*1.46,radius,.21):radius)||[radius,radius];
 const worldInverse=prepared.worldInverse||room.world.matrixWorld.clone().invert();
 const original=new T.Vector3(),point=new T.Vector3(),offset=new T.Vector3();
 const nearest=[new T.Vector3(),new T.Vector3()],goals=[new T.Vector3(),new T.Vector3()];
 const center=new T.Vector3(),desired=new T.Vector3(),rotation=new T.Quaternion();
 const distances=[0,0],amounts=[0,0];
 const origin=new T.Vector3(),x=new T.Vector3(),y=new T.Vector3(),z=new T.Vector3(),skin=new T.Matrix3();
 const deltas=prepared.meshes.map(({mesh})=>{
  const changes=[];
  const positions=mesh.geometry.attributes.position;
  const toWorld=worldInverse.clone().multiply(mesh.matrixWorld);
  const toMesh=new T.Matrix3().setFromMatrix4(toWorld).invert();
  for(let index=0;index<positions.count;index++){
   const membership=opening?.weight?opening.weight(mesh,index):opening?.contains&&!opening.contains(mesh,index)?0:1;
   if(!membership)continue;
   if(guided)mesh.getVertexPosition(index,original);
   else original.fromBufferAttribute(positions,index);
   point.copy(original).applyMatrix4(toWorld);
   segments.forEach(({source,goal},part)=>{
    const amount=source.closestPointToPointParameter(point,true);
    amounts[part]=amount;
    source.at(amount,nearest[part]);
    distances[part]=point.distanceTo(nearest[part]);
    goal.at(amount,goals[part]);
   });
   const distance=Math.min(...distances);
   const bend=T.MathUtils.smoothstep(distances[0]-distances[1],-.055,.055);
   const localRadius=T.MathUtils.lerp(limits[0],limits[1],bend);
   if(distance>=localRadius)continue;
   const shoulder=T.MathUtils.smoothstep(amounts[0],.07,.34);
   // Surface picks sit on one side of the sleeve. Include the full cuff and
   // forearm, with a tighter influence near the torso.
   const core=T.MathUtils.lerp(.42,.78,Math.max(bend,T.MathUtils.smoothstep(amounts[0],.35,1)));
   let strength=membership*(1-T.MathUtils.smoothstep(distance,localRadius*core,localRadius))*T.MathUtils.lerp(shoulder,1,bend);
   if(strength<.001)continue;
   const surfaceDistance=opening?.surfaceDistance?.(mesh,index);
   if(surfaceDistance!=null){
    const projected=T.MathUtils.lerp(lengths[0]*(1-amounts[0])+lengths[1],lengths[1]*(1-amounts[1]),bend);
    const radius=opening.radius;
    // A nearby chest panel can be much further from the cuff along the
    // fabric. Reject that shortcut without pinching the sleeve at the bend.
    strength*=1-T.MathUtils.smoothstep(surfaceDistance-projected,Math.max(.04,radius*.95),Math.max(.095,radius*1.95));
    if(opening.torso){
     const {center,width}=opening.torso;
     const across=1-T.MathUtils.smoothstep(Math.abs(point.x-center.x),width*.25,width*.49);
     const depth=1-T.MathUtils.smoothstep(Math.abs(point.z-center.z),width*.43,width*.65);
     const proximal=T.MathUtils.smoothstep(surfaceDistance,length*.61,length*.90);
     strength*=1-across*depth*proximal;
    }
   }
   if(strength<.001)continue;
   center.copy(nearest[0]).lerp(nearest[1],bend);
   desired.copy(goals[0]).lerp(goals[1],bend);
   rotation.copy(segments[0].rotation).slerp(segments[1].rotation,bend);
   // Blend rotations around the elbow to keep the cross section from collapsing.
   offset.copy(point).sub(center).applyQuaternion(rotation).add(desired).sub(point).multiplyScalar(strength).applyMatrix3(toMesh);
   if(guided&&mesh.isSkinnedMesh){
    mesh.applyBoneTransform(index,origin.set(0,0,0));
    mesh.applyBoneTransform(index,x.set(1,0,0)).sub(origin);
    mesh.applyBoneTransform(index,y.set(0,1,0)).sub(origin);
    mesh.applyBoneTransform(index,z.set(0,0,1)).sub(origin);
    skin.set(x.x,y.x,z.x,x.y,y.y,z.y,x.z,y.z,z.z);
    if(Math.abs(skin.determinant())<.0001)continue;
    offset.applyMatrix3(skin.invert());
   }
   changes.push(index*3,offset.x,offset.y,offset.z);
  }
  return Float32Array.from(changes);
 });
 if(guided&&!deltas.some(changes=>changes.length))throw Error('No sleeve vertices were found near the selected points.');
 return deltas;
}
