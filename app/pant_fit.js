import {MathUtils, Matrix3, Matrix4, Vector3} from 'three';

function limits(values, trim=.05){
 values.sort((a,b)=>a-b);
 return [values[Math.floor((values.length-1)*trim)],values[Math.ceil((values.length-1)*(1-trim))]];
}

function section(points,height,halfWidth){
 return points.filter(point=>Math.abs(point.y-height)<halfWidth);
}

function center(points,axis){
 const [min,max]=limits(points.map(point=>point[axis]));
 return (min+max)/2;
}

// A closed boot has no cuff loop to trace. Confirm a pair of distinct legs
// with forward-projecting soles, then use the knee and ankle cross sections.
export function fitPantsWithBoots(meshes,toRoom,targets){
 if(targets.some(chain=>chain.some(point=>!point)))return null;
 const points=[],seen=new Set();
 const inverse=new Matrix4(),sample=new Vector3();
 for(const mesh of meshes){
  const positions=mesh.geometry.attributes.position;
  inverse.multiplyMatrices(toRoom,mesh.matrixWorld);
  for(let i=0;i<positions.count;i++){
   sample.fromBufferAttribute(positions,i).applyMatrix4(inverse);
   const key=sample.toArray().map(value=>Math.round(value*2000)).join(',');
   if(seen.has(key))continue;
   seen.add(key);
   points.push(sample.clone());
  }
 }
 if(points.length<80)return null;
 const [floor,top]=limits(points.map(point=>point.y),.006);
 const [first,second]=targets;
 const ground=targets.reduce((sum,[,,ankle,toe])=>sum+toe.y-ankle.distanceTo(toe)*.27,0)/2;
 const hipHeight=(first[0].y+second[0].y)/2;
 const height=top-floor, hip=top-.12;
 if(height<.76||height>1.24||Math.abs(hip-hipHeight)>.20||Math.abs(floor-ground)>.17)return null;
 const waist=section(points,top-.046,.036);
 if(waist.length<12)return null;
 const mid=center(waist,'x');
 const shiftX=(first[0].x+second[0].x)/2-mid;
 if(Math.abs(shiftX)>.10)return null;
 // The waistband height belongs to the cut. Keep it on the existing torso
 // seam while matching the knees and ankles below it.
 const fromWaist=new Vector3(shiftX,0,0);
 const plans=targets.map(([thigh,knee,ankle,toe])=>{
  const sign=Math.sign(thigh.x-(first[0].x+second[0].x)/2);
  const side=points.filter(point=>sign*(point.x-mid)>0);
  const ankleHeight=floor+ankle.y-ground;
  const kneeHeight=MathUtils.mapLinear(knee.y,ankle.y,thigh.y,ankleHeight,hip);
  const shaft=section(side,ankleHeight+.069,.023);
  const bend=section(side,kneeHeight,.033);
  const sole=side.filter(point=>point.y<floor+.055);
  if(Math.min(shaft.length,bend.length,sole.length)<12)return null;
  const innerEdge=Math.min(...[shaft,bend,sole].map(samples=>limits(samples.map(point=>sign*(point.x-mid)),.03)[0]));
  if(innerEdge<.014)return null;
  const boot=new Vector3(center(shaft,'x'),ankleHeight,center(shaft,'z'));
  const bent=new Vector3(center(bend,'x'),kneeHeight,center(bend,'z'));
  const forward=toe.clone().sub(ankle).setY(0).normalize();
  const projection=point=>forward.dot(point);
  const [heel,tip]=limits(sole.map(projection));
  const shaftTip=limits(shaft.map(projection))[1];
  if(tip-shaftTip<.060||tip-heel<.15||tip-heel>.38)return null;
  const forefoot=sole.filter(point=>projection(point)>tip-.036);
  const direction=new Vector3(center(forefoot,'x'),ankleHeight,center(forefoot,'z')).sub(boot);
  if(direction.dot(forward)<.085)return null;
  direction.normalize();
  const turn=Math.atan2(direction.z*forward.x-direction.x*forward.z,direction.dot(forward));
  if(Math.abs(turn)>.64||boot.distanceTo(ankle)>.20||bent.distanceTo(knee)>.18)return null;
  return {sign,boot,bent,ankleShift:ankle.clone().sub(boot),kneeShift:knee.clone().sub(bent),turn};
 });
 if(plans.some(plan=>!plan)||plans[0].sign===plans[1].sign)return null;

 const axis=new Vector3(0,1,0),offset=new Vector3(),delta=new Vector3(),back=new Matrix3();
 return plans.map(({sign,boot,bent,ankleShift,kneeShift,turn})=>meshes.map(mesh=>{
  const positions=mesh.geometry.attributes.position;
  inverse.multiplyMatrices(toRoom,mesh.matrixWorld);
  back.setFromMatrix4(inverse).invert();
  const changes=[];
  for(let index=0;index<positions.count;index++){
   sample.fromBufferAttribute(positions,index).applyMatrix4(inverse);
   const wide=sign*(sample.x-mid);
   if(wide<0||wide===0&&sign<0)continue;
   const amount=sample.y>=bent.y?MathUtils.smoothstep(sample.y,bent.y,hip):MathUtils.smoothstep(sample.y,boot.y,bent.y);
   if(sample.y>=bent.y)delta.copy(kneeShift).lerp(fromWaist,amount);
   else delta.copy(ankleShift).lerp(kneeShift,amount);
   // Only the shared waist moves at the center seam. The closed foot remains
   // level while its heading blends away along the upper boot shaft.
   delta.lerp(fromWaist,1-MathUtils.smoothstep(wide,.008,.055));
   const yaw=turn*(1-MathUtils.smoothstep(sample.y,boot.y+.025,boot.y+.18));
   if(Math.abs(yaw)>1e-5)delta.add(offset.copy(sample).sub(boot).applyAxisAngle(axis,yaw).add(boot).sub(sample));
   delta.applyMatrix3(back);
   if(delta.lengthSq()>1e-10)changes.push(index*3,delta.x,delta.y,delta.z);
  }
  return Float32Array.from(changes);
 }));
}
