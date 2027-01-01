import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';

registerHooks({resolve(specifier,context,next){
 if(specifier==='three')return {url:new URL('../vendor/three.module.js',import.meta.url).href,shortCircuit:true};
 return next(specifier,context);
}});
const T=await import('three');
const {rememberPskFitSource}=await import('../app/limb_skeleton.js');
const {fitPskFootwear}=await import('../app/psk_footwear_fit.js');

const world=new T.Group(),character=new T.Group();
world.add(character);
const room={character,boneMap:{},rest:new Map()};
const sourceBones=[],positions=[],weights=[],indices=[];
for(const [side,suffix,sign] of [['L','LE',-1],['R','RI',1]]){
 const sourceX=sign*.10,targetX=sign*.15;
 let parent=character,previous=new T.Vector3();
 const hips=[new T.Vector3(targetX,.48,.005),new T.Vector3(targetX,.066,0),new T.Vector3(targetX,.027,-.153)];
 const source=[new T.Vector3(sourceX,.55,.035),new T.Vector3(sourceX,.116,.044),new T.Vector3(sourceX,.026,-.05)];
 for(const [role,[name,foreign]] of [['Calf','calf'],['Foot','foot'],['Toe0','ball']].entries()){
  const joint=new T.Bone();
  joint.name='SKEL_'+side+'_'+name;
  joint.position.copy(hips[role]).sub(previous);
  parent.add(joint);
  room.boneMap[joint.name]=joint;
  room.rest.set(joint,{p:joint.position.clone(),q:joint.quaternion.clone()});
  previous=hips[role];
  parent=joint;
  sourceBones.push({name:foreign+'_'+suffix,position:source[role],parent:role?sourceBones.at(-1):null});
 }
 const ankle=new T.Mesh(new T.CylinderGeometry(.045,.036,.22,24).translate(targetX,.11,0));
 ankle.userData={body:true,component:'lowr'};
 character.add(ankle);
 const bare=new T.Mesh(new T.BoxGeometry(.09,.065,.24).translate(targetX,.003,-.07));
 bare.userData={body:true,component:'feet'};
 character.add(bare);
 const shaft=new T.CylinderGeometry(.047,.04,.19,16,6,true).translate(sourceX,.13,.041);
 const shoe=new T.BoxGeometry(.11,.062,.295,4,2,6).translate(sourceX,.03,-.03);
 for(const geometry of [shaft,shoe]){
  const start=positions.length/3;
  const vertex=new T.Vector3(),p=geometry.attributes.position;
  for(let i=0;i<p.count;i++){
   vertex.fromBufferAttribute(p,i);
   positions.push(...vertex.toArray());
   const role=vertex.y>.11?0:vertex.z<-.10?2:1;
   weights.push([{bone:sourceBones.length-3+role,weight:1}]);
  }
  for(const i of geometry.index.array)indices.push(start+i);
 }
}
const geometry=new T.BufferGeometry();
geometry.setAttribute('position',new T.Float32BufferAttribute(positions,3));
geometry.setAttribute('pskSourcePoint',new T.Uint32BufferAttribute(Array.from({length:weights.length},(_,i)=>i),1));
geometry.setIndex(indices);
const boot=new T.Mesh(geometry);
world.add(boot);
world.updateMatrixWorld(true);
const reference={bones:sourceBones,weights,totals:new Float32Array(weights.length).fill(1)};
rememberPskFitSource(boot,reference);
const matrix=new T.Matrix4();
const fit=fitPskFootwear(room,[boot],matrix,matrix);
assert.ok(fit);
const output=positions.slice();
for(let i=0;i<fit.changes[0].length;i+=4){
 const [at,x,y,z]=fit.changes[0].subarray(i,i+4);
 output[at]+=x;output[at+1]+=y;output[at+2]+=z;
}
const bounds=[new T.Box3(),new T.Box3()];
const point=new T.Vector3();
for(let i=0;i<weights.length;i++){
 point.fromArray(output,3*i);
 const side=Math.floor(weights[i][0].bone/3);
 bounds[side].expandByPoint(point);
}
for(const [side,box] of bounds.entries()){
 assert.ok(Math.abs(box.min.y+.0295)<.001,'each sole matches the stock floor');
 assert.ok(Math.abs(box.getCenter(point).x-(side===0?-.15:.15))<.012,'each boot follows its ankle spacing');
}
assert.deepEqual(Array.from(geometry.index.array),indices);
const keep=weights[0];
weights[0]=[{bone:99,weight:1}];
assert.equal(fitPskFootwear(room,[boot],matrix,matrix),null,'mixed or unsupported source influences use the ordinary rig');
weights[0]=keep;
assert.equal(fitPskFootwear(room,[new T.Mesh(geometry)],matrix,matrix),null,'unweighted footwear uses the ordinary rig');
console.log('PSK footwear placement follows separate ankles and soles without changing topology.');
