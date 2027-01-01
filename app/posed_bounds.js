import {Box3,Vector3} from 'three';
// Imported skinned meshes use detached bindings. Cached rest-pose boxes miss posed vertices.
export function posedBounds(root,camera=null){
 const box=new Box3(),point=new Vector3();
 if(!root)return box;
 root.updateWorldMatrix(true,true);
 camera?.updateWorldMatrix(true,false);
 root.traverseVisible(mesh=>{
  if(!mesh.isMesh||mesh.userData.normalsOnly)return;
  mesh.onBeforeRender?.();
  mesh.skeleton?.update();
  const position=mesh.geometry?.attributes.position;
  if(!position)return;
  for(let i=0;i<position.count;i++){
   mesh.getVertexPosition(i,point);
   mesh.localToWorld(point);
   if(camera){
    point.applyMatrix4(camera.matrixWorldInverse);
    if(point.z>=-camera.near)continue;
    point.applyMatrix4(camera.projectionMatrix);
   }
   box.expandByPoint(point);
  }
 });
 return box;
}
