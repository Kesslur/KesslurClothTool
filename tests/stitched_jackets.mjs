import assert from 'node:assert/strict';
import {costume,tube} from './sleeve_alignment.mjs';
const T=await import('three');
const {fitLimbsForRig}=await import('../app/limb_fit.js');
const {limbOpenings}=await import('../app/limb_openings.js');

const v=(x,y,z)=>new T.Vector3(x,y,z);
const heights=[.96,1.02,1.08,1.14,1.20,1.26,1.32,1.375,1.43,1.485,1.54];
const sides=40,openingLow=6,openingHigh=9,halfHole=4;
function stitchedJacket(paths,options={}){
 const positions=[],triangles=[],segments={};
 const bodyId=(row,side)=>row*sides+(side+sides)%sides;
 for(const [row,y] of heights.entries()){
  for(let side=0;side<sides;side++){
   const angle=side/sides*Math.PI*2;
   const radius=row>=6?.228-.021*Math.max(0,row-8):.193+.032*row/6;
   positions.push(radius*Math.cos(angle),y,.032+.145*Math.sin(angle));
   if(row===heights.length-1)continue;
   const gap=Object.keys(paths).some(key=>{
    const start=key==='R'?0:20;
    const relative=(side-start+2*sides+halfHole)%sides;
    return row>=openingLow&&row<openingHigh&&relative<2*halfHole;
   });
   if(gap)continue;
   const a=bodyId(row,side),b=bodyId(row,side+1),c=bodyId(row+1,side),d=bodyId(row+1,side+1);
   triangles.push(a,b,c,b,d,c);
  }
 }
 for(const [side,points] of Object.entries(paths)){
  const center=side==='R'?0:20,first=center-halfHole,last=center+halfHole,seam=[];
  for(let corner=first;corner<last;corner++)seam.push(bodyId(openingLow,corner));
  for(let row=openingLow;row<openingHigh;row++)seam.push(bodyId(row,last));
  for(let corner=last;corner>first;corner--)seam.push(bodyId(openingHigh,corner));
  for(let row=openingHigh;row>openingLow;row--)seam.push(bodyId(row,first));
  const sides=seam.length,optionsForSleeve=options[side]||{};
  const {ringsPerSegment=8,radius=.061,cap=false}=optionsForSleeve;
  const arm=tube(points,radius,{cap,sides,ringsPerSegment}).geometry;
  // Align the sleeve's first ring with the actual opening on the torso.
  // Keep the closest seam phase and direction for the generated piece.
  const source=arm.attributes.position,newPoint=v(),oldPoint=v();
  let ordered=seam,best=Infinity;
  for(const direction of [-1,1])for(let phase=0;phase<sides;phase++){
   const candidate=seam.map((_,i)=>seam[(phase+direction*i+sides)%sides]);
   const error=candidate.reduce((sum,index,i)=>sum+newPoint.fromBufferAttribute(source,i).distanceToSquared(oldPoint.fromArray(positions,index*3)),0);
   if(error<best){best=error;ordered=candidate;}
  }
  const offset=positions.length/3;
  const remap=i=>i<sides?ordered[i]:offset+i-sides;
  for(let i=sides;i<source.count;i++)positions.push(source.getX(i),source.getY(i),source.getZ(i));
  const fullEnd=(points.length-1)*ringsPerSegment*sides;
  const cuff=Array.from({length:sides},(_,i)=>remap(fullEnd+i));
  segments[side]={cuff,first:offset,ringsPerSegment,sides};
  // The source primitive returns cap triangles for both ends. The proximal
  // cap is covered by, and needs no geometry inside, the joined torso.
  for(let i=0;i<arm.index.count;i+=3){
   const tri=[arm.index.getX(i),arm.index.getX(i+1),arm.index.getX(i+2)];
   if(tri.some(index=>index<sides)&&tri.some(index=>index>=(fullEnd+sides)))continue;
   if(cap==='rounded'&&tri.some(index=>index>=fullEnd+sides&&index<fullEnd+sides*5+1))continue;
   triangles.push(...tri.map(remap));
  }
 }
 const geometry=new T.BufferGeometry();
 geometry.setAttribute('position',new T.Float32BufferAttribute(positions,3));
 geometry.setIndex(triangles);
 return {mesh:new T.Mesh(geometry),segments};
}

