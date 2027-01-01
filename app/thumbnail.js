import {propAttachmentBone} from './catalog.js';
import * as T from 'three';
import {DDSLoader} from 'three/addons/loaders/DDSLoader.js';
import {THUMBNAIL_WIDTH,THUMBNAIL_HEIGHT} from './thumbnail_key.js';
import {studioEnvironment,previewSurface} from './visual_materials.js';
import {findPreviewAsset} from './preview_companions.js';
import {measure} from './loading_metrics.js';

export const thumbnailRetryMarkup='<button type="button" class="thumbnail-retry" aria-label="Retry unavailable preview" title="Retry preview"><span aria-hidden="true">↻</span> Preview unavailable</button>';

function encodeThumbnail(canvas,asBlob){
 return new Promise((resolve,reject)=>{
  canvas.toBlob(blob=>{
   if(!blob){reject(Error('Could not encode thumbnail'));return;}
   if(asBlob){resolve(blob);return;}
   const reader=new FileReader();
   reader.onload=()=>resolve(reader.result);
   reader.onerror=()=>reject(reader.error);
   reader.readAsDataURL(blob);
  },'image/png');
 });
}

export async function withThumbnailDeadline(run,parent,timeout=25000){
 const controller=new AbortController(),signal=controller.signal;
 const abort=()=>controller.abort(parent.reason);
 if(parent?.aborted)abort();
 else parent?.addEventListener('abort',abort,{once:true});
 const timer=setTimeout(()=>controller.abort(new DOMException('Thumbnail generation timed out.','TimeoutError')),timeout);
 try{
  signal.throwIfAborted();
  const stopped=new Promise((_,reject)=>signal.addEventListener('abort',()=>reject(signal.reason),{once:true}));
  return await Promise.race([stopped,Promise.resolve().then(()=>run(signal))]);
 }finally{
  clearTimeout(timer);
  parent?.removeEventListener('abort',abort);
 }
}

export function saveThumbnail(api,key,png,signal){
 return measure('thumbnail.save',()=>api('thumbnail-cache-png',png,false,{binary:true,signal,headers:{'Content-Type':'image/png','X-Clothroom-Thumbnail':key}}));
}

// Keep a small tail of materials alive so the thumbnail context can reuse
// compiled shader programs. Geometry and skeletons are released immediately.
function retireMaterials(view,materials){
 const batches=view.thumbnailMaterialTail||=([]);const textures=new Set();let bytes=0;
 for(const material of new Set(materials))for(const value of Object.values(material))if(value?.isTexture&&!textures.has(value)){textures.add(value);const image=value.image;bytes+=(image?.width||image?.naturalWidth||256)*(image?.height||image?.naturalHeight||256)*4*4/3;}
 batches.push({materials,bytes});view.thumbnailMaterialBytes=(view.thumbnailMaterialBytes||0)+bytes;
 while(batches.length>8||view.thumbnailMaterialBytes>32*1024*1024){const old=batches.shift();view.thumbnailMaterialBytes-=old.bytes;view.disposeMaterials(old.materials,batches.flatMap(batch=>batch.materials));}
}

