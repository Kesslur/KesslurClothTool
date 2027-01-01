import {Box3, MathUtils, Matrix4, Quaternion, Vector3} from 'three';
import {authoredBodyBasis,bindJointPosition} from './limb_skeleton.js';

const boundsByCategory={
 tops:{height:[.13,1.35],center:[.96,1.65],width:[.19,1.80]},
 legs:{height:[.12,1.40],center:[.26,.97],width:[.12,1.20]},
 feet:{height:[.045,.62],center:[-.07,.42],width:[.095,.96]},
};

const categoryType={jbib:'tops',uppr:'tops',task:'tops',lowr:'legs',feet:'feet'};
const units=[
 {scale:.01,unit:'centimeters'},
 {scale:.001,unit:'millimeters'},
];

export function isUntouchedFit(fit){
 if(!fit)return true;
 return (fit.position||[]).every(value=>Math.abs(value)<1e-6)&&
  (fit.rotation||[]).every(value=>Math.abs(value)<1e-6)&&
  (fit.scale||[]).every(value=>Math.abs(value-1)<1e-6);
}

function garmentBounds(meshes,worldInverse){
 const bounds=new Box3(),box=new Box3();
 for(const mesh of meshes){
  const geometry=mesh.geometry;
  if(!geometry.boundingBox)geometry.computeBoundingBox();
  if(!geometry.boundingBox||geometry.boundingBox.isEmpty())continue;
  box.copy(geometry.boundingBox).applyMatrix4(worldInverse.clone().multiply(mesh.matrixWorld));
  bounds.union(box);
 }
 return {size:bounds.getSize(new Vector3()),center:bounds.getCenter(new Vector3())};
}

function landsOnBody({size,center},scale,limits){
 const within=(value,[min,max])=>value>=min&&value<=max;
 return within(size.y*scale,limits.height)&&within(center.y*scale,limits.center)&&
  within(size.x*scale,limits.width)&&size.z*scale<=1.15&&Math.abs(center.x*scale)<.46&&Math.abs(center.z*scale)<.50;
}

export function findMetricScale(meshes,worldInverse,component){
 const limits=boundsByCategory[categoryType[component]];
 if(!limits)return null;
 const bounds=garmentBounds(meshes,worldInverse);
 const {size}=bounds;
 // Leave plausible metre-scale models and origin-centred pieces alone. Only
 // convert a common metric factor when the scaled piece also lands on the body.
 if(Math.max(...size.toArray())<4||!Number.isFinite(size.lengthSq()))return null;
 const matching=units.filter(({scale})=>landsOnBody(bounds,scale,limits));
 return matching.length===1?matching[0]:null;
}

export function findStaticUpAxis(meshes,worldInverse,component){
 if(!['jbib','uppr','task','lowr'].includes(component)||meshes.some(mesh=>mesh.isSkinnedMesh))return null;
 const limits=boundsByCategory[categoryType[component]];
 const bounds=garmentBounds(meshes,worldInverse);
 const {size,center}=bounds;
 if(!Number.isFinite(size.lengthSq())||size.z<.12||Math.abs(center.z)<2.6*Math.abs(center.y))return null;
 const candidates=[{scale:1},...units];
 if(candidates.some(({scale})=>landsOnBody(bounds,scale,limits)))return null;
 const sign=Math.sign(center.z);
 if(!sign)return null;
 const rotation=new Matrix4().makeRotationX(-sign*Math.PI/2);
 const corrected=garmentBounds(meshes,rotation.clone().multiply(worldInverse));
 // Only infer Z-up when the original Y coordinate looks like depth and the
 // rotated garment already occupies a plausible body-relative height.
 const matches=candidates.filter(({scale})=>Math.abs(center.y*scale)<.19&&
  corrected.center.y*scale>(component==='lowr'?.30:1.01)&&landsOnBody(corrected,scale,limits));
 return matches.length===1?{rotation,metric:matches[0],upAxis:sign>0?'+Z':'-Z'}:null;
}

