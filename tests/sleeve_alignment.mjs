import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';

registerHooks({resolve(specifier,context,next){
 if(specifier==='three')return {url:new URL('../vendor/three.module.js',import.meta.url).href,shortCircuit:true};
 return next(specifier,context);
}});
const T=await import('three');
const {fitLimbsForRig}=await import('../app/limb_fit.js');
const {limbFromOpening,limbOpenings}=await import('../app/limb_openings.js');
const {roundedLimbEnds}=await import('../app/limb_paths.js');
const {rigCategory}=await import('../app/catalog.js');
const {findAuthoredOrientation,findMetricScale,findStaticUpAxis,isUntouchedFit}=await import('../app/rig_basis.js');
const {carrySurfaceNormals}=await import('../app/workflows.js');

const vector=(x,y,z)=>new T.Vector3(x,y,z);
const yAxis=vector(0,1,0);

export function costume(kind='arm'){
 const world=new T.Group(),boneMap={},rest=new Map(),targets={};
 for(const [label,side] of [['L',-1],['R',1]]){
  const positions=kind==='leg'?[vector(side*.11,.97,.045),vector(side*.12,.52,.02),vector(side*.14,.09,.025)]:
   [vector(side*.2,1.42,.045),vector(side*.35,1.19,.045),vector(side*.49,.98,.025)];
  targets[label]=positions;
  let parent=world,origin=vector(0,0,0);
  const names=kind==='leg'?['Thigh','Calf','Foot']:['UpperArm','Forearm','Hand'];
  for(const [index,key] of names.entries()){
   const bone=new T.Bone();
   parent.add(bone);
   bone.position.copy(positions[index]).sub(origin);
   boneMap['SKEL_'+label+'_'+key]=bone;
   rest.set(bone,{p:bone.position.clone(),q:bone.quaternion.clone()});
   parent=bone;
   origin=positions[index];
  }
 }
 const shirt=new T.Mesh(new T.BoxGeometry(.4,.46,.25,6,12,6));
 shirt.position.set(0,1.19,.045);
 world.add(shirt);
 return {room:{world,boneMap,rest},shirt,targets};
}

export function tube(points,radius,{cap=false,split=false,ringsPerSegment=9,sides=12}={}){
 const vertices=[],indices=[],stepCount=ringsPerSegment*(points.length-1);
 const radiusAt=typeof radius==='function'?radius:()=>radius;
 for(let i=0;i<=stepCount;i++){
  const segment=Math.min(points.length-2,Math.floor(i/ringsPerSegment)),t=(i-segment*ringsPerSegment)/ringsPerSegment;
  const [a,b]=points.slice(segment,segment+2);
  const center=a.clone().lerp(b,t);
  const direction=b.clone().sub(a).normalize();
  if(i&&i<stepCount&&i%ringsPerSegment===0)direction.add(a.clone().sub(points[segment-1]).normalize()).normalize();
  const orientation=new T.Quaternion().setFromUnitVectors(yAxis,direction);
  const width=radiusAt(i/stepCount);
  for(let corner=0;corner<sides;corner++){
   const angle=corner/sides*2*Math.PI;
   vector(width*Math.cos(angle),0,width*Math.sin(angle)).applyQuaternion(orientation).add(center).toArray(vertices,vertices.length);
   if(i){
    const j=i*sides+corner,previous=j-sides,next=i*sides+(corner+1)%sides;
    indices.push(previous,next,j,previous,next-sides,next);
   }
  }
 }
 if(cap){
  for(const [point,start] of [[points[0],0],[points.at(-1),stepCount*sides]]){
   if(cap==='rounded'){
    const outward=point.clone().sub(points[start===0?1:points.length-2]).normalize();
    const width=radiusAt(start?1:0);
    let last=start;
    for(const angle of [.30,.62,.96,1.26]){
     const ring=vertices.length/3;
     const center=point.clone().addScaledVector(outward,width*Math.sin(angle));
     for(let corner=0;corner<sides;corner++){
      const radial=vector().fromArray(vertices,(start+corner)*3).sub(point).multiplyScalar(Math.cos(angle));
      center.clone().add(radial).toArray(vertices,vertices.length);
      const next=(corner+1)%sides;
      indices.push(last+corner,ring+next,ring+corner,last+corner,last+next,ring+next);
     }
     last=ring;
    }
    const apex=vertices.length/3;
    point.clone().addScaledVector(outward,width).toArray(vertices,vertices.length);
    for(let corner=0;corner<sides;corner++)indices.push(last+corner,last+(corner+1)%sides,apex);
    continue;
   }
   const tip=vertices.length/3;
   point.toArray(vertices,vertices.length);
   for(let corner=0;corner<sides;corner++)indices.push(start+corner,start+(corner+1)%sides,tip);
  }
 }
 const geometry=new T.BufferGeometry();
 geometry.setAttribute('position',new T.Float32BufferAttribute(vertices,3));
 geometry.setIndex(indices);
 const output=split?geometry.toNonIndexed():geometry;
 return new T.Mesh(output);
}

