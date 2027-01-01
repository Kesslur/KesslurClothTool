import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';

registerHooks({resolve(specifier,context,next){
 if(specifier==='three')return {url:new URL('../vendor/three.module.js',import.meta.url).href,shortCircuit:true};
 return next(specifier,context);
}});
const T=await import('three');
const {rememberPskFitSource}=await import('../app/limb_skeleton.js');
const {fitPskGloves,isPskGlovePair}=await import('../app/psk_glove_fit.js');

const identity=new T.Matrix4();
const digits=['thumb','index','middle','ring','pinky'];

function fixture(style){
 const room={character:new T.Group(),rest:new Map(),boneMap:{}};
 const bones=[],weights=[],positions=[];
 const sections=[[],[],[]];
 const addBone=(source,name,position,suffix,side)=>{
  const index=bones.length;
  bones.push({name:source+'_'+suffix,position});
  if(name){
   const joint=new T.Bone();
   joint.name='SKEL_'+side+'_'+name;
   joint.position.copy(position).add(new T.Vector3(0,.015,0));
   room.character.add(joint);
   room.rest.set(joint,{p:joint.position.clone(),q:joint.quaternion.clone()});
   room.boneMap[joint.name]=joint;
  }
  return index;
 };
 const island=(position,joint,section)=>{
  const first=weights.length;
  for(const offset of [[0,0,0],[.002,0,0],[0,.002,0],[0,0,.002]]){
   positions.push(...position.clone().add(new T.Vector3(...offset)).toArray());
   weights.push([{bone:joint,weight:1}]);
  }
  sections[section].push(...[0,2,1,0,1,3,0,3,2,1,2,3].map(i=>i+first));
 };
 for(const [side,suffix,sign] of [['L','le',-1],['R','ri',1]]){
  const at=(x,y,z)=>new T.Vector3(sign*x,y,z);
  const shoulder=at(.18,1.35,0),elbow=at(.35,1.23,0),wrist=at(.52,1.1,0);
  const upper=addBone('upperarm','UpperArm',shoulder,suffix,side);
  const lower=addBone('lowerarm','Forearm',elbow,suffix,side);
  const hand=addBone('hand','Hand',wrist,suffix,side);
  island(wrist.clone().lerp(elbow,.12),lower,0);
  island(at(.56,1.08,0),hand,0);
  island(shoulder,upper,2);
  for(const [digit,name] of digits.entries()){
   const first=digit===0?1:2;
   for(let part=0;part<3;part++){
    const point=at(.575+part*.021,1.074-part*.009,(digit-2)*.016);
    const joint=addBone(name+'_'+(first+part),'Finger'+digit+part,point,suffix,side);
    if(part===2&&style==='incomplete'&&name==='pinky')continue;
    island(point,joint,part===2&&style==='fingerless'?1:0);
   }
  }
 }
 const geometry=new T.BufferGeometry();
 const indices=sections.flat();
 geometry.setAttribute('position',new T.Float32BufferAttribute(positions,3));
 geometry.setAttribute('pskSourcePoint',new T.Uint16BufferAttribute(weights.map((_,i)=>i),1));
 geometry.setIndex(indices);
 geometry.addGroup(0,sections[0].length,0);
 geometry.addGroup(sections[0].length,sections[1].length+sections[2].length,1);
 const mesh=new T.Mesh(geometry,[
  new T.MeshStandardMaterial({name:'MI_SWAT99_Arms_01'}),
  new T.MeshStandardMaterial({name:'M_Player_Arms_Bare_MASTER'}),
 ]);
 rememberPskFitSource(mesh,{bones,weights,totals:new Float32Array(weights.length).fill(1)});
 return {room,mesh,sections};
}

const closed=fixture('full');
assert(isPskGlovePair([closed.mesh]));
const fullFit=fitPskGloves(closed.room,[closed.mesh],identity,identity);
assert(fullFit,'Closed glove shells must retain the stock upper body');
assert.deepEqual([...fullFit.gloveGroups[0]],[0]);
assert.equal(fullFit.drawIndices.size,0);
assert.equal(fullFit.changes[0].length/4,new Set(closed.sections[0]).size);

const partial=fixture('fingerless');
const partialFit=fitPskGloves(partial.room,[partial.mesh],identity,identity);
assert(partialFit,'Digit skin supplies the distal bone coverage on a fingerless glove');
assert.deepEqual([...partialFit.skinGroups],[1]);
assert.deepEqual(partialFit.drawIndices.get(1),partial.sections[1]);
for(const vertex of partial.sections[2]){
 assert.equal(partialFit.skin.skinWeight.getComponent(vertex,0),0,'Foreign arm vertices must be excluded');
}
for(const vertex of partial.sections[1]){
 assert.equal(partialFit.skin.skinWeight.getComponent(vertex,0),1);
 const joint=partialFit.skin.skinIndex.getComponent(vertex,0);
 assert.match(partialFit.skin.names[joint],/^SKEL_[LR]_Finger[0-4]2$/);
}

const incomplete=fixture('incomplete');
assert(isPskGlovePair([incomplete.mesh]));
assert.equal(fitPskGloves(incomplete.room,[incomplete.mesh],identity,identity),null);
incomplete.mesh.material[1].name='ordinary trim';
assert(!isPskGlovePair([incomplete.mesh]));
console.log('Closed gloves and fingerless gloves share the fitted upper-body path and retain only digit skin.');
