import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';

registerHooks({resolve(specifier,context,next){
 if(specifier==='three')return {url:new URL('../vendor/three.module.js',import.meta.url).href,shortCircuit:true};
 return next(specifier,context);
}});
const T=await import('three');
const {fitPskHelmet,helmetHeadFrame}=await import('../app/psk_helmet_fit.js');
const {rememberPskFitSource}=await import('../app/limb_skeleton.js');

const world=new T.Group(),character=new T.Group(),root=new T.Bone(),headBone=new T.Bone();
world.add(character);character.add(root);root.add(headBone);
headBone.position.set(0,1.61,.014);
const room={character,boneMap:{SKEL_ROOT:root},rest:new Map([root,headBone].map(bone=>[
 bone,{p:bone.position.clone(),q:bone.quaternion.clone()},
]))};
character.userData.restRootQuaternion=[0,0,0,1];

const scalp=new T.Mesh(new T.SphereGeometry(1,28,18));
scalp.geometry.scale(.086,.118,.104).translate(0,1.66,.009);
scalp.userData.component='head';
character.add(scalp);

const shell=new T.SphereGeometry(1,28,18,0,2*Math.PI,0,Math.PI*.67);
const padding=new T.SphereGeometry(1,28,18,0,2*Math.PI,0,Math.PI*.67);
shell.scale(.118,.112,.142).translate(.018,1.782,.020);
padding.scale(.103,.084,.125).translate(.018,1.782,.020);
const helmetGeometry=new T.BufferGeometry();
const outer=Array.from(shell.attributes.position.array),inner=Array.from(padding.attributes.position.array);
helmetGeometry.setAttribute('position',new T.Float32BufferAttribute([...outer,...inner],3));
helmetGeometry.setIndex([...shell.index.array,...padding.index.array.map(i=>i+shell.attributes.position.count)]);
helmetGeometry.addGroup(0,helmetGeometry.index.count,0);
const helmet=new T.Mesh(helmetGeometry,new T.MeshStandardMaterial({name:'test_helmet_shell'}));
world.add(helmet);world.updateMatrixWorld(true);

const fit=()=>fitPskHelmet(room,[helmet],world.matrixWorld.clone().invert());
assert.equal(fit(),null,'Unrelated props keep their authored placement');
rememberPskFitSource(helmet,{bones:[{name:'helmet_master'}]});
const fitted=fit(),frame=helmetHeadFrame(room,headBone);
assert(fitted,'The original authored shell can be seated on the scalp');
const crown=new T.Vector3(.018,1.894,.020).applyMatrix4(fitted);
assert(Math.abs(crown.x)<.005&&crown.y>1.80&&crown.y<1.823);
assert(new T.Vector3().setFromMatrixScale(fitted).toArray().every(value=>Math.abs(value-1)<1e-6));

world.rotateY(.6);root.rotateZ(-.25);headBone.rotateX(.19);world.updateMatrixWorld(true);
assert(fit().elements.every((value,i)=>Math.abs(value-fitted.elements[i])<1e-6));
assert.deepEqual(helmetHeadFrame(room,headBone).elements,frame.elements);
console.log('PSK helmet fitting keeps the shell rigid and uses the canonical head frame during animation.');
