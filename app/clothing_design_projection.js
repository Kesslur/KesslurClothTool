import * as T from 'three';
import {smoothClothingDesignSupport} from './clothing_design_support.js';

// Join duplicated bind vertices at material and UV seams.
const seamKey=point=>point.toArray().map(value=>Math.round(value*10000)).join(',');
const edgeKey=(a,b)=>a<b?`${a}/${b}`:`${b}/${a}`;
const areaNormal=([a,b,c])=>b.clone().sub(a).cross(c.clone().sub(a));

export function designSurface(group,ignoredMesh){
 const inverse=group.matrixWorld.clone().invert();
 const meshes=new Map(),edges=new Map(),atVertex=new Map();
 group.traverseVisible(mesh=>{
  const index=mesh.geometry?.index,position=mesh.geometry?.attributes.position;
  if(!mesh.isMesh||mesh===ignoredMesh||mesh.userData.designLayer||mesh.userData.normalsOnly||!mesh.userData.nativeSource||!index||!position)return;
  const local=inverse.clone().multiply(mesh.matrixWorld);
  const points=Array.from({length:position.count},(_,i)=>mesh.getVertexPosition(i,new T.Vector3()).applyMatrix4(local));
  const rest=Array.from({length:position.count},(_,i)=>new T.Vector3().fromBufferAttribute(position,i).applyMatrix4(local));
  const keys=rest.map(seamKey),faces=[];
  const surface={mesh,points,rest,faces,local};
  meshes.set(mesh,surface);
  for(let i=0;i<index.count;i+=3){
   const vertices=[index.getX(i),index.getX(i+1),index.getX(i+2)];
   const poseArea=areaNormal(vertices.map(vertex=>points[vertex]));
   const restArea=areaNormal(vertices.map(vertex=>rest[vertex]));
   const face={surface,vertices,normal:poseArea.clone().normalize(),restNormal:restArea.clone().normalize(),
    poseArea,triangle:i/3,edges:[],keys:vertices.map(vertex=>keys[vertex])};
   faces.push(face);
   for(let j=0;j<3;j++){
    const one=face.keys[j],two=face.keys[(j+1)%3],key=edgeKey(one,two);
    if(!atVertex.has(one))atVertex.set(one,[]);
    atVertex.get(one).push(face);
    if(!edges.has(key))edges.set(key,[]);
    const edge=edges.get(key);
    edge.push({face,corner:j});
    face.edges.push(edge);
   }
  }
 });
 return {group,meshes,atVertex};
}

export function designAnchor(surface,hit,camera){
 const face=surface.meshes.get(hit.object)?.faces[hit.faceIndex];
 if(!face||!face.normal.lengthSq()||!face.restNormal.lengthSq())return null;
 const inverse=surface.group.matrixWorld.clone().invert(),center=hit.point.clone().applyMatrix4(inverse);
 const posed=face.vertices.map(vertex=>face.surface.points[vertex]);
 const rest=face.vertices.map(vertex=>face.surface.rest[vertex]);
 const barycentric=T.Triangle.getBarycoord(center,...posed,new T.Vector3());
 if(!barycentric)return null;
 const weights=barycentric.toArray(),restCenter=new T.Vector3(),smooth=new T.Vector3();
 for(let i=0;i<3;i++){
  restCenter.addScaledVector(rest[i],weights[i]);
  const corner=new T.Vector3();
  for(const neighbor of surface.atVertex.get(face.keys[i]))if(neighbor.normal.dot(face.normal)>.5)corner.add(neighbor.poseArea);
  smooth.addScaledVector(corner.normalize(),weights[i]);
 }
 if(!smooth.lengthSq())smooth.copy(face.normal);
 smooth.normalize();
 const eye=camera.getWorldPosition(new T.Vector3()).applyMatrix4(inverse);
 const sign=face.normal.dot(eye.sub(center))>=0?1:-1;
 smooth.multiplyScalar(sign);
 const viewRight=new T.Vector3().setFromMatrixColumn(camera.matrixWorld,0).transformDirection(inverse);
 const viewUp=new T.Vector3().setFromMatrixColumn(camera.matrixWorld,1).transformDirection(inverse);
 // The camera controls clocking only, so an oblique view cannot stretch the artwork.
 const poseRight=viewRight.clone().addScaledVector(smooth,-viewRight.dot(smooth)).add(viewUp.cross(smooth)).normalize();
 if(!poseRight.lengthSq())return null;
 const poseNormal=face.normal.clone().multiplyScalar(sign);
 poseRight.applyQuaternion(new T.Quaternion().setFromUnitVectors(smooth,poseNormal));
 const lengths=rest.map((point,i)=>point.distanceToSquared(rest[(i+1)%3]));
 const longest=lengths.indexOf(Math.max(...lengths));
 const edge=corners=>corners[(longest+1)%3].clone().sub(corners[longest]).normalize();
 const posedEdge=edge(posed),restEdge=edge(rest),normal=face.restNormal.clone().multiplyScalar(sign);
 if(!posedEdge.lengthSq()||!restEdge.lengthSq())return null;
 const posedAcross=poseNormal.clone().cross(posedEdge),restAcross=normal.clone().cross(restEdge);
 const right=restEdge.multiplyScalar(poseRight.dot(posedEdge)).addScaledVector(restAcross,poseRight.dot(posedAcross)).normalize();
 const upright=new T.Vector3(0,1,0).transformDirection(inverse);
 return {face,center:restCenter,right,up:normal.cross(right),upright,normal:smooth};
}