function inspect(name,sleeves,expected,opts={}){
 const {room,shirt,targets}=costume(opts.kind);
 const meshes=[shirt],meshNames=['torso'];
 for(const [key,{make,radius=.055,cap=false,split=false,ringsPerSegment,sides}] of Object.entries(sleeves)){
  const mesh=tube(make(targets),radius,{cap,split,ringsPerSegment,sides});
  meshes.push(mesh);
  meshNames.push(key);
  room.world.add(mesh);
 }
 room.world.updateMatrixWorld(true);
 const start=performance.now();
 const result=fitLimbsForRig(room,meshes,new T.Matrix4(),opts.kind)||[];
 if(result.length!==expected.length){
  const surface=limbOpenings(meshes,new T.Matrix4(),[.73,2.05]);
  const found=[...surface.open,...surface.findCaps()];
  if(name.startsWith('curved')){
   const round=roundedLimbEnds(surface.parts,targets.R,targets.L[0]);
   console.log('rounded',round.map(r=>({center:r.center.toArray(),normal:r.normal.toArray(),elbow:r.elbowHint.toArray(),anchor:r.anchor?.toArray(),radius:r.radius})),
    limbFromOpening(round,targets.R,targets.L[0]));
  }
  console.log(found.map(p=>({center:p.center.toArray(),normal:p.normal.toArray(),radius:p.radius})),
   limbFromOpening(found,targets.L,targets.R[0],opts.kind),limbFromOpening(found,targets.R,targets.L[0],opts.kind));
 }
 assert.deepEqual(result.map(fit=>fit.side),expected,name);
 for(const fit of result){
  assert(fit.changes.some(part=>part.length),name);
  for(const layer of opts.layers||[])assert(fit.changes[meshNames.indexOf(layer)].length>0,name+' lost part '+layer);
  const torso=fit.changes[0];
  const position=shirt.geometry.attributes.position;
  for(let i=0;i<torso.length;i+=4){
   if(Math.abs(position.getX(torso[i]/3))<.09)assert(Math.hypot(torso[i+1],torso[i+2],torso[i+3])<.015,name+' shifted the torso');
  }
  if(opts.cuff){
   const index=meshNames.indexOf(fit.side==='left'?'L':'R');
   assert(index>=0,name);
   const attr=meshes[index].geometry.attributes.position;
   const points=sleeves[meshNames[index]].make(targets);
   const tip=points.at(-1),along=tip.clone().sub(points.at(-2)).normalize();
   const offsets=new Map();
   for(let j=0;j<fit.changes[index].length;j+=4)offsets.set(fit.changes[index][j]/3,vector(...fit.changes[index].slice(j+1,j+4)));
   const cuff=new T.Vector3();
   let count=0;
   for(let j=0;j<attr.count;j++){
    const vertex=vector().fromBufferAttribute(attr,j);
    if(Math.abs(vertex.clone().sub(tip).dot(along))>.001)continue;
    cuff.add(vertex.add(offsets.get(j)||vector(0,0,0)));
    count++;
   }
   assert(count>=(sleeves[meshNames[index]].sides||12),name);
   const target=targets[meshNames[index]][opts.short?1:2];
   cuff.divideScalar(count);
   assert(cuff.distanceTo(target)<(opts.short?.12:.15),name+' cuff at '+cuff.toArray());
   if(opts.short)assert(cuff.distanceTo(targets[meshNames[index]][2])>.20,name+' stretched short sleeve');
  }
 }
 console.log(name,expected.join(', ')||'unchanged',Math.round(performance.now()-start)+'ms');
}