export function findAuthoredOrientation(room,meshes,worldInverse,component){
 if(!['jbib','uppr','task','lowr'].includes(component))return null;
 const axes=new Quaternion(),orientations=[];
 for(const mesh of meshes){
  const basis=authoredBodyBasis(room,mesh,worldInverse);
  if(!basis)continue;
  const {hips,shoulders,width,height,rotation}=basis;
  const pelvis=hips.clone().applyMatrix4(rotation),neck=shoulders.clone().applyMatrix4(rotation);
  const metric=[{scale:1},...units].find(({scale})=>width*scale>=.245&&width*scale<=.66&&
   height*scale>=.26&&height*scale<=.73&&pelvis.y*scale>=.70&&pelvis.y*scale<=1.21&&
   neck.y*scale>=1.13&&neck.y*scale<=1.76&&Math.abs(neck.x*scale)<.36&&Math.abs(neck.z*scale)<.36);
  if(!metric)continue;
  const facing=new Quaternion().setFromRotationMatrix(rotation);
  orientations.push({facing,rotation,metric});
 }
 if(!orientations.length)return null;
 const first=orientations[0];
 if(orientations.some(({facing,metric})=>metric.scale!==first.metric.scale||facing.angleTo(first.facing)>MathUtils.degToRad(14)))return null;
 if(first.facing.angleTo(axes)<MathUtils.degToRad(65))return null;
 const e=first.rotation.elements;
 // Only infer a clearly different axis convention. Some authored torsos
 // lean in a pose, and that tilt belongs to their fit.
 const aligned=[0,4,8].map(offset=>{
  const column=[e[offset],e[offset+1],e[offset+2]];
  const main=column.findIndex(value=>Math.abs(value)>.86);
  return main>=0?new Vector3().setComponent(main,Math.sign(column[main])):null;
 });
 if(aligned.some(axis=>!axis))return null;
 const rotation=new Matrix4().makeBasis(...aligned);
 if(rotation.determinant()<.99)return null;
 const bounds=garmentBounds(meshes,rotation.clone().multiply(worldInverse));
 return landsOnBody(bounds,first.metric.scale,boundsByCategory[categoryType[component]])?{rotation,metric:first.metric}:null;
}

export function findAuthoredTorsoFit(room,meshes,sourceToRoom,bindToRoom,component){
 if(!['jbib','uppr'].includes(component))return null;
 const [hips,left,right]=['SKEL_Pelvis','SKEL_L_UpperArm','SKEL_R_UpperArm'].map(name=>
  bindJointPosition(room,room.boneMap?.[name],bindToRoom));
 if(!hips||!left||!right)return null;
 const shoulders=left.clone().lerp(right,.5);
 const candidates=meshes.map(mesh=>authoredBodyBasis(room,mesh,sourceToRoom)).filter(Boolean);
 const source=candidates[0];
 if(!source||candidates.some(part=>part.hips.distanceTo(source.hips)>.02||part.shoulders.distanceTo(source.shoulders)>.02))return null;
 const height=source.shoulders.y-source.hips.y;
 if(height<.26||height>.73)return null;
 const scale=(shoulders.y-hips.y)/height;
 const shiftX=(hips.x+shoulders.x-source.hips.x-source.shoulders.x)/2;
 const hipError=hips.y-source.hips.y,shoulderError=shoulders.y-source.shoulders.y;
 // Match the torso's height before fitting the sleeves. Bone depths differ
 // between skeletons, so they are unreliable for moving the jacket front to back.
 if(scale<.82||scale>1.18||Math.abs(shiftX)>.08||Math.abs(hipError)>.14||Math.abs(shoulderError)>.14)return null;
 if(Math.max(Math.abs(shiftX),Math.abs(hipError),Math.abs(shoulderError))<.008)return null;
 return new Matrix4().makeScale(1,scale,1).setPosition(shiftX,hips.y-source.hips.y*scale,0);
}
