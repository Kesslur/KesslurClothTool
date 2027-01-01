import {Box3,MathUtils,Matrix4,Quaternion,Ray,Vector3} from 'three';
import {pskFitReference} from './limb_skeleton.js';

const unit=new Vector3(1,1,1);
const shellMaterial=/(?:^|[ _-])helmet(?:[ _-]|$)/i;
const attachments=/(?:equipment|strap|lining|pad|visor|goggles?|shield)/i;

function restMatrix(room,bone,preview){
 const rest=room.rest.get(bone);
 if(!rest)return null;
 const facing=preview&&bone===room.boneMap.SKEL_ROOT?
  room.character.userData.restRootQuaternion:null;
 const rotation=facing?new Quaternion().fromArray(facing).normalize():rest.q;
 return new Matrix4().compose(rest.p,rotation,bone.scale);
}

export function helmetHeadFrame(room,anchor){
 const frame=new Matrix4();
 for(let bone=anchor;bone?.isBone;bone=bone.parent){
  const local=restMatrix(room,bone,true);
  if(!local)return null;
  frame.premultiply(local);
 }
 return frame.premultiply(room.character.matrix);
}

function headVertices(room){
 const root=room.boneMap.SKEL_ROOT;
 const bind=restMatrix(room,root,false),preview=restMatrix(room,root,true);
 if(!bind||!preview)return [];
 // Native body vertices are stored in bind coordinates. Use their canonical
 // Arms Out facing without consulting the current animation or camera angle.
 const toRoom=room.character.matrix.clone().multiply(preview).multiply(bind.invert())
  .multiply(room.character.matrixWorld.clone().invert());
 const points=[];
 room.character.traverse(mesh=>{
  if(!mesh.isMesh||mesh.userData.normalsOnly||mesh.userData.component!=='head')return;
  const position=mesh.geometry.getAttribute('position');
  const matrix=toRoom.clone().multiply(mesh.matrixWorld);
  for(let i=0;i<position.count;i++)points.push(new Vector3().fromBufferAttribute(position,i).applyMatrix4(matrix));
 });
 return points;
}

export function isRigidPskHeadAccessory(meshes){
 return meshes.length>0&&meshes.every(mesh=>{
  const source=pskFitReference(mesh);
  const bone=source?.weights.find(weights=>weights.length)?.[0].bone;
  return bone!=null&&source.weights.every(weights=>!weights.length||weights.length===1&&weights[0].bone===bone);
 });
}

export function fitLocalPskHeadAccessory(room,meshes,worldInverse){
 const bounds=new Box3();
 for(const mesh of meshes){
  const geometry=mesh.geometry;
  if(!geometry.boundingBox)geometry.computeBoundingBox();
  bounds.union(geometry.boundingBox.clone().applyMatrix4(worldInverse.clone().multiply(mesh.matrixWorld)));
 }
 // These attachments share a local origin. Preserve the authored sideways
 // and forward offsets so an off-center mount lines up with its mask.
 if(bounds.isEmpty()||bounds.min.y<-.30||bounds.max.y>.30||
    Math.max(Math.abs(bounds.min.x),Math.abs(bounds.max.x),Math.abs(bounds.min.z),Math.abs(bounds.max.z))>.40)return null;
 const head=headVertices(room),headBounds=new Box3().setFromPoints(head);
 if(head.length<32||headBounds.max.y<1.3)return null;
 const crown=headBounds.max.y;
 const faceBand=new Box3().setFromPoints(crownBand(head,crown,.055,.15));
 if(faceBand.isEmpty())return null;
 const center=faceBand.getCenter(new Vector3());
 return new Matrix4().makeTranslation(center.x,crown-.14,center.z+.035);
}

export function fitPskHood(room,meshes,worldInverse,headFrame){
 if(meshes.length!==1)return null;
 const [mesh]=meshes,source=pskFitReference(mesh);
 const head=source?.bones.find(bone=>/^head$/i.test(bone.name));
 const crown=source?.bones.find(bone=>/^head_end$/i.test(bone.name));
 if(!head||!crown||!source.weights.some(weights=>weights.some(({bone,weight})=>
    weight>.5&&/^neck(?:_\d+)?$/i.test(source.bones[bone].name))))return null;
 const matrix=worldInverse.clone().multiply(mesh.matrixWorld);
 const sourceHead=head.position.clone().applyMatrix4(matrix),sourceCrown=crown.position.clone().applyMatrix4(matrix);
 if(!mesh.geometry.boundingBox)mesh.geometry.computeBoundingBox();
 const bounds=mesh.geometry.boundingBox.clone().applyMatrix4(matrix),size=bounds.getSize(new Vector3());
 if(bounds.isEmpty()||size.x>.45||size.y>.48||size.z>.45||
    Math.abs(bounds.max.y-sourceCrown.y)>.10||bounds.min.y<sourceHead.y-.18)return null;
 const targetHead=new Vector3().setFromMatrixPosition(headFrame);
 const scalp=headVertices(room);
 if(scalp.length<32)return null;
 const targetCrown=new Box3().setFromPoints(scalp).max.y;
 const sourceHeight=sourceCrown.y-sourceHead.y,targetHeight=targetCrown-targetHead.y;
 if(sourceHeight<.14||sourceHeight>.29||targetHeight<.12||targetHeight>.29)return null;
 // Preserve room for equipment under the hood while seating its crown.
 const scale=MathUtils.clamp(targetHeight/sourceHeight,.92,1.10);
 const offset=targetHead.addScaledVector(sourceHead,-scale);
 offset.y=targetCrown-sourceCrown.y*scale;
 return new Matrix4().compose(offset,new Quaternion(),unit.clone().multiplyScalar(scale));
}