const forward=(key,side)=>({
 make:t=>[t[key][0].clone().add(vector(side*.03,-.015,-.13)),vector(side*.29,1.36,-.38),vector(side*.36,1.30,-.65)],
});
const bent=(key,side)=>({
 make:t=>[t[key][0],vector(side*.43,1.39,-.08),vector(side*.45,1.54,-.30)],
});
const straight=(key,side)=>({
 make:t=>[t[key][0],vector(side*.45,1.42,.045),vector(side*.71,1.42,.045)],
});
const shortSleeve=(key,side)=>({
 make:t=>[t[key][0],vector(side*.27,1.42,-.05),vector(side*.33,1.42,-.13)],
 radius:.061,
});
inspect('bilateral forward',{L:forward('L',-1),R:forward('R',1)},['left','right'],{cuff:true});
inspect('one forward sleeve',{L:forward('L',-1)},['left'],{cuff:true});
inspect('bent right elbow',{R:bent('R',1)},['right'],{cuff:true});
inspect('four-sided stylized cuff',{R:{...bent('R',1),sides:4}},['right'],{cuff:true});
inspect('320-sided subdivision cuff',{R:{...bent('R',1),sides:320}},['right'],{cuff:true});
inspect('straight T pose',{L:straight('L',-1),R:straight('R',1)},['left','right'],{cuff:true});
inspect('short forward sleeve',{R:shortSleeve('R',1)},['right'],{cuff:true,short:true});
inspect('already in bind pose',{L:{make:t=>t.L},R:{make:t=>t.R}},[]);
inspect('closed forward cuffs',{L:{...forward('L',-1),cap:true},R:{...forward('R',1),cap:true}},['left','right'],{cuff:true});
inspect('closed bent sleeve',{R:{...bent('R',1),cap:true}},['right'],{cuff:true});
inspect('curved closed end',{R:{...bent('R',1),cap:'rounded'}},['right'],{cuff:true});
inspect('rounded cuff crossing the body center',{L:{
 make:()=>[vector(-.1704,1.4405,.0704),vector(-.207,1.6295,-.1002),vector(.0097,1.7335,-.2025)],
 radius:.043,cap:'rounded',ringsPerSegment:7,
}},['left'],{cuff:true});
inspect('curved cuff with a flat patch along the elbow',{R:{
 make:t=>[vector(.212,1.435,.015),vector(.43283648,1.435,-.1125),vector(.59110015,1.53465048,.04576368)],
 radius:.069,cap:'rounded',
}},['right'],{cuff:true});
inspect('split UV vertices',{R:{...bent('R',1),split:true}},['right'],{cuff:true});
inspect('sparse surface rings',{R:{...bent('R',1),ringsPerSegment:2}},['right'],{cuff:true});
inspect('sleeveless torso',{},[]);
inspect('small side pocket',{R:{make:t=>[vector(.16,1.17,-.08),vector(.19,1.17,-.14),vector(.21,1.16,-.19)],radius:.044}},[]);
inspect('closed side pocket',{R:{make:t=>[vector(.16,1.17,-.08),vector(.19,1.17,-.14),vector(.21,1.16,-.19)],radius:.044,cap:true}},[]);
inspect('deep pocket below the shoulder',{R:{make:t=>[vector(-.12,1.235,.03),vector(-.19,1.235,-.09),vector(-.17,1.18,-.19)],radius:.048,cap:true}},[]);
inspect('layered outer cuff and liner',{R:{...bent('R',1),radius:.05},lining:{...bent('R',1),radius:.085}},
 ['right'],{cuff:true,layers:['R','lining']});
const forwardLeg={make:t=>[t.R[0],vector(.15,.66,-.29),vector(.16,.47,-.67)],radius:.079};
inspect('forward pant leg without an armature',{R:forwardLeg},['right'],{kind:'leg',cuff:true});
inspect('rounded closed pant leg',{R:{...forwardLeg,cap:'rounded'}},['right'],{kind:'leg',cuff:true});
inspect('bent knee above a vertically aligned cuff',{R:{
 make:()=>[vector(.11,.97,.045),vector(.12,.54,-.15),vector(.11,.095,.05)],radius:.069,
}},['right'],{kind:'leg',cuff:true});
inspect('narrow stance retains the correct pant leg',{R:{
 make:()=>[vector(.11,.97,.045),vector(.095,.57,-.17),vector(.042,.14,-.45)],radius:.069,
},L:{make:t=>t.L}},['right'],{kind:'leg',cuff:true});
inspect('standing pant legs',{L:{make:t=>t.L},R:{make:t=>t.R}},[],{kind:'leg'});
inspect('unrigged skirt',{R:{make:()=>[vector(0,.98,.045),vector(0,.76,.005),vector(0,.50,-.01)],radius:.19}},[],{kind:'leg'});
inspect('closed skirt without separate leg shapes',{
 R:{make:()=>[vector(0,.98,.045),vector(0,.76,.005),vector(0,.50,-.01)],radius:.19,cap:'rounded'},
},[],{kind:'leg'});

