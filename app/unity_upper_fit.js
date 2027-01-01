import {MathUtils, Matrix4, Quaternion, Vector3} from 'three';
import {bindJointPosition} from './limb_skeleton.js';
import {coversUpperTorso} from './upper_coverage.js';

const bodyNames={
 pelvis:'SKEL_Pelvis',spine1:'SKEL_Spine0',spine2:'SKEL_Spine1',spine3:'SKEL_Spine2',
 neck:'SKEL_Neck_1',head:'SKEL_Head',
};
const armNames={collarbone:'Clavicle',upperarm:'UpperArm',forearm1:'Forearm',forearm2:'Forearm',forearm3:'Forearm',palm:'Hand'};
const sides=['l','r'];

function sourceKey(name){
 return name.trim().replace(/^base\s*human/i,'').replace(/[ _]/g,'').toLowerCase();
}

function targetName(key){
 if(bodyNames[key])return bodyNames[key];
 const prefix='SKEL_'+key[0]?.toUpperCase()+'_',joint=key.slice(1);
 if(!sides.includes(key[0]))return null;
 if(armNames[joint])return prefix+armNames[joint];
 if(/^thigh[12]?$/.test(joint))return prefix+'Thigh';
 const digit=/^digit([1-5])([1-3])$/.exec(joint);
 return digit?prefix+'Finger'+(Number(digit[1])-1)+(Number(digit[2])-1):null;
}

function direction(from,to){return to.clone().sub(from);}

function palmBasis(wrist,index,middle,pinky){
 const forward=direction(wrist,middle).normalize(),across=direction(index,pinky);
 across.addScaledVector(forward,-across.dot(forward)).normalize();
 return new Matrix4().makeBasis(across,new Vector3().crossVectors(forward,across).normalize(),forward);
}

function segment(from,to,goal,end,carry=null){
 const axis=direction(from,to),target=direction(goal,end);
 const length=axis.length(),ratio=target.length()/length;
 if(length<.009||!Number.isFinite(ratio)||ratio<.48||ratio>1.78)return null;
 axis.divideScalar(length);
 const turned=carry?axis.clone().applyQuaternion(carry):axis;
 const rotation=new Quaternion().setFromUnitVectors(turned,target.normalize());
 if(carry)rotation.multiply(carry);
 const amount=MathUtils.clamp(ratio,.68,1.45)-1;
 const {x,y,z}=axis;
 const stretch=new Matrix4().set(1+amount*x*x,amount*x*y,amount*x*z,0,
  amount*y*x,1+amount*y*y,amount*y*z,0,amount*z*x,amount*z*y,1+amount*z*z,0,0,0,0,1);
 return atPivot(from,goal,new Matrix4().makeRotationFromQuaternion(rotation).multiply(stretch));
}

function atPivot(from,to,matrix){
 return matrix.setPosition(to.clone().sub(from.clone().applyMatrix4(matrix)));
}

function armFit(side,joints,target,bentForward){
 const read=key=>joints.get(side+key),goal=key=>target.get(side+key);
 const chain=['upperarm','forearm1','palm'];
 const [shoulder,elbow,wrist]=chain.map(read),[targetShoulder,targetElbow,targetWrist]=chain.map(goal);
 if(!shoulder||!elbow||!wrist||!targetShoulder||!targetElbow||!targetWrist||
  shoulder.distanceTo(targetShoulder)>.22||Math.abs(wrist.x-shoulder.x)+Math.abs(wrist.z-shoulder.z)<.23)return null;
 const palmKeys=['digit21','digit31','digit51'];
 const sourcePalm=palmKeys.map(read),targetPalm=palmKeys.map(goal);
 if(sourcePalm.some(point=>!point)||targetPalm.some(point=>!point))return null;
 const sourceBasis=palmBasis(wrist,...sourcePalm),targetBasis=palmBasis(targetWrist,...targetPalm);
 if(sourceBasis.determinant()<.95||targetBasis.determinant()<.95)return null;
 const palmRotation=new Quaternion().setFromRotationMatrix(targetBasis.multiply(sourceBasis.invert()));
 const upperFit=segment(shoulder,elbow,targetShoulder,targetElbow);
 const forearmFit=segment(elbow,wrist,targetElbow,targetWrist,bentForward?palmRotation:null);
 if(!upperFit||!forearmFit)return null;
 const palmFit=atPivot(wrist,targetWrist,new Matrix4().makeRotationFromQuaternion(palmRotation));
 const transforms=new Map([['upperarm',upperFit],['forearm1',forearmFit],['forearm2',forearmFit],['forearm3',forearmFit],['palm',palmFit]]);
 for(let digit=1;digit<=5;digit++){
  const keys=[1,2,3].map(part=>'digit'+digit+part);
  const source=keys.map(read),destination=keys.map(goal);
  if(source.some(point=>!point)||destination.some(point=>!point))return null;
  for(let part=0;part<3;part++){
   const from=source[part],to=destination[part];
   const tip=source[part+1]||from.clone().add(direction(source[1],source[2]));
   const end=destination[part+1]||to.clone().add(direction(destination[1],destination[2]));
   // Continue the last finger segment along its own direction. The thumb and
   // little finger need separate pivots to avoid pulling the bracelet or cuff.
   transforms.set(keys[part],segment(from,tip,to,end,palmRotation)||
    atPivot(from,to,new Matrix4().makeRotationFromQuaternion(palmRotation)));
  }
 }
 return transforms;
}

