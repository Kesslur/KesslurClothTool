import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';

registerHooks({resolve(specifier, context, next) {
 if(specifier==='three')return {url:new URL('../vendor/three.module.js',import.meta.url).href,shortCircuit:true};
 return next(specifier,context);
}});

const T=await import('three');
const {artworkFits,designAnchor,designSurface,projectClothingDesign}=await import('../app/clothing_design_projection.js');

// A curved sleeve made of three flat panels. The patch crosses two folds and a material seam.
const sleeve=new T.Group();
const foldAngle=Math.PI/4;
const section=[[-.04-.12*Math.cos(foldAngle),-.12*Math.sin(foldAngle)],[-.04,0],[.04,0],[.04+.12*Math.cos(foldAngle),-.12*Math.sin(foldAngle)]];
for(let i=0;i<section.length-1;i++){
 const [[left,z0],[right,z1]]=section.slice(i,i+2);
 const geometry=new T.BufferGeometry();
 geometry.setAttribute('position',new T.Float32BufferAttribute([
  left,-.12,z0, right,-.12,z1, right,.12,z1, left,.12,z0,
 ],3));
 geometry.setIndex([0,1,2,0,2,3]);
 geometry.computeVertexNormals();
 const mesh=new T.Mesh(geometry,new T.MeshBasicMaterial());
 mesh.userData.nativeSource=[0,0,i];
 mesh.material.userData.sourceLod='High';
 sleeve.add(mesh);
}
sleeve.updateMatrixWorld(true);

const surface=designSurface(sleeve);
const width=.168,aspect=2,height=width/aspect;
const target=new T.Vector3(.003,.013,0);
const fullArtwork={width:20,height:12,visible:Array.from({length:240},(_,i)=>i)};

function fitFrom(cameraX, currentSurface=surface){
 const camera=new T.PerspectiveCamera(45,1,.01,20);
 const point=target.clone().applyMatrix4(sleeve.matrixWorld);
 camera.position.copy(point).add(new T.Vector3(cameraX,0,.48));
 camera.lookAt(point);
 camera.updateMatrixWorld(true);
 const ray=new T.Raycaster();
 ray.setFromCamera(new T.Vector2(),camera);
 const [hit]=ray.intersectObjects(sleeve.children);
 assert.equal(hit.object,sleeve.children[1]);
 return projectClothingDesign(designAnchor(currentSurface,hit,camera),width,aspect,0);
}

for(const x of [0,.41,-.41]){
 const projection=fitFrom(x);
 assert.equal(projection.surfaces.length,3,'the patch should cross both folds');
 assert.ok(artworkFits(projection,fullArtwork),'the artwork should still fit when placed from an oblique angle');
 for(let offset=0;offset<projection.positions.length;offset+=9){
  const uvOffset=offset/3*2;
  for(let i=0;i<3;i++){
   const j=(i+1)%3;
   const a=new T.Vector3().fromArray(projection.positions,offset+3*i);
   const b=new T.Vector3().fromArray(projection.positions,offset+3*j);
   const du=projection.uvs[uvOffset+2*i]-projection.uvs[uvOffset+2*j];
   const dv=projection.uvs[uvOffset+2*i+1]-projection.uvs[uvOffset+2*j+1];
   const edge=Math.hypot(du*width,dv*height);
   if(edge<1e-6)continue;
   const stretch=a.distanceTo(b)/edge;
   assert.ok(Math.abs(stretch-1)<.035,`folded sleeve stretched artwork by ${stretch.toFixed(3)}× from x=${x}`);
  }
 }
}

// On a pitched sleeve, pure surface distances can bow a stripe's world-space
// height where it crosses a fold. Restrict that bow while retaining contact.
sleeve.rotation.x=.40;
sleeve.updateMatrixWorld(true);
const pitched=fitFrom(.25,designSurface(sleeve));
const stripeHeights=[];
for(let offset=0;offset<pitched.positions.length;offset+=9){
 const uvOffset=offset/3*2;
 for(let i=0;i<3;i++){
  const j=(i+1)%3;
  const a=pitched.uvs[uvOffset+2*i+1],b=pitched.uvs[uvOffset+2*j+1];
  if((a-.5)*(b-.5)>=0)continue;
  const fraction=(.5-a)/(b-a);
  const u=T.MathUtils.lerp(pitched.uvs[uvOffset+2*i],pitched.uvs[uvOffset+2*j],fraction);
  const from=new T.Vector3().fromArray(pitched.positions,offset+3*i);
  const to=new T.Vector3().fromArray(pitched.positions,offset+3*j);
  stripeHeights.push([u,from.lerp(to,fraction).applyMatrix4(sleeve.matrixWorld).y]);
 }
}
assert.ok(stripeHeights.length>3);
stripeHeights.sort((a,b)=>a[0]-b[0]);
const [start,end]=[stripeHeights[0][1],stripeHeights.at(-1)[1]];
const bow=Math.max(...stripeHeights.map(([u,y])=>Math.abs(y-T.MathUtils.lerp(start,end,u))));
assert.ok(bow<.007,`the center stripe bowed ${Math.round(bow*1000)} mm across the folds`);