{
 const {room,targets}=costume('leg');
 const meshes=[];
 const waist=new T.Mesh(new T.BoxGeometry(.40,.20,.24,6,6,6));
 waist.position.y=.98;
 meshes.push(waist);
 for(const [label,sign] of [['L',-1],['R',1]]){
  const [hip,knee,ankle]=targets[label];
  const foot=room.boneMap['SKEL_'+label+'_Foot'],toe=new T.Bone();
  toe.position.set(0,-.050,-.15);
  foot.add(toe);
  room.rest.set(toe,{p:toe.position.clone(),q:toe.quaternion.clone()});
  room.boneMap['SKEL_'+label+'_Toe0']=toe;
  const leg=tube([hip,vector(sign*.18,knee.y+.023,.065),vector(sign*.21,ankle.y-.040,.085)],.061,{cap:true,ringsPerSegment:14});
  const boot=new T.Mesh(new T.BoxGeometry(.116,.073,.25,5,3,8));
  boot.position.set(sign*.21,.065,.027);
  meshes.push(leg,boot);
 }
 room.world.add(...meshes);
 room.world.updateMatrixWorld(true);
 const fitted=fitLimbsForRig(room,meshes,new T.Matrix4(),'leg');
 assert.equal(fitted?.length,2);
 assert(fitted.every(fit=>fit.integratedFootwear),'closed soles supply paired leg landmarks');
 for(const [index,fit] of fitted.entries()){
  const boot=meshes[index*2+2],changes=fit.changes[index*2+2];
  assert.equal(changes.length,boot.geometry.attributes.position.count*4);
  const shift=new T.Vector3();
  for(let i=0;i<changes.length;i+=4)shift.add(vector(...changes.slice(i+1,i+4)));
  shift.divideScalar(changes.length/4);
  assert(Math.abs(boot.position.x+shift.x-targets[index===0?'L':'R'][2].x)<.018,'sole lands beneath its ankle');
 }
 console.log('Closed boots fit both ankle joints across separate material meshes');
}

function authoredFixture(kind='arm'){
 const {room,shirt,targets}=costume(kind);
 const points=kind==='leg'?[targets.R[0],vector(.16,.66,-.28),vector(.16,.44,-.66)]:bent('R',1).make(targets);
 const geometry=tube(points,.054,{cap:true}).geometry;
 const skinIndex=[],skinWeight=[];
 for(let i=0;i<geometry.attributes.position.count;i++){
  skinIndex.push(i<12*10?1:2,0,0,0);
  skinWeight.push(1,0,0,0);
 }
 geometry.setAttribute('skinIndex',new T.Uint16BufferAttribute(skinIndex,4));
 geometry.setAttribute('skinWeight',new T.Float32BufferAttribute(skinWeight,4));
 const mesh=new T.SkinnedMesh(geometry);
 const bones=[new T.Bone(),new T.Bone(),new T.Bone(),new T.Bone()];
 const [root,shoulder,elbow,hand]=bones;
 root.name='RigRoot';
 shoulder.name=kind==='leg'?'Bip01_R_Thigh':'mixamorig:RightArm';
 elbow.name=kind==='leg'?'RightLeg':'Right_Forearm';
 hand.name=kind==='leg'?'ankle.R':'hand.R';
 for(let i=0;i<3;i++){
  bones[i].add(bones[i+1]);
  bones[i+1].position.copy(points[i]);
  if(i)bones[i+1].position.sub(points[i-1]);
 }
 room.world.add(mesh);
 mesh.add(root);
 room.world.updateMatrixWorld(true);
 mesh.bind(new T.Skeleton(bones),new T.Matrix4());
 const before=geometry.attributes.position.array.slice();
 function fit(){
  return fitLimbsForRig(room,[shirt,mesh],new T.Matrix4(),kind);
 }
 const original=fit();
 assert.deepEqual(original.map(fit=>fit.side),['right']);
 assert.equal(original[0].changes[0].length,0);
 assert(original[0].changes[1].length>100);
 shoulder.rotation.z=.60;
 elbow.rotation.y=1.11;
 room.world.updateMatrixWorld(true);
 assert.deepEqual(fit(),original,'source animation must not affect bind-space results');
 assert.deepEqual(geometry.attributes.position.array,before,'fitting must not modify the loaded model');
 const cuff=points[2].clone();
 const indices=original[0].changes[1];
 for(let offset=0;offset<indices.length;offset+=4){
  if(indices[offset]/3!==geometry.attributes.position.count-1)continue;
  cuff.add(vector(...indices.slice(offset+1,offset+4)));
 }
 assert(cuff.distanceTo(targets.R[2])<.14,'authored '+kind+' reaches its target');
 console.log('Authored '+kind+' pose matches bound landmarks on a closed portion of the garment');
}
authoredFixture();
authoredFixture('leg');

