async()=>{
 const T=await import('three'),{installRenderExpressions}=await import('/app/render_expressions.js');
 const scene=new T.Scene(),group=new T.Group(),bone=new T.Bone();scene.add(group);group.rotation.x=-Math.PI/2;group.add(bone);scene.updateMatrixWorld(true);
 const skeleton=new T.Skeleton([bone]);skeleton.calculateInverses();
 const geometry=new T.BufferGeometry();geometry.setAttribute('position',new T.Float32BufferAttribute([0,0,0,1,0,0,0,1,0],3));geometry.setAttribute('skinIndex',new T.Uint16BufferAttribute(new Array(12).fill(0),4));geometry.setAttribute('skinWeight',new T.Float32BufferAttribute([1,0,0,0,1,0,0,0,1,0,0,0],4));
 const skin=new T.SkinnedMesh(geometry,new T.MeshBasicMaterial());group.add(skin);scene.updateMatrixWorld(true);skin.bind(skeleton,skin.matrixWorld);
 const rigid=new T.Mesh(geometry,new T.MeshBasicMaterial());group.add(rigid);
 const clothGeometry=geometry.clone(),cloth=new T.Mesh(clothGeometry,new T.MeshBasicMaterial());group.userData.native=true;group.add(cloth);
 cloth.userData.clothBindings={ids:[1,2,255,0,1,2,255,0,1,2,255,0],weights:[0,0,1,.5,0,0,1,.5,0,0,1,.5]};
 installRenderExpressions(group,skeleton);
 let maximumError=0;
 for(const lift of [0,.05,.1,.2,.2,0,.1,0])for(let frame=0;frame<4;frame++){
  scene.userData.gtaHeelOffset=lift;scene.updateMatrixWorld(true);rigid.updateWorldMatrix(true,false);skeleton.update();
  const point=skin.localToWorld(skin.getVertexPosition(0,new T.Vector3())),palette=new T.Vector3().applyMatrix4(new T.Matrix4().fromArray(skeleton.boneMatrices));
  const error=Math.max(Math.abs(point.y-lift),Math.abs(palette.y-lift),Math.abs(rigid.matrixWorld.elements[13]-lift),Math.abs(bone.getWorldPosition(new T.Vector3()).y));maximumError=Math.max(error,maximumError);
 }
 const {ClothPreview}=await import('/app/cloth_physics.js');bone.userData.tag=42;
 const room={scene,world:scene,character:group,skeleton,bones:[bone],boneMap:{},clothEnabled:true},simulation=new ClothPreview(room,group,{points:[[0,0,0],[1,0,0],[0,1,0]],weights:[[1],[1],[1]],joints:[[42],[42],[42]],mobility:[0,0,0],constraints:[]});
 for(const lift of [0,.1,.1,0]){scene.userData.gtaHeelOffset=lift;simulation.update(1/60);cloth.updateWorldMatrix(true,false);const point=cloth.localToWorld(cloth.getVertexPosition(0,new T.Vector3()));maximumError=Math.max(maximumError,Math.abs(point.y-lift));}
 clothGeometry.dispose();cloth.material.dispose();geometry.dispose();skin.material.dispose();rigid.material.dispose();skeleton.dispose();
 if(maximumError>1e-6)throw Error('Heel expression drift between rendered skin, CPU vertices, props or source bones: '+maximumError);
 return {maximumError,repeatedTransitions:true};
}