function sourceShell(meshes,worldInverse){
 let shell=null;
 for(const mesh of meshes){
  const source=pskFitReference(mesh);
  if(!source?.bones.some(bone=>/^helmet[_ -]master$/i.test(bone.name)))continue;
  const {index,groups,attributes:{position}}=mesh.geometry;
  if(!index||!position)continue;
  for(const {start,count,materialIndex} of groups){
   const material=Array.isArray(mesh.material)?mesh.material[materialIndex]:mesh.material;
   if(!shellMaterial.test(material?.name)||attachments.test(material.name)||count<300||count<=(shell?.count??0))continue;
   shell={mesh,index,position,start,count};
  }
 }
 if(!shell)return null;
 const {mesh,index,position,start,count}=shell;
 const matrix=worldInverse.clone().multiply(mesh.matrixWorld),points=new Map(),faces=[];
 for(let i=start;i+2<start+count;i+=3){
  const face=[];
  for(let corner=0;corner<3;corner++){
   const id=index.getX(i+corner);
   if(!points.has(id))points.set(id,new Vector3().fromBufferAttribute(position,id).applyMatrix4(matrix));
   face.push(points.get(id));
  }
  faces.push(face);
 }
 return {points:[...points.values()],faces};
}

function crownBand(points,height,minDepth,maxDepth){
 return points.filter(p=>p.y>=height-maxDepth&&p.y<=height-minDepth);
}

function innerCrownHeight(faces,x,z,floor){
 const ray=new Ray(new Vector3(x,floor,z),new Vector3(0,1,0));
 const intersection=new Vector3();
 let height=Infinity;
 for(const [a,b,c] of faces){
  if((a.x<x&&b.x<x&&c.x<x)||(a.x>x&&b.x>x&&c.x>x)||
     (a.z<z&&b.z<z&&c.z<z)||(a.z>z&&b.z>z&&c.z>z))continue;
  const hit=ray.intersectTriangle(a,b,c,false,intersection);
  if(hit&&hit.y<height)height=hit.y;
 }
 return height;
}

export function fitPskHelmet(room,meshes,worldInverse){
 const shell=sourceShell(meshes,worldInverse);
 if(!shell)return null;
 const head=headVertices(room);
 if(head.length<32)return null;
 const shellBounds=new Box3().setFromPoints(shell.points),headBounds=new Box3().setFromPoints(head);
 const size=shellBounds.getSize(new Vector3()),crown=headBounds.max.y,top=shellBounds.max.y;
 if(size.x<.15||size.x>.38||size.y<.12||size.y>.38||size.z<.14||size.z>.42||
    crown<1.3||Math.abs(top-crown)>.32)return null;
 const capSkin=crownBand(head,crown,.024,.088),capShell=crownBand(shell.points,top,.024,.081);
 if(capSkin.length<16||capShell.length<16)return null;
 const skinBand=new Box3().setFromPoints(capSkin),shellBand=new Box3().setFromPoints(capShell);
 const scalp=skinBand.getCenter(new Vector3()),cap=shellBand.getCenter(new Vector3());
 const scalpWidth=skinBand.max.x-skinBand.min.x;
 if(scalpWidth<.095||scalpWidth>.27)return null;
 // Keep the authored shell size wherever the existing liner and rim can
 // enclose the head. A large correction uses the same scale on all axes.
 const scale=MathUtils.clamp(size.x,scalpWidth+.052,scalpWidth+.104)/size.x;
 if(scale<.78||scale>1.30)return null;
 const x=scalp.x-cap.x*scale,z=scalp.z-cap.z*scale;
 const pads=shell.faces.filter(face=>face.some(p=>p.y>=top-.09));
 const scalpTop=crownBand(head,crown,0,.038);
 const offsets=[];
 // Fit the inner crown over representative scalp points. The top of the
 // visible shell can sit several centimetres above its padded inner surface.
 const stride=Math.max(1,Math.ceil(scalpTop.length/56));
 for(let i=0;i<scalpTop.length;i+=stride){
  const p=scalpTop[i];
  const pad=innerCrownHeight(pads,(p.x-x)/scale,(p.z-z)/scale,top-.09);
  if(Number.isFinite(pad))offsets.push(p.y-pad*scale);
 }
 if(offsets.length<9||offsets.length<scalpTop.length/stride*.75)return null;
 offsets.sort((a,b)=>a-b);
 const y=offsets[Math.floor((offsets.length-1)*.90)]+.005;
 const outerClearance=top*scale+y-crown;
 if(outerClearance<.009||outerClearance>.067||Math.abs(y+top*(scale-1))>.22||Math.abs(x)>.10||Math.abs(z)>.12)return null;
 return new Matrix4().compose(new Vector3(x,y,z),new Quaternion(),unit.clone().multiplyScalar(scale));
}