const categories=['jbib','lowr','feet','task','p_head','p_eyes','uppr'];
assert.equal(rigCategory({sourceName:'Field_Pants_LOD0.glb'},categories),'lowr');
assert.equal(rigCategory({sourceName:'WalkingBoots.fbx'},categories),'feet');
assert.equal(rigCategory({sourceName:'ShortSleeveShirt.obj'},categories),'jbib');
assert.equal(rigCategory({sourceName:'WalkingBoots.fbx',component:'jbib'},categories),'jbib');
console.log('Rig category suggestions honor explicit assignments');

function testUnits(){
 const garment=new T.Mesh(new T.BoxGeometry(.54,.41,.25));
 garment.position.y=1.29;
 garment.updateMatrixWorld(true);
 const worldInverse=new T.Matrix4();
 assert.equal(findMetricScale([garment],worldInverse,'jbib'),null);
 for(const [factor,unit] of [[100,'centimeters'],[1000,'millimeters']]){
  garment.scale.setScalar(factor);
  garment.position.y=1.29*factor;
  garment.updateMatrixWorld(true);
  assert.equal(findMetricScale([garment],worldInverse,'jbib')?.unit,unit);
 }
 const shift=[0,.01,0];
 assert(!isUntouchedFit({position:shift}), 'explicit garment placement takes precedence');
 garment.position.y=0;
 garment.updateMatrixWorld(true);
 assert.equal(findMetricScale([garment],worldInverse,'jbib'),null,'origin-centred model must stay as authored');
 console.log('Metric scale is inferred only for explicit body-relative fits');
}
testUnits();

function staticUpAxis(){
 const garment=new T.Mesh(new T.BoxGeometry(.54,.41,.25)),group=new T.Group();
 garment.position.set(0,1.29,-.055);
 group.add(garment);
 const test=(component='jbib')=>{
  group.updateMatrixWorld(true);
  return findStaticUpAxis([garment],new T.Matrix4(),component);
 };
 assert.equal(test(),null);
 for(const [angle,axis,scale] of [[Math.PI/2,'+Z',1],[-Math.PI/2,'-Z',1],[Math.PI/2,'+Z',100]]){
  group.scale.setScalar(scale);
  group.rotation.x=angle;
  const fit=test();
  assert.equal(fit?.upAxis,axis);
  assert.equal(fit.metric.scale,1/scale);
  const front=new T.Vector3(0,0,-1).transformDirection(garment.matrixWorld).transformDirection(fit.rotation);
  assert(front.distanceTo(new T.Vector3(0,0,-1))<1e-6);
 }
 assert.equal(test('feet'),null);
 garment.position.y=0;
 assert.equal(test(),null,'a flat origin-centred panel has no reliable body-relative up axis');
 console.log('Static +Z and -Z up sources retain their facing after axis correction');
}
staticUpAxis();