function check(name,getPaths,options,expected,expectFullWidth=false){
 const {room,targets}=costume();
 const paths=getPaths(targets);
 const {mesh,segments}=stitchedJacket(paths,options);
 room.world.add(mesh);
 room.world.updateMatrixWorld(true);
 const start=performance.now();
 const topology=limbOpenings([mesh],new T.Matrix4(),[.70,2.05]);
 assert.equal(topology.parts.length,1,'the torso and sleeve seams must form one surface');
 const result=fitLimbsForRig(room,[mesh],new T.Matrix4())||[];
 const after=[];
 for(const plan of result){
  const side=plan.side==='right'?'R':'L';
  const offsets=new Map();
  const attr=mesh.geometry.attributes.position,changes=plan.changes[0];
  let movedTorso=0;
  for(let i=0;i<changes.length;i+=4){
   const index=changes[i]/3,offset=v(...changes.slice(i+1,i+4));
   if(index<sides*heights.length&&Math.abs(attr.getX(index))<.1)movedTorso+=offset.length()>.025;
   offsets.set(index,offset);
  }
  const cuff=segments[side].cuff.reduce((sum,id)=>sum.add(v().fromBufferAttribute(attr,id)).add(offsets.get(id)||v(0,0,0)),v(0,0,0));
  cuff.divideScalar(segments[side].cuff.length);
  const wrist=targets[side][2];
  const reach=options[side]?.expectedReach;
  const goal=reach==null?wrist:targets[side][1].clone().lerp(wrist,reach);
  const before=paths[side].at(-1).distanceTo(goal),distance=cuff.distanceTo(goal);
  const component=segments[side],ringRegions=[];
  const rings=(paths[side].length-1)*component.ringsPerSegment;
  for(let ring=1;ring<=rings;ring++){
   const first=component.first+(ring-1)*component.sides;
   let moved=0;
   for(let index=first;index<first+component.sides;index++)if((offsets.get(index)?.length()||0)>.045)moved++;
   ringRegions.push(moved);
  }
  const testedRings=ringRegions.slice(Math.floor(rings/3),Math.ceil(rings*.76));
  after.push({side,distance,movedTorso});
  if(expectFullWidth)assert(testedRings.every(moved=>moved>=component.sides*.90),`${name}: part of the outer sleeve was left behind`);
  assert(distance<(reach==null?Math.max(.14,before*.28):.07),`${name} ${side}: cuff distance ${distance}`);
  assert(movedTorso===0,`${name} ${side}: moved the center panel`);
 }
 assert.deepEqual(result.map(fit=>fit.side),expected,name);
 console.log(name,after,Math.round(performance.now()-start)+'ms');
}

check('stitched forward jacket',t=>({
 R:[t.R[0],v(.29,1.37,-.20),v(.36,1.31,-.43)],
 L:[t.L[0],v(-.27,1.38,-.20),v(-.36,1.29,-.43)],
}),{},['left','right']);
check('stitched asymmetric jacket',t=>({R:[t.R[0],v(.38,1.48,-.15),v(.52,1.37,-.28)],L:t.L}),{},['right']);
check('stitched rounded jacket moving inward',t=>({
 R:[t.R[0],v(.227,1.48,-.207),v(.029,1.58,-.307)],
 L:[t.L[0],v(-.35,1.50,-.18),v(-.45,1.60,-.39)],
}),{R:{cap:'rounded'},L:{cap:true}},['left','right']);

check('stitched winter jacket with a tapered sleeve',t=>({
 R:[t.R[0],v(.255,1.39,-.205),v(.31,1.36,-.46)],
 L:t.L,
}),{R:{radius:t=>.044+.090*(1-t)**.8}},['right'],true);
check('crossed sleeve leaves the sewn chest panel anchored',t=>({
 R:[v(.198,1.428,.056),v(.185,1.520,-.116),v(-.031,1.570,-.209)],
 L:t.L,
}),{R:{radius:t=>.0676+.0062*(1-t)**.8,cap:'rounded',ringsPerSegment:12}},['right']);
check('the collar does not lengthen a cropped sleeve',t=>({
 R:[v(.1895,1.4197,.0453),v(.3525,1.3464,.0935),v(.4736,1.2715,.0651)],
 L:t.L,
}),{R:{radius:t=>.0863+.0449*(1-t)**.8,expectedReach:.22}},['right']);