export function fitAuthoredUnityUpper(room,meshes,sourceToRoom,bindToRoom,reference,fitPlacement){
 const {bones,joints,weights}=reference;
 if(!bones?.length||!joints?.length||joints.length!==weights?.length||
  meshes.some(mesh=>mesh.geometry.attributes.position.count*4!==joints.length))return null;
 const keys=bones.map(bone=>sourceKey(bone.name));
 const sourceMatrix=sourceToRoom.clone().multiply(meshes[0].matrixWorld);
 if(meshes.some(mesh=>!mesh.matrixWorld.equals(meshes[0].matrixWorld)))return null;
 const source=new Map(bones.map((bone,index)=>[keys[index],new Vector3().fromArray(bone.position).applyMatrix4(sourceMatrix)]));
 const target=new Map();
 for(const key of keys){
  const name=targetName(key);
  if(!name)continue;
  const point=bindJointPosition(room,room.boneMap[name],bindToRoom);
  if(point)target.set(key,point);
 }
 const pelvis=source.get('pelvis'),hips=target.get('pelvis');
 const shoulders=sides.map(side=>source.get(side+'upperarm'));
 const goalShoulders=sides.map(side=>target.get(side+'upperarm'));
 if(!pelvis||!hips||shoulders.some(point=>!point)||goalShoulders.some(point=>!point))return null;
 const sourceMid=shoulders[0].clone().lerp(shoulders[1],.5),targetMid=goalShoulders[0].clone().lerp(goalShoulders[1],.5);
 if(shoulders[0].x>=shoulders[1].x||goalShoulders[0].x>=goalShoulders[1].x||
  sourceMid.y-pelvis.y<.25||sourceMid.y-pelvis.y>.75)return null;
 const vertical=(targetMid.y-hips.y)/(sourceMid.y-pelvis.y);
 const body=fitPlacement&&vertical>.80&&vertical<1.20&&Math.abs(hips.y-pelvis.y)<.16?
  new Matrix4().makeScale(1,vertical,1).setPosition(MathUtils.clamp(targetMid.x-sourceMid.x,-.06,.06),hips.y-pelvis.y*vertical,0):
  new Matrix4();
 const bentForward=sides.some(side=>Math.abs(source.get(side+'palm')?.z-source.get(side+'upperarm')?.z)>.25);
 const arms=sides.map(side=>armFit(side,source,target,bentForward));
 if(arms.some(arm=>!arm))return null;
 const names=[],transforms=[];
 for(const [index,key] of keys.entries()){
  let joint=index;
  while(joint>=0&&!target.has(keys[joint]))joint=bones[joint].parent;
  if(joint<0)joint=keys.indexOf('pelvis');
  const mapped=keys[joint];
  names.push(targetName(mapped));
  transforms.push(arms[sides.indexOf(mapped[0])]?.get(mapped.slice(1))||body);
 }
 const used=new Uint32Array(bones.length);
 for(let index=0;index<weights.length;index++)if(weights[index]>.20)used[joints[index]]++;
 const bothHands=sides.every(side=>[1,2,3,4,5].every(digit=>used[keys.indexOf(side+'digit'+digit+'3')]>=3));
 const replacesUpper=bothHands&&coversUpperTorso(meshes,sourceToRoom,pelvis,sourceMid);
 const inverse=sourceMatrix.clone().invert(),point=new Vector3(),total=new Vector3(),sample=new Vector3();
 const changes=meshes.map(mesh=>{
  const positions=mesh.geometry.attributes.position,deltas=[];
  for(let vertex=0;vertex<positions.count;vertex++){
   point.fromBufferAttribute(positions,vertex).applyMatrix4(sourceMatrix);
   total.set(0,0,0);
   for(let offset=vertex*4;offset<vertex*4+4;offset++){
    if(weights[offset]>0)total.addScaledVector(sample.copy(point).applyMatrix4(transforms[joints[offset]]),weights[offset]);
   }
   total.applyMatrix4(inverse).sub(sample.fromBufferAttribute(positions,vertex));
   if(total.lengthSq()>1e-10)deltas.push(vertex*3,total.x,total.y,total.z);
  }
  return Float32Array.from(deltas);
 });
 return {changes,replacesUpper,skin:{names,skinIndex:{getComponent:(i,j)=>joints[i*4+j]},skinWeight:{getComponent:(i,j)=>weights[i*4+j]}}};
}

export function unityRigRecords(assets,asset){
 const path=asset?.sourcePath?.replaceAll('\\','/');
 const bundlePath=path?.slice(0,path.lastIndexOf('/'));
 if(!bundlePath||!/\.bundle$/i.test(bundlePath))return null;
 const source=assets.find(row=>row.sourcePath?.replaceAll('\\','/')===bundlePath&&
  (row.resourceName||null)===(asset.resourceName||null));
 if(!source)return null;
 const avatars=assets.filter(row=>/^skeleton\.bundle$/i.test(row.name));
 const avatar=avatars.filter(row=>{
  const candidate=row.sourcePath?.replaceAll('\\','/')||row.name;
  return bundlePath.startsWith(candidate.slice(0,candidate.lastIndexOf('/')+1));
 }).sort((a,b)=>(b.sourcePath?.length||0)-(a.sourcePath?.length||0))[0]||(avatars.length===1?avatars[0]:null);
 return {source:source.id,avatar:avatar?.id||null,model:asset.id,name:asset.name};
}