function nearbySleeves(){
 const {room,targets}=costume();
 const a=tube([targets.L[0],vector(-.106,1.42,-.23),vector(-.138,1.42,-.52)],.091).geometry;
 const b=tube([targets.R[0],vector(.107,1.41,-.24),vector(.141,1.41,-.52)],.091).geometry;
 const geometry=new T.BufferGeometry();
 const vertexCount=a.attributes.position.count;
 const positions=new Float32Array([...a.attributes.position.array,...b.attributes.position.array]);
 const triangles=[...a.index.array,...Array.from(b.index.array,i=>i+vertexCount)];
 // The upper shoulder panel joins both sleeves into a single surface.
 for(let i=0;i<12;i++){
  const next=(i+1)%12;
  triangles.push(i,next,vertexCount+i,next,vertexCount+next,vertexCount+i);
 }
 geometry.setAttribute('position',new T.BufferAttribute(positions,3));
 geometry.setIndex(triangles);
 const mesh=new T.Mesh(geometry);
 room.world.add(mesh);
 room.world.updateMatrixWorld(true);
 const plan=fitLimbsForRig(room,[mesh],new T.Matrix4());
 assert.deepEqual(plan?.map(fit=>fit.side),['left','right']);
 const [left,right]=plan.map(fit=>Array.from(fit.changes[0]).filter((_,index)=>index%4===0));
 assert(!left.some(vertex=>right.includes(vertex)),'nearby sleeves must never apply two deformations to a vertex');
 console.log('Both sides of a joined garment fit without overlapping vertex edits');
}
nearbySleeves();

function testAuthoredOrientation(){
 const room={world:new T.Group()};
 const source=new T.Group();
 room.world.add(source);
 const geometry=new T.BoxGeometry(.44,.34,.18);
 geometry.translate(0,1.35,0);
 const mesh=new T.SkinnedMesh(geometry),hips=new T.Bone(),left=new T.Bone(),right=new T.Bone();
 hips.name='mixamorig:Hips';hips.position.set(0,.96,0);
 left.name='LeftArm';left.position.set(-.20,.45,.01);
 right.name='Bip01_R_UpperArm';right.position.set(.20,.45,.01);
 source.add(mesh,hips);hips.add(left,right);
 room.world.updateMatrixWorld(true);
 mesh.bind(new T.Skeleton([hips,left,right]),new T.Matrix4());
 const check=()=>findAuthoredOrientation(room,[mesh],new T.Matrix4(),'jbib');
 assert.equal(check(),null,'upright imported source must retain its existing basis');
 source.rotation.x=.19;
 room.world.updateMatrixWorld(true);
 assert.equal(check(),null,'normal torso tilt stays authored');
 for(const [rotation,scale] of [[Math.PI/2,1],[-Math.PI/2,100],[Math.PI/2,1000]]){
  source.rotation.x=rotation;
  source.scale.setScalar(scale);
  room.world.updateMatrixWorld(true);
  const orientation=check();
  assert(orientation);
  assert.equal(orientation.metric.scale,1/scale);
  const up=vector(0,1,0).transformDirection(source.matrixWorld).transformDirection(orientation.rotation);
  assert(up.distanceTo(vector(0,1,0))<1e-6);
 }
 console.log('Recognizable torso skeletons safely recover authored axes and known metric scale');
}
testAuthoredOrientation();

function cuffResolutionLimits(){
 const {room,targets}=costume();
 for(const sides of [4,320]){
  const mesh=tube(bent('R',1).make(targets),.065,{sides});
  room.world.add(mesh);
  room.world.updateMatrixWorld(true);
  const {open}=limbOpenings([mesh],new T.Matrix4(),[.70,2.05]);
  assert.equal(open.length,2,`open tube with ${sides} sides lost its cuff boundary`);
  room.world.remove(mesh);
 }
 console.log('Topology finds both low-poly and subdivided cuff boundaries');
}
cuffResolutionLimits();

function denseSibling(){
 const {room,shirt,targets}=costume();
 const sleeve=tube(bent('R',1).make(targets),.065);
 const panel=new T.Mesh(new T.SphereGeometry(.2,640,192));
 panel.position.y=1.18;
 room.world.add(sleeve,panel);
 room.world.updateMatrixWorld(true);
 for(const meshes of [[panel,shirt,sleeve],[sleeve,shirt,panel]]){
  const result=fitLimbsForRig(room,meshes,new T.Matrix4());
  assert.deepEqual(result?.map(fit=>fit.side),['right'],'a dense independent part must not disable cuff detection');
  assert(result[0].changes[meshes.indexOf(sleeve)].length);
  assert.equal(result[0].changes[meshes.indexOf(panel)].length,0,'the independent panel should remain fixed');
 }
 console.log('A dense independent shell does not hide a small sleeve');
}
denseSibling();