// A shallow crease under an embroidered patch should be bridged smoothly.
// Keep the result close to the source cloth and save the same offset in native coordinates.
const creased=new T.Group();
const cloth=new T.Group();
cloth.rotation.x=-Math.PI/2;
creased.add(cloth);
const profile=[[-.09,-.009],[-.045,-.003],[-.022,0],[0,.003],[.017,-.0015],[.04,-.003],[.09,-.009]];
const vertices=profile.flatMap(([x,z])=>[x,-z,-.09,x,-z,.09]);
const geometry=new T.BufferGeometry();
geometry.setAttribute('position',new T.Float32BufferAttribute(vertices,3));
geometry.setIndex(profile.slice(1).flatMap((_,i)=>[2*i,2*i+2,2*i+3,2*i,2*i+3,2*i+1]));
geometry.computeVertexNormals();
const garment=new T.Mesh(geometry,new T.MeshBasicMaterial());
garment.userData.nativeSource=[0,0,0];
garment.material.userData.sourceLod='High';
cloth.add(garment);
creased.updateMatrixWorld(true);
const camera=new T.PerspectiveCamera(45,1,.01,20);
camera.position.set(0,0,.5);
camera.lookAt(0,0,0);
camera.updateMatrixWorld(true);
const ray=new T.Raycaster();
ray.setFromCamera(new T.Vector2(),camera);
const [hit]=ray.intersectObject(garment);
const shallowSurface=designSurface(creased);
const shallowAnchor=designAnchor(shallowSurface,hit,camera);
const shallow=projectClothingDesign(shallowAnchor,.12,1,0);
const conforming=projectClothingDesign(shallowAnchor,.12,1,0,false);
assert.ok(artworkFits(shallow,fullArtwork));
assert.ok(artworkFits(conforming,fullArtwork));
assert.ok(conforming.surfaces.every(surface=>surface.faces.every(face=>face.vertices.every(vertex=>!vertex.lift))));
const displacements=shallow.surfaces.flatMap(surface=>surface.faces.flatMap(face=>face.vertices.map(vertex=>vertex.lift).filter(Boolean)));
assert.ok(displacements.length>20,'a shallow crease should get a subdivided backing');
assert.ok(displacements.every(lift=>Math.hypot(...lift)<=.004501),'the backing must stay within 4.5 mm of the cloth');
assert.ok(displacements.every(lift=>lift[1]<0),'lift must follow the outward direction in native coordinates');

const pointsAlongStripe=[];
let cursor=0;
for(const patch of shallow.surfaces)for(const face of patch.faces){
 const source=shallowSurface.meshes.get(garment).faces[face.triangle];
 for(let i=0;i<3;i++){
  const {uv,weights,lift}=face.vertices[i];
  const point=new T.Vector3();
  source.vertices.forEach((vertex,j)=>point.addScaledVector(source.surface.points[vertex],weights[j]));
  const raised=point.clone();
  if(lift)raised.add(new T.Vector3().fromArray(lift).applyMatrix3(new T.Matrix3().setFromMatrix4(cloth.matrix)));
  const preview=new T.Vector3().fromArray(shallow.positions,cursor);
  cursor+=3;
  assert.ok(preview.distanceTo(raised)<1e-7,'preview matches the offset sent for saving');
  pointsAlongStripe.push({uv,point,raised});
 }
}
function stripe(positions){
 const sample=[];
 for(let n=0;n<=48;n++){
  const u=n/48,v=.5;
  for(let i=0;i<pointsAlongStripe.length;i+=3){
   const [a,b,c]=pointsAlongStripe.slice(i,i+3);
   const triangle=new T.Triangle(...[a,b,c].map(vertex=>new T.Vector3(...vertex.uv,0)));
   const weights=triangle.getBarycoord(new T.Vector3(u,v,0),new T.Vector3());
   if(!weights||Math.min(...weights.toArray())< -1e-6)continue;
   sample.push(a[positions].clone().multiplyScalar(weights.x).addScaledVector(b[positions],weights.y).addScaledVector(c[positions],weights.z));
   break;
  }
 }
 assert.equal(sample.length,49);
 const edges=sample.slice(1).map((point,i)=>point.clone().sub(sample[i]));
 return Math.max(...edges.slice(1).map((edge,i)=>edge.angleTo(edges[i])));
}
assert.ok(stripe('raised')<stripe('point')*.8,'a shallow backing should soften the sharp turn in a straight printed line');
console.log('Embedded artwork retains its scale over deep folds and gently bridges shallow creases.');
