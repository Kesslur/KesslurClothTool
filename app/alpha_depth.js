// Blended GTA clothing can contain solid, overlapping hardware (badges/buttons).
// Reserve depth for its fully opaque pixels before blending its visible surface.
// Do not add helper meshes: skinning, editing, mesh counts and exports stay intact.
const depths=new WeakMap();
function disposeDepth(event){const source=event.target,depth=depths.get(source);depths.delete(source);source.removeEventListener('dispose',disposeDepth);depth?.dispose();}
function beforeRender(renderer,scene,camera,geometry,material,group){
 if(!material?.transparent||material.depthWrite||material.opacity<.999||material.userData.shader!=='ped_alpha'||!material.colorWrite)return;
 let depth=depths.get(material);
 if(!depth){depth=material.clone();depths.set(material,depth);material.addEventListener('dispose',disposeDepth);}
 // Retain the original shader's UV transforms, alpha scale and skinning inputs.
 depth.copy(material);depth.transparent=false;depth.colorWrite=false;depth.depthWrite=true;depth.alphaTest=.999;depth.alphaToCoverage=false;depth.forceSinglePass=true;depth.needsUpdate=true;
 this.modelViewMatrix.multiplyMatrices(camera.matrixWorldInverse,this.matrixWorld);this.normalMatrix.getNormalMatrix(this.modelViewMatrix);
 depth.onBeforeRender(renderer,scene,camera,geometry,this,group);
 renderer.renderBufferDirect(camera,scene,geometry,depth,this,group);
}
export function installAlphaDepth(mesh){
 const previous=mesh.onBeforeRender;if(previous?.gtaAlphaDepth)return;
 mesh.onBeforeRender=function(...args){previous?.apply(this,args);beforeRender.apply(this,args);};mesh.onBeforeRender.gtaAlphaDepth=true;
}