function clip(polygon,distance){
 const result=[];
 let previous=polygon.at(-1),before=distance(previous.coords);
 for(const current of polygon){
  const after=distance(current.coords);
  if((before<0&&after>0)||(before>0&&after<0)){
   const fraction=before/(before-after);
   const mix=(a,b)=>a.map((value,i)=>T.MathUtils.lerp(value,b[i],fraction));
   result.push({coords:mix(previous.coords,current.coords),weights:mix(previous.weights,current.weights),
    point:previous.point.clone().lerp(current.point,fraction)});
  }
  if(after>=0)result.push(current);
  previous=current;
  before=after;
 }
 return result;
}

const side=(a,b,c)=>(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);

function distanceToEdge(a,b){
 const dx=b.x-a.x,dy=b.y-a.y,length=dx*dx+dy*dy;
 const fraction=length?T.MathUtils.clamp(-(a.x*dx+a.y*dy)/length,0,1):0;
 return (a.x+dx*fraction)**2+(a.y+dy*fraction)**2;
}

function pushRim(rim,entry){
 let index=rim.length;
 rim.push(entry);
 while(index){
  const parent=(index-1)>>1;
  if(rim[parent].priority<=entry.priority)break;
  rim[index]=rim[parent];
  index=parent;
 }
 rim[index]=entry;
}

function popRim(rim){
 const first=rim[0],last=rim.pop();
 if(!rim.length)return first;
 let index=0;
 while(index*2+1<rim.length){
  const left=index*2+1,right=left+1;
  const child=right<rim.length&&rim[right].priority<rim[left].priority?right:left;
  if(rim[child].priority>=last.priority)break;
  rim[index]=rim[child];
  index=child;
 }
 rim[index]=last;
 return first;
}

function develop(anchor,radius){
 const origin=anchor.face,coordinates=new Map(),rim=[],faces=[],checked=new Set(),extent=radius*radius;
 for(let i=0;i<3;i++){
  const offset=origin.surface.rest[origin.vertices[i]].clone().sub(anchor.center);
  coordinates.set(origin.keys[i],new T.Vector2(offset.dot(anchor.right),offset.dot(anchor.up)));
 }
 const handedness=Math.sign(side(...origin.keys.map(key=>coordinates.get(key))));
 const enqueue=face=>{
  checked.add(face);
  faces.push(face);
  for(let corner=0;corner<3;corner++){
   const first=face.keys[corner],second=face.keys[(corner+1)%3];
   const a=coordinates.get(first),b=coordinates.get(second),priority=distanceToEdge(a,b);
   if(priority>extent||a.distanceToSquared(b)<1e-14)continue;
   let continuation,bestScore=-Infinity;
   for(const neighbor of face.edges[corner]){
    const next=neighbor.face,j=neighbor.corner;
    // Reversed shared edges and nearby exterior normals keep overlapping lining
    // and back surfaces out of the chart without clipping at the view silhouette.
    const turn=next.restNormal.dot(face.restNormal);
    if(next.keys[j]!==second||next.keys[(j+1)%3]!==first||turn<.2||next.restNormal.dot(origin.restNormal)<-.15)continue;
    const posedA=face.surface.points[face.vertices[corner]],posedB=face.surface.points[face.vertices[(corner+1)%3]];
    if(posedA.distanceToSquared(next.surface.points[next.vertices[(j+1)%3]])>9e-6
       ||posedB.distanceToSquared(next.surface.points[next.vertices[j]])>9e-6)continue;
    // A welded edge can have coincident shells. Follow the same shell first, then
    // use the closest orientation when crossing an open material or UV seam.
    const sameMesh=next.surface===face.surface;
    const originalEdge=sameMesh&&next.vertices[j]===face.vertices[(corner+1)%3]&&next.vertices[(j+1)%3]===face.vertices[corner];
    const score=turn+(originalEdge?4:sameMesh?2:0);
    if(score>bestScore){continuation=neighbor;bestScore=score;}
   }
   if(continuation&&!checked.has(continuation.face))pushRim(rim,{a,b,previous:coordinates.get(face.keys[(corner+2)%3]),
    next:continuation.face,j:continuation.corner,priority});
  }
 };
 enqueue(origin);
 while(rim.length){
  const {a,b,previous,next,j}=popRim(rim);
  if(checked.has(next))continue;
  const third=next.keys[(j+2)%3];
  let c=coordinates.get(third);
  if(!c){
   const start=next.surface.rest[next.vertices[(j+1)%3]],end=next.surface.rest[next.vertices[j]],point=next.surface.rest[next.vertices[(j+2)%3]];
   const edge=end.clone().sub(start),length=edge.length();
   if(length<1e-7)continue;
   const delta=point.clone().sub(start),along=delta.dot(edge)/length;
   const cross=Math.sqrt(Math.max(0,delta.lengthSq()-along*along));
   const flat=b.clone().sub(a),perpendicular=new T.Vector2(-flat.y,flat.x).normalize();
   c=a.clone().addScaledVector(flat,along/length).addScaledVector(perpendicular,side(a,b,previous)>0?-cross:cross);
  }
  if(handedness*side(b,a,c)<=1e-12){checked.add(next);continue;}
  coordinates.set(third,c);
  enqueue(next);
 }
 relaxChart(faces,coordinates,new Set(origin.keys));
 return {coordinates,faces:faces.filter(face=>handedness*side(...face.keys.map(key=>coordinates.get(key)))>1e-12)};
}

