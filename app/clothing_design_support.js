import * as T from 'three';

const maxLift=.0045;
const barycentricSamples=[[2/3,1/6,1/6],[1/6,2/3,1/6],[1/6,1/6,2/3]];

function fitDepth(samples){
 // Fit one continuous shallow surface to the cloth beneath the artwork.
 // Area weights keep dense seams from having more influence than broad panels.
 const system=Array.from({length:6},()=>new Float64Array(7));
 for(const {x,y,depth,weight} of samples){
  const terms=[1,x,y,x*x,x*y,y*y];
  for(let i=0;i<6;i++){
   for(let j=0;j<6;j++)system[i][j]+=weight*terms[i]*terms[j];
   system[i][6]+=weight*terms[i]*depth;
  }
 }
 for(let i=0;i<6;i++){
  let pivot=i;
  for(let j=i+1;j<6;j++)if(Math.abs(system[j][i])>Math.abs(system[pivot][i]))pivot=j;
  if(Math.abs(system[pivot][i])<1e-7)return null;
  [system[pivot],system[i]]=[system[i],system[pivot]];
  const row=system[i],scale=row[i];
  for(let j=i;j<7;j++)row[j]/=scale;
  for(let k=0;k<6;k++)if(k!==i){
   const factor=system[k][i];
   for(let j=i;j<7;j++)system[k][j]-=factor*row[j];
  }
 }
 const [a,b,c,d,e,f]=system.map(row=>row[6]);
 return (x,y)=>a+b*x+c*y+d*x*x+e*x*y+f*y*y;
}

function midpoint(a,b){
 return {
  point:a.point.clone().lerp(b.point,.5),
  weights:a.weights.map((weight,i)=>(weight+b.weights[i])*.5),
  uv:a.uv.map((value,i)=>(value+b.uv[i])*.5),
 };
}

export function smoothClothingDesignSupport(faces,anchor,width,height){
 const outward=anchor.normal;
 if(!outward||faces.length>2000)return;
 // On upright fabric, bridge in depth while keeping text and stripes level.
 const slope=outward.dot(anchor.upright);
 const upright=T.MathUtils.smoothstep(Math.abs(slope),.4,.75);
 const normal=outward.clone().addScaledVector(anchor.upright,-slope*(1-upright)).normalize();
 const origin=anchor.face,pose=origin.vertices.map(i=>origin.surface.points[i]);
 const rest=origin.vertices.map(i=>origin.surface.rest[i]);
 const originWeights=T.Triangle.getBarycoord(anchor.center,...rest,new T.Vector3());
 if(!originWeights)return;
 const center=pose[0].clone().multiplyScalar(originWeights.x)
  .addScaledVector(pose[1],originWeights.y).addScaledVector(pose[2],originWeights.z);
 const edge=pose[1].clone().sub(pose[0]).normalize(),across=origin.normal.clone().cross(edge);
 const bindEdge=rest[1].clone().sub(rest[0]).normalize(),bindAcross=origin.restNormal.clone().cross(bindEdge);
 const bindDirection=bindEdge.multiplyScalar(normal.dot(edge)).addScaledVector(bindAcross,normal.dot(across))
  .addScaledVector(origin.restNormal,normal.dot(origin.normal)).normalize();
 const right=edge.clone().addScaledVector(normal,-edge.dot(normal)).normalize(),up=normal.clone().cross(right);
 const scale=Math.max(width,height);
 const offset=new T.Vector3();
 function coordinates(point){
  offset.subVectors(point,center);
  return {x:offset.dot(right)/scale,y:offset.dot(up)/scale,depth:offset.dot(normal)};
 }
 const triangles=[],samples=[];
 const sign=origin.normal.dot(outward)>0?1:-1;
 let area=0,steepArea=0;
 for(const {face,vertices} of faces){
  const facing=face.normal.dot(outward)*sign;
  for(let i=1;i+1<vertices.length;i++){
   const corners=[vertices[0],vertices[i],vertices[i+1]];
   const [a,b,c]=corners.map(vertex=>coordinates(vertex.point));
   const weight=Math.abs((b.x-a.x)*(c.y-a.y)-(c.x-a.x)*(b.y-a.y));
   if(weight<1e-10)continue;
   triangles.push({face,vertices:corners});
   area+=weight;
   // Preserve cloth contact if the artwork wraps substantially around a seam.
   if(facing<.76){
    steepArea+=weight;
    continue;
   }
   for(const [u,v,w] of barycentricSamples)samples.push({
    x:u*a.x+v*b.x+w*c.x,y:u*a.y+v*b.y+w*c.y,
    depth:u*a.depth+v*b.depth+w*c.depth,weight:weight/3,
   });
  }
 }
 if(steepArea>area*.1)return;
 const depthAt=fitDepth(samples);
 if(!depthAt)return;
 const residual=Math.sqrt(samples.reduce((sum,{x,y,depth,weight})=>sum+(depth-depthAt(x,y))**2*weight,0)/(area-steepArea));
 const relief=T.MathUtils.smoothstep(residual,.00045,.0012);
 if(!relief)return;
 const step=Math.max(.012,scale/25),stepSquared=step*step;
 const supported=[],directions=new Map();
 const errors=new Map();
 let low=Infinity,high=-Infinity;
 while(triangles.length){
  const {face,vertices}=triangles.pop();
  const lengths=vertices.map((a,i)=>a.point.distanceToSquared(vertices[(i+1)%3].point));
  const length=Math.max(...lengths);
  if(length<=stepSquared){
   for(const vertex of vertices)if(!errors.has(vertex)){
    const {x,y,depth}=coordinates(vertex.point);
    const error=depth-depthAt(x,y);
    errors.set(vertex,error);
    low=Math.min(low,error);
    high=Math.max(high,error);
   }
   supported.push({face,vertices});
   continue;
  }
  // Both sides of a shared source edge split at the same positions.
  const index=lengths.indexOf(length),a=vertices[index],b=vertices[(index+1)%3],c=vertices[(index+2)%3];
  const middle=midpoint(a,b);
  triangles.push({face,vertices:[a,middle,c]},{face,vertices:[middle,b,c]});
  if(triangles.length+supported.length>12000)return;
 }
 if(high-low<1e-6)return;
 // Translate the smooth fit out to the cloth's highest point. Blend toward
 // it uniformly so the thickness limit cannot introduce a new hard edge.
 const limit=Math.min(maxLift,width*.035,height*.035);
 const strength=relief*Math.min(1,limit/(high-low));
 faces.length=0;
 for(const {face,vertices} of supported){
  if(!directions.has(face.surface)){
   const inverse=face.surface.local.clone().invert();
   directions.set(face.surface,bindDirection.clone().transformDirection(inverse));
  }
  const direction=directions.get(face.surface);
  faces.push({face,vertices:vertices.map(vertex=>{
   const lift=strength*(high-errors.get(vertex));
   return lift>1e-6?{...vertex,point:vertex.point.clone().addScaledVector(normal,lift),
    lift:direction.clone().multiplyScalar(lift).toArray()}:vertex;
  })});
 }
}
