import * as T from 'three';

function heelOffset(object){
 let parent=object;while(parent&&!parent.isScene)parent=parent.parent;
 return parent?.userData.gtaHeelOffset||0;
}

// GTA's heel expression shifts the rendered skin palette, while bone queries
// continue to report the unshifted animation pose. Keep that distinction here.
export function installRenderExpressions(group,skeleton){
 const update=skeleton.update.bind(skeleton);
 skeleton.update=()=>{update();const lift=heelOffset(group);if(lift)for(let i=13;i<skeleton.boneMatrices.length;i+=16)skeleton.boneMatrices[i]+=lift;};
 group.traverse(mesh=>{
  if(!mesh.isMesh)return;
  if(mesh.isSkinnedMesh){
   const apply=mesh.applyBoneTransform.bind(mesh),inverse=new T.Matrix3(),direction=new T.Vector3();
   mesh.applyBoneTransform=(index,point)=>{apply(index,point);const lift=heelOffset(mesh);if(lift){inverse.setFromMatrix4(mesh.matrixWorld).invert();direction.set(0,lift,0).applyMatrix3(inverse);point.add(direction);}return point;};
  }else{
   let applied=0;
   for(const method of ['updateMatrixWorld','updateWorldMatrix']){
    const original=mesh[method].bind(mesh);
    mesh[method]=(...args)=>{mesh.matrixWorld.elements[13]-=applied;applied=0;original(...args);applied=heelOffset(mesh);mesh.matrixWorld.elements[13]+=applied;};
   }
  }
 });
}