function relaxChart(faces,coordinates,fixed){
 const edges=new Map();
 for(const face of faces)for(let i=0;i<3;i++){
  const j=(i+1)%3,a=face.keys[i],b=face.keys[j],key=edgeKey(a,b);
  if(!edges.has(key))edges.set(key,{a,b,length:face.surface.rest[face.vertices[i]].distanceTo(face.surface.rest[face.vertices[j]])});
 }
 // A developable patch needs no adjustment. On doubly curved fabric distribute
 // loop closure over neighboring edges instead of placing it on one seam.
 const offset=new T.Vector2();
 for(let step=0;step<5;step++){
  const movement=new Map();
  for(const {a,b,length} of edges.values()){
   offset.subVectors(coordinates.get(b),coordinates.get(a));
   const flat=offset.length();
   if(flat<1e-8)continue;
   const change=T.MathUtils.clamp((flat-length)/flat,-.35,.35);
   for(const [key,direction] of [[a,1],[b,-1]])if(!fixed.has(key)){
    if(!movement.has(key))movement.set(key,{delta:new T.Vector2(),count:0});
    const move=movement.get(key);
    move.delta.addScaledVector(offset,change*direction);
    move.count++;
   }
  }
  for(const [key,{delta,count}] of movement)coordinates.get(key).addScaledVector(delta,.5/count);
 }
}

function straightenAcrossFolds(anchor,coordinates,faces,height){
 const origin=anchor.face;
 const [a,b,c]=origin.keys.map(key=>coordinates.get(key));
 const [h0,h1,h2]=origin.vertices.map(vertex=>origin.surface.points[vertex].dot(anchor.upright));
 const determinant=side(a,b,c);
 if(Math.abs(determinant)<1e-12)return;
 // Match the posed seed triangle exactly. Only bends outside it contribute a
 // correction, measured as height in the model's upright world frame.
 const horizontal=((h1-h0)*(c.y-a.y)-(h2-h0)*(b.y-a.y))/determinant;
 const vertical=((b.x-a.x)*(h2-h0)-(c.x-a.x)*(h1-h0))/determinant;
 let weight=.88*T.MathUtils.smoothstep(Math.abs(vertical),.25,.8);
 if(!weight)return;
 const originHeight=h0-horizontal*a.x-vertical*a.y;
 const deltas=new Map(),limit=height*.3;
 for(const face of faces)for(let i=0;i<3;i++){
  const key=face.keys[i];
  if(deltas.has(key))continue;
  const point=face.surface.points[face.vertices[i]],coord=coordinates.get(key);
  const measured=(point.dot(anchor.upright)-originHeight-horizontal*coord.x)/vertical;
  const delta=measured-coord.y;
  deltas.set(key,delta/Math.hypot(1,delta/limit));
 }
 // Keep text and edges from folding over themselves on unusually sharp or
 // irregular garment triangles. All incident faces retain one shared UV.
 for(const face of faces){
  const [p,q,r]=face.keys.map(key=>coordinates.get(key));
  const [dp,dq,dr]=face.keys.map(key=>deltas.get(key));
  const area=side(p,q,r);
  if(Math.abs(area)<1e-7)continue;
  const change=((q.x-p.x)*(dr-dp)-(r.x-p.x)*(dq-dp))*Math.sign(area);
  if(change<0)weight=Math.min(weight,.75*Math.abs(area)/-change);
 }
 for(const [key,delta] of deltas)coordinates.get(key).y+=delta*weight;
}

