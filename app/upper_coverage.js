import {Vector3} from 'three';

const gridSize=9;
const lower=.20;
const upper=.86;
const rowStep=(upper-lower)/(gridSize-1);
const tolerance=1e-7;

function solidMaterial(material){
 return material&&material.visible!==false&&!material.transparent&&!material.alphaTest&&
  (material.opacity??1)>=.98&&!material.userData?.designLayer;
}

// Removing the stock torso also removes its arms and hands. Certify that
// the imported piece actually encloses the central upper body before doing so.
export function coversUpperTorso(meshes,sourceToRoom,pelvis,shoulders){
 const height=shoulders.y-pelvis.y;
 if(height<.25||height>.78||![pelvis.x,pelvis.z,shoulders.x,shoulders.z,height].every(Number.isFinite))return false;
 const centerX=shoulders.x-pelvis.x,centerZ=shoulders.z-pelvis.z;
 const halfWidth=Math.min(.14,height*.23);
 const depth=Math.max(.03,height*.07);
 const columnStep=2*halfWidth/(gridSize-1);
 const coverage=new Uint8Array(gridSize*gridSize);
 let remaining=coverage.length;
 const point=new Vector3();
 for(const mesh of meshes){
  const {geometry,material}=mesh;
  const position=geometry?.attributes.position;
  if(mesh.visible===false||mesh.userData?.normalsOnly||mesh.userData?.designLayer||!position?.count)continue;
  const index=geometry.index,count=index?.count??position.count;
  const draw=geometry.drawRange;
  const ranges=geometry.groups.length?geometry.groups:[{start:0,count,materialIndex:0}];
  const draws=ranges.filter(range=>solidMaterial(Array.isArray(material)?material[range.materialIndex]:material));
  if(!draws.length)continue;
  const local=sourceToRoom.clone().multiply(mesh.matrixWorld);
  const positions=new Float64Array(position.count*3);
  for(let i=0;i<position.count;i++){
   point.fromBufferAttribute(position,i).applyMatrix4(local);
   // Use the pelvis-to-shoulder line as the origin of each row. This keeps
   // all rays fixed relative to the torso if the source leans slightly.
   const y=(point.y-pelvis.y)/height;
   positions[i*3]=(point.x-pelvis.x-centerX*y+halfWidth)/columnStep;
   positions[i*3+1]=(y-lower)/rowStep;
   positions[i*3+2]=point.z-pelvis.z-centerZ*y;
  }
  const at=i=>(index?index.getX(i):i)*3;
  for(const range of draws){
   const start=Math.max(draw.start,range.start),end=Math.min(draw.start+draw.count,range.start+range.count,count);
   for(let i=start;i+2<end;i+=3){
    const a=at(i),b=at(i+1),c=at(i+2);
    const x=positions[a],y=positions[a+1],z=positions[a+2];
    const bx=positions[b]-x,by=positions[b+1]-y,cx=positions[c]-x,cy=positions[c+1]-y;
    const area=bx*cy-by*cx;
    if(!Number.isFinite(area)||Math.abs(area)<1e-10)continue;
    const left=Math.max(0,Math.ceil(x+Math.min(0,bx,cx)-tolerance));
    const right=Math.min(gridSize-1,Math.floor(x+Math.max(0,bx,cx)+tolerance));
    const bottom=Math.max(0,Math.ceil(y+Math.min(0,by,cy)-tolerance));
    const top=Math.min(gridSize-1,Math.floor(y+Math.max(0,by,cy)+tolerance));
    for(let row=bottom;row<=top;row++)for(let column=left;column<=right;column++){
     const sample=row*gridSize+column;
     if(coverage[sample]===3)continue;
     const u=((column-x)*cy-(row-y)*cx)/area,v=(bx*(row-y)-by*(column-x))/area;
     if(u<-tolerance||v<-tolerance||u+v>1+tolerance)continue;
     const hit=z+u*(positions[b+2]-z)+v*(positions[c+2]-z);
     if(hit>=depth)coverage[sample]|=1;
     if(hit<=-depth)coverage[sample]|=2;
     if(coverage[sample]===3&&--remaining===0)return true;
    }
   }
  }
 }
 return false;
}