export async function renderThumbnail(view,item,assets,prepared=null,{signal,asBlob=false}={}){

 signal?.throwIfAborted();
 const asset=findPreviewAsset(assets,item.model,item.sourceName,item.sourceResource,true);
 if(!asset)throw Error('Missing thumbnail model');
 const reuse=(view.thumbnailMaterialTail||[]).flatMap(batch=>batch.materials);
 if(!prepared&&asset.name.toLowerCase().endsWith('.ydd'))prepared=await view.prewarmThumbnail(item,assets,signal);
 signal?.throwIfAborted();
 const model=prepared?await view.nativeModel(prepared,reuse):await view.loadModel(asset,assets,{...item,previewLod:'High',thumbnailRequested:true},signal),wrapper=new T.Group();wrapper.add(model);const resources=new Set();
 try{
  signal?.throwIfAborted();
  const replacement=findPreviewAsset(assets,item.texture);let texture=null;
  if(replacement){const url='/assets/'+replacement.id+'/'+encodeURIComponent(replacement.name);texture=await(replacement.name.toLowerCase().endsWith('.dds')?new DDSLoader():new T.TextureLoader()).loadAsync(url);texture.userData.assetURL=url;texture.colorSpace=T.SRGBColorSpace;texture.flipY=false;if(model.userData.native)texture.wrapS=texture.wrapT=T.RepeatWrapping;resources.add(texture);}
  signal?.throwIfAborted();
  let index=0;model.traverse(mesh=>{if(!mesh.isMesh)return;const edits=item.meshEdits?.[index++];if(edits?.length===mesh.geometry.attributes.position.array.length){mesh.geometry.attributes.position.array.set(edits);mesh.geometry.attributes.position.needsUpdate=true;mesh.geometry.computeVertexNormals();mesh.geometry.computeBoundingBox();mesh.geometry.computeBoundingSphere();}for(const material of(Array.isArray(mesh.material)?mesh.material:[mesh.material])){if(!material.userData.designLayer){material.color?.multiply(new T.Color(item.colour||'#ffffff'));if(texture)material.map=texture;previewSurface(material,item);}if(material.map)resources.add(material.map);}});
  let weighted=false;model.traverse(mesh=>{if(mesh.isSkinnedMesh)weighted=true;});if(item.component?.startsWith('p_')&&model.nativeSkeleton&&!weighted){const bone=propAttachmentBone(model.nativeSkeleton.bones,item.component);if(bone)model.quaternion.copy(bone.getWorldQuaternion(new T.Quaternion()));}
  wrapper.position.fromArray(item.fit?.position||[0,0,0]);wrapper.rotation.fromArray([...(item.fit?.rotation||[0,0,0]),'XYZ']);wrapper.scale.fromArray(item.fit?.scale||[1,1,1]);wrapper.updateMatrixWorld(true);
  const box=new T.Box3().setFromObject(wrapper);if(box.isEmpty())throw Error('Empty thumbnail model');const size=box.getSize(new T.Vector3()),center=box.getCenter(new T.Vector3()),camera=new T.PerspectiveCamera(40,THUMBNAIL_WIDTH/THUMBNAIL_HEIGHT,.01,100),distance=Math.max(size.y,size.x/camera.aspect,.1)*.5/Math.tan(T.MathUtils.degToRad(20))*(item.component?.startsWith('p_')||['teef','decl','task','berd'].includes(item.component)||item.slot==='accessories'?1.08:1.12);
  const angles={front:0,back:Math.PI,left:-Math.PI/2,right:Math.PI/2},angle=0+(angles[item.thumbnailView||'front']||0);camera.position.copy(center).add(new T.Vector3(Math.sin(angle)*distance,distance*.06,Math.cos(angle)*distance));camera.lookAt(center);
  signal?.throwIfAborted();
  const scene=new T.Scene();scene.add(wrapper,new T.HemisphereLight(0xffffff,0xb9b4a7,2));const key=new T.DirectionalLight(0xffffff,3);key.position.copy(camera.position).add(new T.Vector3(-1,2,0));scene.add(key);const fill=new T.DirectionalLight(0xdcecff,.65);fill.position.copy(camera.position).add(new T.Vector3(2,.5,0));scene.add(fill); if(!view.thumbnailRenderer){const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true,powerPreference:'high-performance'});renderer.setSize(THUMBNAIL_WIDTH,THUMBNAIL_HEIGHT);renderer.setPixelRatio(1);renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.3;view.thumbnailRenderer=renderer;view.thumbnailReflections=studioEnvironment(renderer);const backdrop=document.createElement('canvas');backdrop.width=256;backdrop.height=320;const ctx=backdrop.getContext('2d'),gradient=ctx.createRadialGradient(128,105,8,128,150,225);gradient.addColorStop(0,'#344961');gradient.addColorStop(1,'#17263b');ctx.fillStyle=gradient;ctx.fillRect(0,0,256,320);view.thumbnailBackdrop=new T.CanvasTexture(backdrop);view.thumbnailBackdrop.colorSpace=T.SRGBColorSpace;}scene.background=view.thumbnailBackdrop;scene.environment=view.thumbnailReflections.texture;await view.thumbnailRenderer.compileAsync(scene,camera);signal?.throwIfAborted();view.thumbnailRenderer.render(scene,camera);
  // toBlob snapshots the canvas before encoding it asynchronously.
  return {encoded:measure('thumbnail.encode',()=>encodeThumbnail(view.thumbnailRenderer.domElement,asBlob))};
 }finally{retireMaterials(view,view.dispose(model,{retainMaterials:true}));}
}