export function projectClothingDesign(anchor,width,aspect,angle,smooth=true){
 const height=width/aspect;
 const {coordinates,faces}=develop(anchor,Math.hypot(width,height)*.6+.015);
 straightenAcrossFolds(anchor,coordinates,faces,height);
 const cosine=Math.cos(angle),sine=Math.sin(angle);
 const planes=[c=>c[0],c=>1-c[0],c=>c[1],c=>1-c[1]];
 const projectedFaces=[];
 for(const face of faces){
  const points=face.vertices.map(vertex=>face.surface.points[vertex]);
  let polygon=points.map((point,j)=>{
   const {x,y}=coordinates.get(face.keys[j]);
   return {point,coords:[.5+(x*cosine-y*sine)/width,.5-(x*sine+y*cosine)/height],
    weights:[Number(j===0),Number(j===1),Number(j===2)]};
  });
  for(const plane of planes){
   polygon=clip(polygon,plane);
   if(polygon.length<3)break;
  }
  if(polygon.length<3)continue;
  const vertices=polygon.map(({point,weights,coords})=>({point:point.clone(),weights,uv:coords.map(value=>T.MathUtils.clamp(value,0,1))}));
  projectedFaces.push({face,vertices});
 }
 if(smooth)smoothClothingDesignSupport(projectedFaces,anchor,width,height);
 const patches=new Map(),positions=[],uvs=[];
 for(const {face,vertices} of projectedFaces){
  const {mesh}=face.surface;
  if(!patches.has(mesh))patches.set(mesh,{geometry:mesh.userData.nativeSource,lod:mesh.material.userData.sourceLod,faces:[]});
  const native=vertices.map(({weights,uv,lift})=>({weights,uv,...(Array.isArray(lift)&&lift.length===3&&lift.every(Number.isFinite)?{lift}:{})}));
  patches.get(mesh).faces.push({triangle:face.triangle,vertices:native});
  for(let j=1;j+1<vertices.length;j++)for(const k of [0,j,j+1]){
   positions.push(...vertices[k].point.toArray());
   uvs.push(...vertices[k].uv);
  }
 }
 return {surfaces:[...patches.values()],positions,uvs};
}

export function artworkCoverage(image){
 const canvas=document.createElement('canvas'),width=canvas.width=24,height=canvas.height=24;
 const context=canvas.getContext('2d');
 context.drawImage(image,0,0,width,height);
 const data=context.getImageData(0,0,width,height).data,visible=[];
 for(let i=0;i<width*height;i++)if(data[4*i+3]>=24)visible.push(i);
 return {width,height,visible};
}

export function artworkFits(projection,{width,height,visible}){
 if(!projection?.positions.length)return false;
 const coverage=new Uint8Array(width*height),uv=projection.uvs;
 for(let i=0;i<uv.length;i+=6){
  const [ax,ay,bx,by,cx,cy]=uv.slice(i,i+6);
  const area=(bx-ax)*(cy-ay)-(by-ay)*(cx-ax);
  if(Math.abs(area)<1e-10)continue;
  const left=Math.floor(Math.min(ax,bx,cx)*width),right=Math.min(width-1,Math.floor(Math.max(ax,bx,cx)*width));
  const top=Math.floor(Math.min(ay,by,cy)*height),bottom=Math.min(height-1,Math.floor(Math.max(ay,by,cy)*height));
  for(let y=top;y<=bottom;y++)for(let x=left;x<=right;x++){
   const dx=(x+.5)/width-ax,dy=(y+.5)/height-ay;
   const a=(dx*(cy-ay)-dy*(cx-ax))/area,b=((bx-ax)*dy-(by-ay)*dx)/area;
   if(a>=-1e-6&&b>=-1e-6&&a+b<=1.000001)coverage[y*width+x]=1;
  }
 }
 let missing=0;
 const tolerance=Math.floor(visible.length*.015);
 for(const pixel of visible)if(!coverage[pixel]&&++missing>tolerance)return false;
 return true;
}