function denseGarmentSurface(){
 const {room,shirt,targets}=costume();
 const make=bent('R',1).make;
 for(const [cap,split] of [['rounded',false],[false,true]]){
  const start=performance.now(),steps=5600;
  const mesh=tube(make(targets),.059,{cap,split,ringsPerSegment:steps});
  room.world.add(mesh);
  room.world.updateMatrixWorld(true);
  const result=fitLimbsForRig(room,[shirt,mesh],new T.Matrix4());
  assert.deepEqual(result?.map(fit=>fit.side),['right'],'a large sleeve exceeded the topology budget');
  const positions=mesh.geometry.attributes.position,changes=result[0].changes[1];
  assert(changes.length>positions.count*2,'the coarse analysis must still update the full mesh');
  const end=make(targets).at(-1),adapted=end.clone();
  let samples=0;
  const point=new T.Vector3(),offset=new T.Vector3();
  for(let i=0;i<changes.length;i+=4){
   point.fromBufferAttribute(positions,changes[i]/3);
   if(point.distanceTo(end)>.082)continue;
   offset.add(vector(...changes.slice(i+1,i+4)));
   samples++;
  }
  assert(samples>300);
  adapted.addScaledVector(offset,1/samples);
  assert(adapted.distanceTo(targets.R[2])<.15,'a dense sleeve cuff needs the same fit as a lighter mesh');
  room.world.remove(mesh);
  console.log('Dense '+(split?'split':'rounded')+' sleeve retained its full-resolution fit',Math.round(performance.now()-start)+'ms');
 }
}
denseGarmentSurface();

function fixedPanelWithAuthoredRig(){
 const {room,shirt,targets}=costume();
 const geometry=tube(bent('R',1).make(targets),.065).geometry;
 const mesh=new T.SkinnedMesh(geometry),root=new T.Bone();
 const bones=[root];
 for(const [key,side] of [['L','Left'],['R','Right']]){
  let parent=root;
  const points=key==='R'?bent('R',1).make(targets):targets[key];
  for(const [index,joint] of ['Arm','Forearm','Hand'].entries()){
   const bone=new T.Bone();
   bone.name=side+joint;
   bone.position.copy(points[index]);
   if(index)bone.position.sub(points[index-1]);
   parent.add(bone);
   parent=bone;
   bones.push(bone);
  }
 }
 const count=geometry.attributes.position.count;
 const weights=new Float32Array(count*4);
 for(let i=0;i<count;i++)weights[i*4]=1;
 geometry.setAttribute('skinIndex',new T.Uint16BufferAttribute(new Uint16Array(count*4),4));
 geometry.setAttribute('skinWeight',new T.Float32BufferAttribute(weights,4));
 mesh.add(root);
 room.world.add(mesh);
 room.world.updateMatrixWorld(true);
 mesh.bind(new T.Skeleton(bones),new T.Matrix4());
 assert.equal(fitLimbsForRig(room,[shirt,mesh],new T.Matrix4()),null,'a rigid part must follow its authored influences');
 const indices=geometry.attributes.skinIndex;
 for(let i=0;i<count;i++)indices.setX(i,i>count/2?5:4);
 const result=fitLimbsForRig(room,[mesh],new T.Matrix4());
 assert.deepEqual(result?.map(fit=>fit.side),['right']);
 assert(result[0].changes[0].length>100);
 console.log('Named source joints protect a rigid panel and align a genuinely weighted sleeve');
}
fixedPanelWithAuthoredRig();

function rotatedNormalDetail(){
 const source=new T.PlaneGeometry(.2,.3),fitted=source.clone();
 fitted.rotateX(Math.PI/2);
 const authored=new T.Vector3(.41,-.49,.76).normalize();
 for(let i=0;i<source.attributes.normal.count;i++)source.attributes.normal.setXYZ(i,...authored.toArray());
 carrySurfaceNormals(source,fitted);
 const expected=authored.clone().applyAxisAngle(new T.Vector3(1,0,0),Math.PI/2);
 const normal=new T.Vector3();
 for(let i=0;i<fitted.attributes.normal.count;i++){
  assert(normal.fromBufferAttribute(fitted.attributes.normal,i).distanceTo(expected)<1e-6);
 }
 console.log('Authored bevel normals rotate with an aligned sleeve');
}
rotatedNormalDetail();
