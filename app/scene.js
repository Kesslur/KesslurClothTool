import {propAttachmentBone} from './catalog.js';
import {installViewNavigation} from './view_navigation.js';
import {installAlphaDepth} from './alpha_depth.js';
import {installSkinRenderer} from './skin_lighting.js';
import {installRenderExpressions} from './render_expressions.js';
import {NativeStandardMaterial,NativePhysicalMaterial} from './game_material.js';
import {posedBounds} from './posed_bounds.js';
import {workProgress} from './work_progress.js';
import {findLocalModelCompanion,findPreviewAsset,previewCompanions} from './preview_companions.js';
import {measure} from './loading_metrics.js';
import {PreviewCache} from './preview_cache.js';
import {hairNormals} from './hair_normals.js';
import {loadNativeAsset} from './preview_packet.js';
import {decodedImage} from './image_cache.js';
import {matchBodySkin} from './skin_matching.js';
import {loadModelFormat} from './model_formats.js';
import {ClothPreview} from './cloth_physics.js';
import * as T from 'three';
import {createStudioBackdrop,loadWardrobe,setRoomLighting} from './room.js';
import {renderThumbnail,withThumbnailDeadline} from './thumbnail.js';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {TransformControls} from 'three/addons/controls/TransformControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {OBJLoader} from 'three/addons/loaders/OBJLoader.js';
import {GLTFExporter} from 'three/addons/exporters/GLTFExporter.js';
import {DDSLoader} from 'three/addons/loaders/DDSLoader.js';
import {studioEnvironment,surfaceSettings,previewSurface} from './visual_materials.js';
import {clone} from 'three/addons/utils/SkeletonUtils.js';
import {pskFitReference} from './limb_skeleton.js';
const nativeSources=new WeakMap(),originalMaps=new WeakMap();
const norm=s=>s.toLowerCase().replace(/[^a-z0-9]/g,'').replace(/^mixamorig/,'');
const mat=colour=>new T.MeshStandardMaterial({color:colour,roughness:.86,side:T.DoubleSide});
// A zero tangent normalizes to an undefined vector in the normal-map shader.
// Omit malformed tangent buffers so Three.js can derive the basis from UVs.
function validTangents(tangents,vertexCount){
 if(tangents?.length!==vertexCount*4)return false;
 for(let i=0;i<tangents.length;i+=4){
  const x=tangents[i],y=tangents[i+1],z=tangents[i+2],w=tangents[i+3];
  const lengthSquared=x*x+y*y+z*z;
  if(!Number.isFinite(lengthSquared)||lengthSquared<1e-8||!Number.isFinite(w)||Math.abs(w)<1e-4)return false;
 }
 return true;
}
// Some opaque GTA meshes include coincident, reverse-wound lining faces
// that all sample one texel. Drawing both sides lets the lining cover the fabric.
function hasCollapsedLining({positions,uvs,indices,alphaSemantic},material){
 if(!uvs?.length||!material.map||material.transparent||alphaSemantic!=='material-mask')return false;
 const collapsed=(a,b,c)=>uvs[a*2]===uvs[b*2]&&uvs[a*2]===uvs[c*2]
  &&uvs[a*2+1]===uvs[b*2+1]&&uvs[a*2+1]===uvs[c*2+1];
 const point=index=>`${positions[index*3]},${positions[index*3+1]},${positions[index*3+2]}`;
 const triangle=(a,b,c)=>{
  const first=point(a),second=point(b),third=point(c);
  // Rotate the vertices to a common start while preserving winding.
  if(first<second&&first<third)return first+'|'+second+'|'+third;
  if(second<third)return second+'|'+third+'|'+first;
  return third+'|'+first+'|'+second;
 };
 const opposite=new Set();
 for(let i=0;i<indices.length;i+=3){
  const a=indices[i],b=indices[i+1],c=indices[i+2];
  if(collapsed(a,b,c))opposite.add(triangle(a,c,b));
 }
 if(!opposite.size)return false;
 for(let i=0;i<indices.length;i+=3){
  const a=indices[i],b=indices[i+1],c=indices[i+2];
  if(!collapsed(a,b,c)&&opposite.has(triangle(a,b,c)))return true;
 }
 return false;
}
export class DressingRoom {
 constructor(element,onTransform,{deferEnvironment=false}={}){
  this.clothEnabled=true;this.clothWind=2;this.clothWindDirection=0;this.frameDirty=true;this.element=element;this.onTransform=onTransform;this.motion='arms';this.speed=1;this.playing=true;this.elapsed=0;this.items=new Map();this.originalBindings=new WeakMap();this.isDemo=true;
  this.renderer=new T.WebGLRenderer({alpha:true,antialias:true,preserveDrawingBuffer:true,powerPreference:'high-performance'});this.renderer.setPixelRatio(Math.min(devicePixelRatio,2));this.renderer.shadowMap.enabled=true;this.renderer.shadowMap.type=T.PCFSoftShadowMap;this.renderer.toneMapping=T.ACESFilmicToneMapping;this.renderer.toneMappingExposure=1.35;element.append(this.renderer.domElement);
  this.scene=new T.Scene();installSkinRenderer(this);this.reflections=deferEnvironment?null:studioEnvironment(this.renderer);this.scene.environment=this.reflections?.texture||null;this.scene.background=new T.Color('#f2f4ed');this.scene.fog=new T.Fog('#f2f4ed',9,22);this.camera=new T.PerspectiveCamera(33,1,.01,100);this.camera.position.set(2.6,1.8,4.2);
  this.controls=new OrbitControls(this.camera,this.renderer.domElement);this.controls.target.set(0,.94,0);this.controls.addEventListener('change',()=>{this.constrainCamera();this.frameDirty=true;});this.controls.enableDamping=true;this.controls.enableRotate=false;this.controls.enablePan=false;this.controls.mouseButtons.RIGHT=null;this.controls.mouseButtons.LEFT=null;this.controls.minDistance=.045;this.controls.maxDistance=3.1;this.controls.maxPolarAngle=Math.PI*.52;
  this.hemi=new T.HemisphereLight(0xfff6e9,0x9a9688,2);this.scene.add(this.hemi);const key=new T.DirectionalLight(0xfff7e8,3.5);key.position.set(3,6,4);key.castShadow=true;key.shadow.mapSize.set(2048,2048);Object.assign(key.shadow.camera,{left:-4,right:4,top:4,bottom:-4});key.shadow.normalBias=.02;this.scene.add(key);this.key=key;const rim=new T.DirectionalLight(0xe8f2e7,2);rim.position.set(-3,2,-2);this.scene.add(rim);this.rim=rim;
  const floor=new T.Mesh(new T.PlaneGeometry(200,200),mat('#edf0e5'));floor.rotation.x=-Math.PI/2;floor.position.y=-.055;floor.receiveShadow=true;this.scene.add(floor);this.floor=floor;
  const podium=new T.Mesh(new T.CylinderGeometry(1.05,1.08,.04,96),mat('#e1e6d7'));podium.position.y=-.03;podium.receiveShadow=true;this.scene.add(podium);const ring=new T.Mesh(new T.RingGeometry(1.1,1.104,96),new T.MeshBasicMaterial({color:'#ced8c0',side:T.DoubleSide}));ring.rotation.x=-Math.PI/2;ring.position.y=-.049;this.scene.add(ring);this.podium=podium;this.ring=ring;
  this.world=new T.Group();this.scene.add(this.world);this.transform=new TransformControls(this.camera,this.renderer.domElement);this.scene.add(this.transform.getHelper());this.transform.setSize(.85);this.transform.setSpace('world');
  this.fitHandle=new T.Object3D();this.fitCenter=new T.Vector3();this.fitOffset=new T.Vector3();
  if(element.id==='viewport'){
   this.rotationReadout=document.createElement('output');
   this.rotationReadout.className='fit-rotation-readout';
   this.rotationReadout.setAttribute('aria-live','off');
   this.rotationReadout.hidden=true;
   element.append(this.rotationReadout);
  }
  const rotationCorrection=new T.Quaternion(),parentRotation=new T.Quaternion(),scaleDragStart=new T.Vector3();
  this.transform.addEventListener('change',()=>{this.frameDirty=true;});
  this.transform.addEventListener('dragging-changed',e=>{
   this.controls.enabled=!e.value;
   if(e.value)this.limbHandle?.start();
   if(e.value&&this.transform.mode==='scale')scaleDragStart.copy(this.fitHandle.scale);
   if(this.rotationReadout)this.rotationReadout.hidden=true;
  });
  this.transform.addEventListener('objectChange',()=>{
   const handle=this.fitHandle,item=this.fitObject;
   if(this.limbHandle){this.limbHandle.move(handle.position.clone());return;}
   if(!item)return;
   const control=this.transform;
   if(control.dragging&&control.mode==='rotate'){
    const raw=T.MathUtils.radToDeg(control.rotationAngle);
    const nearest=Math.round(raw/45)*45;
    const snapped=Math.abs(raw-nearest)<=5;
    const degrees=snapped?nearest:raw;
    if(snapped&&degrees!==raw){
     rotationCorrection.setFromAxisAngle(control.rotationAxis,T.MathUtils.degToRad(degrees-raw));
     if(control.space==='local'&&/^[XYZ]$/.test(control.axis))handle.quaternion.multiply(rotationCorrection);
     else{
      item.parent.getWorldQuaternion(parentRotation);
      rotationCorrection.premultiply(parentRotation.clone().invert()).multiply(parentRotation);
      handle.quaternion.premultiply(rotationCorrection);
     }
     handle.quaternion.normalize();
    }
    if(this.rotationReadout){
     const rounded=Math.round(degrees*10)/10;
     const axis=/^[XYZ]$/.test(control.axis)?control.axis+' rotation':'Rotation';
     this.rotationReadout.textContent=axis+' '+(rounded>0?'+':'')+rounded+'°'+(snapped?' · Snapped':'');
     this.rotationReadout.hidden=false;
    }
   }
   if(control.dragging&&control.mode==='scale'){
    // TransformControls recomputes each sample from the drag origin.
    handle.scale.lerp(scaleDragStart,.75);
    handle.scale.set(Math.max(.001,handle.scale.x),Math.max(.001,handle.scale.y),Math.max(.001,handle.scale.z));
   }
   if(control.mode!=='scale')item.quaternion.copy(handle.quaternion);
   item.scale.set(Math.max(.001,handle.scale.x),Math.max(.001,handle.scale.y),Math.max(.001,handle.scale.z));
   this.fitOffset.copy(this.fitCenter).multiply(item.scale).applyQuaternion(item.quaternion);
   const pivot=control.mode==='scale'?item.parent.worldToLocal(handle.position.clone()):handle.position;
   item.position.copy(pivot).sub(this.fitOffset);
   this.onTransform(this.getTransform(this.selected));
  });
  this.character=new T.Group();this.world.add(this.character);this.bones=[];this.clips=[];this.rest=new Map();this.showSkeleton=false;this.refreshSkeleton();this.isDemo=false;this.clock=new T.Clock();this.observer=new ResizeObserver(()=>this.resize());this.observer.observe(element);this.resize();installViewNavigation(this);this.installModelRotation();this.installVerticalPan();this.renderer.setAnimationLoop(()=>this.tick());
 }
 installModelRotation(){const dom=this.renderer.domElement;let drag=null;dom.addEventListener('pointerdown',e=>{if(e.button!==0||this.sculptEnabled||this.texturePainting||this.modelPainting||this.transform.dragging||this.transform.object&&this.transform.axis)return;e.preventDefault();e.stopImmediatePropagation();drag={id:e.pointerId,x:e.clientX,yaw:this.world.rotation.y};dom.setPointerCapture(e.pointerId);dom.style.cursor='grabbing';},true);dom.addEventListener('pointermove',e=>{if(!drag||e.pointerId!==drag.id)return;e.stopImmediatePropagation();this.world.rotation.y=drag.yaw+(e.clientX-drag.x)*.008;this.frameDirty=true;this.controls.dispatchEvent({type:'change'});},true);const stop=e=>{if(!drag||e.pointerId!==drag.id)return;drag=null;dom.style.cursor='';};dom.addEventListener('pointerup',stop,true);dom.addEventListener('pointercancel',stop,true);}
 constrainCamera(){
  if(!this.environment?.visible)return;
  const {target,minDistance,maxDistance}=this.controls,position=this.camera.position;
  target.x=T.MathUtils.clamp(target.x,-.65,.65);
  target.y=T.MathUtils.clamp(target.y,.22,2.15);
  target.z=T.MathUtils.clamp(target.z,-.65,.65);
  position.x=T.MathUtils.clamp(position.x,-1.45,1.45);
  position.y=T.MathUtils.clamp(position.y,.26,3.25);
  position.z=T.MathUtils.clamp(position.z,-3.25,1.25);
  const direction=position.clone().sub(target),distance=direction.length();
  if(distance){
   direction.divideScalar(distance);
   // Room bounds alone leave space behind furniture and interior walls.
   const ray=this.wardrobeCameraRay??=new T.Raycaster();
   const clearance=.12;
   ray.set(target,direction);
   ray.far=Math.min(distance,maxDistance)+clearance;
   const [obstacle]=ray.intersectObject(this.environment,true);
   const limit=obstacle?Math.max(minDistance,obstacle.distance-clearance):maxDistance;
   position.copy(target).addScaledVector(direction,Math.min(distance,maxDistance,limit));
  }
  this.camera.lookAt(target);
 }
 installVerticalPan(){const dom=this.renderer.domElement;let drag=null;dom.addEventListener('pointerdown',event=>{if(event.button!==2)return;event.preventDefault();event.stopImmediatePropagation();const distance=this.camera.position.distanceTo(this.controls.target);drag={id:event.pointerId,y:event.clientY,target:this.controls.target.y,camera:this.camera.position.y,scale:2*distance*Math.tan(T.MathUtils.degToRad(this.camera.fov/2))/Math.max(1,dom.clientHeight)};dom.setPointerCapture(event.pointerId);dom.style.cursor='ns-resize';},true);dom.addEventListener('pointermove',event=>{if(!drag||event.pointerId!==drag.id)return;event.preventDefault();event.stopImmediatePropagation();const next=T.MathUtils.clamp(drag.target+(event.clientY-drag.y)*drag.scale,.15,2.15),delta=next-drag.target;this.controls.target.y=next;this.camera.position.y=drag.camera+delta;this.constrainCamera();this.controls.update();this.frameDirty=true;},true);const stop=event=>{if(!drag||event.pointerId!==drag.id)return;event.stopImmediatePropagation();drag=null;dom.style.cursor='';};dom.addEventListener('pointerup',stop,true);dom.addEventListener('pointercancel',stop,true);dom.addEventListener('contextmenu',event=>event.preventDefault());}
 resize(){this.frameDirty=true;const w=this.element.clientWidth,h=this.element.clientHeight;if(!w||!h)return;this.renderer.setSize(w,h,false);this.camera.aspect=w/h;if(this.environment||this.isNative&&this.studioBackdrop)this.camera.fov=T.MathUtils.clamp(T.MathUtils.radToDeg(2*Math.atan(Math.tan(T.MathUtils.degToRad(19))/this.camera.aspect)),48,80);this.camera.updateProjectionMatrix();this.updateEditorOffset();}
 setEditorWidth(width){this.editorWidth=width;this.updateEditorOffset();}
 updateEditorOffset(){const w=this.element.clientWidth,h=this.element.clientHeight,hidden=Math.min(this.editorWidth||0,Math.max(0,w-180));if(w&&h&&hidden)this.camera.setViewOffset(w,h,hidden/2,0,w,h);else this.camera.clearViewOffset();this.frameDirty=true;}
 createDemo(){
  if(this.character){
  this.mixer?.stopAllAction();
  this.resetPose();
  if(this.character!==model){this.character.removeFromParent();if(!keepPrevious)this.dispose(this.character);}
 }this.isDemo=true;this.mixer=null;this.clips=[];this.action=null;this.character=new T.Group();this.character.name='Studio mannequin';this.world.add(this.character);
  const bones=[],make=(name,parent,x,y,z=0)=>{const b=new T.Bone();b.name=name;b.position.set(x,y,z);(parent||this.character).add(b);bones.push(b);return b;};
  const hips=make('SKEL_Pelvis',null,0,.93),spine=make('SKEL_Spine0',hips,0,.16),chest=make('SKEL_Spine2',spine,0,.18),neck=make('SKEL_Neck_1',chest,0,.24),head=make('SKEL_Head',neck,0,.12);
  const la=make('SKEL_L_UpperArm',chest,-.255,.14),le=make('SKEL_L_Forearm',la,0,-.27),lh=make('SKEL_L_Hand',le,0,-.245),ra=make('SKEL_R_UpperArm',chest,.255,.14),re=make('SKEL_R_Forearm',ra,0,-.27),rh=make('SKEL_R_Hand',re,0,-.245);
  const ll=make('SKEL_L_Thigh',hips,-.105,-.04),lk=make('SKEL_L_Calf',ll,0,-.42),lf=make('SKEL_L_Foot',lk,0,-.41),rl=make('SKEL_R_Thigh',hips,.105,-.04),rk=make('SKEL_R_Calf',rl,0,-.42),rf=make('SKEL_R_Foot',rk,0,-.41);
  this.bones=bones;this.boneMap=Object.fromEntries(bones.map(b=>[b.name,b]));this.character.updateMatrixWorld(true);this.skeleton=new T.Skeleton(bones);this.skeleton.calculateInverses();const bodyMat=mat('#c6ba9f');bodyMat.roughness=.6;
  const capsule=(parent,radius,length,pos,scale=[1,1,1])=>{const m=new T.Mesh(new T.CapsuleGeometry(radius,Math.max(0,length-2*radius),8,16),bodyMat);m.position.set(...pos);m.scale.set(...scale);m.castShadow=true;m.receiveShadow=true;m.userData.body=true;parent.add(m);return m;};
  capsule(hips,.15,.23,[0,-.015,0],[1.3,1,.8]);capsule(spine,.19,.37,[0,.09,0],[1.13,1,.63]);capsule(neck,.055,.15,[0,.02,0]);capsule(head,.10,.24,[0,.08,.008],[.9,1,.95]);for(const[a,e,h]of[[la,le,lh],[ra,re,rh]]){capsule(a,.061,.29,[0,-.135,0]);capsule(e,.049,.25,[0,-.12,0]);capsule(h,.047,.13,[0,-.05,0],[.85,1,.5]);}for(const[a,k,f]of[[ll,lk,lf],[rl,rk,rf]]){capsule(a,.088,.44,[0,-.20,0],[1,1,.93]);capsule(k,.064,.41,[0,-.195,0]);capsule(f,.065,.19,[0,-.025,.06],[1,.65,1.5]);}
  this.character.updateMatrixWorld(true);this.rest=new Map(bones.map(b=>[b,{p:b.position.clone(),q:b.quaternion.clone()}]));this.refreshSkeleton();
 }
 setSkeletonVisible(visible){
  this.showSkeleton=visible;
  this.skeletonHelper.visible=visible;
  this.frameDirty=true;
 }
 refreshSkeleton(){
  if(this.skeletonHelper){this.scene.remove(this.skeletonHelper);this.skeletonHelper.dispose();}
  const helper=new T.SkeletonHelper(this.character);
  helper.visible=this.showSkeleton;
  // The helper updates its line positions with the pose, but its culling bounds stay static.
  helper.frustumCulled=false;
  helper.renderOrder=1000;
  const update=helper.updateMatrixWorld.bind(helper);
  helper.updateMatrixWorld=force=>{update(force);helper.matrixWorld.elements[13]+=this.scene.userData.gtaHeelOffset||0;};
  this.skeletonHelper=helper;
  this.scene.add(helper);
 }
 resetPose(){if(this.rest)for(const[b,r]of this.rest){b.position.copy(r.p);b.quaternion.copy(r.q);}}
 pose(t){
  this.resetPose();const b=this.boneMap,m=this.motion,L=b.SKEL_L_UpperArm,R=b.SKEL_R_UpperArm,LL=b.SKEL_L_Thigh,RL=b.SKEL_R_Thigh,hips=b.SKEL_Pelvis;if(!L||!R||!LL||!RL)return;L.rotation.z=-.08;R.rotation.z=.08;
  if(m==='walk'||m==='run'){const run=m==='run',w=Math.sin(t*(run?9:5.5)),amp=run?.78:.44;LL.rotation.x=w*amp;RL.rotation.x=-w*amp;L.rotation.x=-w*amp*.8;R.rotation.x=w*amp*.8;b.SKEL_L_Calf.rotation.x=Math.max(0,-w)*(run?1.15:.65);b.SKEL_R_Calf.rotation.x=Math.max(0,w)*(run?1.15:.65);hips.position.y+=Math.abs(w)*(run?.055:.018);hips.rotation.y=w*.035;if(run){b.SKEL_L_Forearm.rotation.x=-.8;b.SKEL_R_Forearm.rotation.x=-.8;}}
  else if(m==='wave'){R.rotation.z=2.45;R.rotation.x=-.15;b.SKEL_R_Forearm.rotation.z=.4+Math.sin(t*7)*.4;hips.rotation.z=Math.sin(t*2)*.02;}
  else if(m==='dance'){hips.position.y+=Math.sin(t*5)*.035;hips.position.x=Math.sin(t*2.5)*.08;hips.rotation.y=Math.sin(t*2.5)*.2;L.rotation.z=-.7+Math.sin(t*5)*.3;R.rotation.z=.7+Math.sin(t*5)*.3;L.rotation.x=Math.sin(t*2.5)*.5;R.rotation.x=-Math.sin(t*2.5)*.5;LL.rotation.x=Math.sin(t*2.5)*.16;RL.rotation.x=-Math.sin(t*2.5)*.16;}
  else if(m==='arms'){L.rotation.z=-Math.PI/2;R.rotation.z=Math.PI/2;}
  else{b.SKEL_Spine2.rotation.x=Math.sin(t*1.8)*.008;L.rotation.x=Math.sin(t*1.3)*.025;R.rotation.x=-Math.sin(t*1.3)*.025;}
 }
 demoGeometry(slot){const meshes=[],add=(g,pos,kind)=>{g.translate(...pos);meshes.push({g,kind});};
  if(slot==='tops'){add(new T.CylinderGeometry(.225,.205,.53,32,12,false),[0,1.205,0],'torso');for(const sign of[-1,1]){const g=new T.CylinderGeometry(.088,.079,.22,20,6);g.rotateZ(sign*.13);add(g,[sign*.273,1.31,0],sign<0?'leftarm':'rightarm');}}
  else if(slot==='legs'){add(new T.CylinderGeometry(.191,.17,.20,28,4),[0,.89,0],'hips');for(const sign of[-1,1])add(new T.CylinderGeometry(.103,.076,.78,24,18),[sign*.105,.5,0],sign<0?'leftleg':'rightleg');}
  else if(slot==='feet'){for(const sign of[-1,1])add(new T.BoxGeometry(.15,.12,.29,3,3,4),[sign*.105,.07,.065],sign<0?'leftfoot':'rightfoot');}
  else add(new T.TorusGeometry(.12,.026,12,48),[0,1.5,0],'torso');return meshes;
 }
 createSample(item){const group=new T.Group();group.userData.itemId=item.id;group.name=item.name;const index=name=>this.bones.findIndex(b=>b.name===name);
  for(const{g,kind}of this.demoGeometry(item.slot)){const indices=[],weights=[],p=g.attributes.position;for(let n=0;n<p.count;n++){const y=p.getY(n);let a='SKEL_Pelvis',c=a,w=0;if(kind==='torso'){a=y>1.2?'SKEL_Spine2':'SKEL_Spine0';c=a;}if(kind==='leftarm'||kind==='rightarm'){a=kind==='leftarm'?'SKEL_L_UpperArm':'SKEL_R_UpperArm';c=a;}if(kind.endsWith('leg')){const side=kind==='leftleg'?'L':'R';a=`SKEL_${side}_Thigh`;c=`SKEL_${side}_Calf`;w=T.MathUtils.smoothstep(.54-y,0,.20);}if(kind.endsWith('foot')){a=kind==='leftfoot'?'SKEL_L_Foot':'SKEL_R_Foot';c=a;}indices.push(index(a),index(c),0,0);weights.push(1-w,w,0,0);}g.setAttribute('skinIndex',new T.Uint16BufferAttribute(indices,4));g.setAttribute('skinWeight',new T.Float32BufferAttribute(weights,4));const mesh=new T.SkinnedMesh(g,mat(item.colour));mesh.name=item.name;mesh.castShadow=true;mesh.receiveShadow=true;mesh.bind(this.skeleton,new T.Matrix4());mesh.bindMode='detached';group.add(mesh);}return group;
 }
 ensureStudioEnvironment(){return this.reflections||=studioEnvironment(this.renderer);}
 async nativeMaterials(data,reuse=[]){return measure('model.materials',()=>this.buildNativeMaterials(data,reuse));}
 async buildNativeMaterials(data,reuse=[]){
  // Decode each unique image concurrently; texture objects stay owned by this model.
  const imageCache=new Map(),ownedTextures=new Map();for(const material of reuse)for(const texture of [material.map,material.normalMap,material.roughnessMap,material.gtaDetailMap,material.gtaSecondaryMap])if(texture?.userData.assetURL){const uri=texture.userData.assetURL;imageCache.set(uri,texture.image);ownedTextures.set(JSON.stringify([uri,texture.colorSpace===T.SRGBColorSpace,texture.wrapS===T.ClampToEdgeWrapping]),texture);}
  const uris=[...new Set(data.meshes.flatMap(m=>[m.image,m.normalMap,m.roughnessMap,m.detailMap,m.secondaryImage]).filter(Boolean))].filter(uri=>!imageCache.has(uri));
  let imageIndex=0,imageDone=0;workProgress('Decoding texture images',0,uris.length||1);await Promise.all(Array.from({length:Math.min(6,uris.length)},async()=>{while(imageIndex<uris.length){const uri=uris[imageIndex++];imageCache.set(uri,await decodedImage(uri));workProgress('Decoding texture images',++imageDone,uris.length);}}));
  const textureFor=(uri,colour=false,clamp=false)=>{const key=JSON.stringify([uri,colour,clamp]);if(ownedTextures.has(key))return ownedTextures.get(key);const texture=new T.Texture(imageCache.get(uri));texture.userData.assetURL=uri;if(colour)texture.colorSpace=T.SRGBColorSpace;texture.flipY=false;texture.wrapS=texture.wrapT=clamp?T.ClampToEdgeWrapping:T.RepeatWrapping;texture.anisotropy=Math.min(colour?8:4,this.renderer.capabilities.getMaxAnisotropy());texture.needsUpdate=true;ownedTextures.set(key,texture);return texture;};
  return data.meshes.map(source=>{const projectedDesign=source.diffuseName?.startsWith('cr_design_proj_')||false;const material=['hair','berd','teef'].includes(source.component)&&(source.shaderName||'').startsWith('ped_hair_')?new NativePhysicalMaterial({color:'#ffffff',side:T.DoubleSide,anisotropy:.35,anisotropyRotation:Math.PI/2,sheen:.12,sheenRoughness:.65}):new NativeStandardMaterial({color:source.image||source.secondaryImage?'#ffffff':source.colour||'#bbbbbb',side:T.DoubleSide});material.roughness=.85;if(source.image)material.map=textureFor(source.image,!/^decal_dirt(?:\.sps)?$/i.test(source.shaderName||''),projectedDesign);if(source.secondaryImage)material.gtaSecondaryMap=textureFor(source.secondaryImage,true);if(source.detailMap)material.gtaDetailMap=textureFor(source.detailMap);if(source.normalMap){const normal=textureFor(source.normalMap);material.normalMap=normal;material.normalScale.set(1,-1);}if(source.roughnessMap){const rough=textureFor(source.roughnessMap);material.roughnessMap=rough;}if(['hair','berd','teef'].includes(source.component)&&(source.shaderName||'').startsWith('ped_hair_')){material.color.set(this.hairColour||'#3b2c23');material.sheenColor?.copy(material.color);if(material.map){material.map.flipY=false;material.map.needsUpdate=true;}material.alphaTest=.35;material.alphaToCoverage=true;material.transparent=false;material.depthWrite=true;material.roughness=.82;if(source.specularEncoding!=='gta-packed')material.roughnessMap=null;material.normalScale.set(.35,-.35);}surfaceSettings(material,source);if(projectedDesign){material.polygonOffset=true;material.polygonOffsetFactor=-4;material.polygonOffsetUnits=-4;}material.userData.sourceLod=source.lod||'High';material.userData.designLayer=source.diffuseName?.startsWith('cr_design_')||false;material.userData.designTextureName=material.userData.designLayer?source.diffuseName:null;material.userData.nativeRenderBucket=source.renderBucket;return material;});
 }
 async nativeModel(data,reuseMaterials=[]){
  if(data.format!=='clothroom-native/1')throw Error('Unsupported native preview');
  const group=new T.Group();group.name=data.name;group.rotation.x=-Math.PI/2;group.position.y=data.offset||0;group.userData.native=true;group.userData.restRootQuaternion=data.restRootQuaternion||null;
  const bones=data.skeleton.map(spec=>{const b=new T.Bone();b.name=spec.name;b.position.fromArray(spec.position);b.quaternion.fromArray(spec.rotation).normalize();b.scale.fromArray(spec.scale);b.userData.tag=spec.tag;return b;});
  data.skeleton.forEach((spec,index)=>{const parent=spec.parent>=0?bones[spec.parent]:group;parent.add(bones[index]);});group.updateMatrixWorld(true);const skeleton=new T.Skeleton(bones);skeleton.calculateInverses();
  const materials=await this.nativeMaterials(data,reuseMaterials);let materialIndex=0,sliceStarted=performance.now();
  for(const source of data.meshes){workProgress('Building model meshes',materialIndex,data.meshes.length);if(materialIndex%4===0&&performance.now()-sliceStarted>=8){await new Promise(requestAnimationFrame);sliceStarted=performance.now();}const geometry=new T.BufferGeometry();geometry.setAttribute('position',new T.Float32BufferAttribute(source.positions,3));if(source.normals?.length)geometry.setAttribute('normal',new T.Float32BufferAttribute(source.normals,3));else geometry.computeVertexNormals();const capNormals=hairNormals(data,source);if(capNormals)geometry.setAttribute('normal',new T.Float32BufferAttribute(capNormals,3));if(source.uvs?.length)geometry.setAttribute('uv',new T.Float32BufferAttribute(source.uvs,2));if(source.uvs1?.length)geometry.setAttribute('uv1',new T.Float32BufferAttribute(source.uvs1,2));if(validTangents(source.tangents,source.positions.length/3))geometry.setAttribute('tangent',new T.Float32BufferAttribute(source.tangents,4));if(source.uvs2?.length)geometry.setAttribute('uv2',new T.Float32BufferAttribute(source.uvs2,2));if(source.gtaColour0?.length===source.positions.length/3*4){const mask=new Float32Array(source.positions.length/3*2),scale=source.gtaColourEncoding==='byte'?1/255:1;for(let v=0;v<mask.length/2;v++){mask[v*2]=source.gtaColour0[v*4]*scale;mask[v*2+1]=source.gtaColour0[v*4+1]*scale;}geometry.setAttribute('gtaAmbientMask',new T.BufferAttribute(mask,2));if(/decal/.test(source.shaderName||'')){const alpha=new Float32Array(mask.length/2);for(let v=0;v<alpha.length;v++)alpha[v]=source.gtaColour0[v*4+3]*scale;geometry.setAttribute('gtaVertexOpacity',new T.BufferAttribute(alpha,1));}}geometry.setAttribute('gtaSecondaryUv',geometry.getAttribute('uv1')||geometry.getAttribute('uv')||new T.Float32BufferAttribute(new Float32Array(source.positions.length/3*2),2));geometry.setIndex(ArrayBuffer.isView(source.indices)?new T.BufferAttribute(source.indices.slice(),1):source.indices);const material=materials[materialIndex++];let mesh;if(source.weights?.length&&!source.clothBindings){geometry.setAttribute('skinIndex',new T.Uint16BufferAttribute(source.joints,4));geometry.setAttribute('skinWeight',new T.Float32BufferAttribute(source.weights,4));mesh=new T.SkinnedMesh(geometry,material);mesh.frustumCulled=false;group.add(mesh);mesh.updateWorldMatrix(false,false);mesh.bind(skeleton,mesh.matrixWorld);}else{mesh=new T.Mesh(geometry,material);group.add(mesh);}mesh.userData.cullLining=hasCollapsedLining(source,material);if(mesh.userData.cullLining)material.side=T.FrontSide;mesh.name=source.name;mesh.userData.component=source.component;mesh.userData.normalsOnly=!!source.normalsOnly;mesh.visible=!source.normalsOnly;if(source.normalsOnly){material.colorWrite=false;material.depthWrite=false;}mesh.userData.nativeSource=source.source;mesh.userData.designLayer=material.userData.designLayer;if(source.clothBindings){mesh.userData.clothBindings=source.clothBindings;mesh.userData.cpuSkin={positions:source.positions,joints:source.joints,weights:source.weights};}installAlphaDepth(mesh);mesh.castShadow=true;mesh.receiveShadow=true;}
  installRenderExpressions(group,skeleton);group.userData.renderExpressions=data.renderExpressions||{};nativeSources.set(group,data);group.nativeSkeleton=skeleton;group.userData.clothData=data.cloth;group.animations=this.nativeClips(data.animations||[],bones);return group;
 }
 nativeClips(clips,bones=this.bones){const byTag=new Map(bones.map(b=>[b.userData.tag,b]));return clips.map(clip=>{const tracks=[];for(const track of clip.tracks){const bone=byTag.get(track.tag);if(!bone||bone.name.startsWith('FB_')||bone.name.startsWith('FACIAL_')||track.tag===0&&track.kind===0)continue;const suffix=['position','quaternion','scale'][track.kind];if(!suffix)continue;const Klass=track.kind===1?T.QuaternionKeyframeTrack:T.VectorKeyframeTrack;tracks.push(new Klass(bone.name+'.'+suffix,track.times,track.values));}const result=new T.AnimationClip(clip.name,clip.duration,tracks);result.userData={dictionary:clip.dictionary||'',deferred:!!clip.deferred};return result;}).filter(clip=>clip.tracks.length||clip.userData.deferred);}
 playNativeAnimation(clip){const animation=this.nativeClips([clip])[0];if(!animation)throw Error('This animation has no tracks matching the selected ped.');this.mixer.stopAllAction();this.resetPose();this.action=this.mixer.clipAction(animation);this.action.reset().play();this.playing=true;this.frameDirty=true;}

 async loadRoom(data){await loadWardrobe(this,data);this.groundCharacter();}
 setLighting(mode){setRoomLighting(this,mode);}
 syncBaseOutfit(items){
  if(!this.isNative)return;
  const worn=items.filter(item=>item.visible&&this.items.has(item.id));
  const oldLift=this.scene.userData.gtaHeelOffset||0;
  const shoes=worn.filter(item=>item.component==='feet');
  const integrated=worn.find(item=>item.component==='lowr'&&item.integratedFootwear===true)?.id;
  const automaticHeel=shoes.length?Math.max(0,...shoes.map(item=>Object.hasOwn(item.metadata||{},'heelHeight')?
   Math.max(0,Math.min(.5,(Number(item.metadata.heelHeight)||0)/100)):
   Number(this.items.get(item.id)?.userData.renderExpressions?.heelOffset??item.nativeHeelOffset)||0)):(integrated?0:this.nativeHeelOffset||0);
  this.scene.userData.gtaHeelOffset=automaticHeel;
  this.heelLift=0;
  this.haircut=Math.max(0,...worn.filter(item=>item.component==='p_head').map(item=>Math.min(1,Number(item.metadata?.haircut)||0)));
  const hidden=new Set(worn.flatMap(item=>item.fitHiddenParts||[]));
  if(integrated)hidden.add('feet');
  if(oldLift!==automaticHeel||this.integratedFootwear!==integrated){
   this.pendingGround=true;
   this.frameDirty=true;
  }
  this.integratedFootwear=integrated;
  for(const item of worn){
   const component=item.component||({tops:'jbib',legs:'lowr',feet:'feet'}[item.slot]);
   if(component)hidden.add(component);
  }
  this.hiddenBaseParts=hidden;
  this.character.traverse(mesh=>{
   if(mesh.isMesh&&mesh.userData.body)mesh.visible=!mesh.userData.normalsOnly&&!hidden.has(mesh.userData.component);
  });
  matchBodySkin(this);
 }
 async prewarmThumbnail(item,assets,signal){const asset=findPreviewAsset(assets,item.model,item.sourceName,item.sourceResource,true);if(asset?.name.toLowerCase().endsWith('.ydd'))return this.nativeData(asset,assets,{...item,previewLod:'High',thumbnailRequested:true},signal);}
 async nativeData(asset,assets,item,signal,materialsOnly=false,progress=true){
  this.previewDataCache||=new PreviewCache();const key=JSON.stringify([asset.id,asset.name,this.characterAssetID,item?.component,item?.gender,item?.nativeTextureSource,item?.nativeTextureSlot,item?.textureSlotOrder,item?.disabledVariations,item?.previewLod,!!item?.thumbnailRequested,item?.clothSource,materialsOnly,previewCompanions(asset,item,assets).map(a=>[a.id,a.name])]);
  const load=()=>measure(materialsOnly?'clothing.materials-prepare':'clothing.prepare',()=>this.nativePreview(asset,item,assets,{signal,materialsOnly,progress}));
  try{return await this.previewDataCache.get(key,load);}catch(error){if(error.name==='AbortError'&&!signal?.aborted)return this.previewDataCache.get(key,load);throw error;}
 }
 async prewarmTextureVariations(item,assets,variations,signal,isEquipped){
  const asset=findPreviewAsset(assets,item.model,item.sourceName,item.sourceResource,true);
  const previous=nativeSources.get(this.items.get(item.id)?.children[0]);
  if(!previous||!asset?.name.toLowerCase().endsWith('.ydd'))return;
  const selected=item.nativeTextureSource||variations[0].id;
  const sources=new Set(variations.map(variation=>variation.id));
  sources.delete(selected);
  for(const source of sources){
   if(signal.aborted||!isEquipped())return;
   try{
    const data=await this.nativeData(asset,assets,{...item,nativeTextureSource:source},signal,!!previous.geometryKey&&!previous.cloth,false);
    const images=new Set(data.meshes.flatMap(mesh=>[mesh.image,mesh.normalMap,mesh.roughnessMap,mesh.detailMap,mesh.secondaryImage]).filter(Boolean));
    for(const uri of images){
     if(signal.aborted||!isEquipped())return;
     await decodedImage(uri).catch(()=>{});
    }
   }catch{
    // A failed variation can still be retried when selected.
   }
  }
 }
 async prewarmSelection(item,assets,signal){
  const asset=findPreviewAsset(assets,item.model,item.sourceName,item.sourceResource,true);
  if(!asset?.name.toLowerCase().endsWith('.ydd'))return;
  return measure('clothing.idle-prepare',async()=>{signal?.throwIfAborted();const data=await this.nativeData(asset,assets,item,signal);signal?.throwIfAborted();const uris=[...new Set(data.meshes.flatMap(m=>[m.image,m.normalMap,m.roughnessMap,m.detailMap,m.secondaryImage]).filter(Boolean))].slice(0,6);for(const uri of uris){signal?.throwIfAborted();await decodedImage(uri);}return data;});
 }

 async loadModel(asset,assets,item=null,signal){if(asset.name.endsWith('.native.json'))return await this.nativeModel(await loadNativeAsset(asset));if(asset.name.toLowerCase().endsWith('.ydd'))return await this.nativeModel(await this.nativeData(asset,assets,item,signal));const url='/assets/'+asset.id+'/'+encodeURIComponent(asset.name),ext=asset.name.split('.').pop().toLowerCase();if(['psk','pskx'].includes(ext)){const {loadPsk}=await import('./psk.js');return loadPsk(url,asset,assets,signal,item?.pskTextureOverrides);}if(['obj','fbx','dae','stl','ply','3mf'].includes(ext))return loadModelFormat(asset,assets);if(!['glb','gltf','vrm'].includes(ext))throw Error('Use GLB, glTF or OBJ for the 3D preview. Native GTA files stay in your resource folder.');
  const manager=new T.LoadingManager();
  manager.setURLModifier(request=>{
   if(request.startsWith('data:')||request.startsWith('blob:')||request===url||request.endsWith(url))return request;
   const shared=asset.gta6&&request.match(/\/clothroom-gta6\/(([a-f0-9]{64})-(?:color|normal|emissive)\.png)$/);
   if(shared&&findPreviewAsset(assets,shared[2]))return '/api/gta6-map/'+shared[1];
   const match=findLocalModelCompanion(assets,asset,request);
   if(match)return '/assets/'+match.id+'/'+encodeURIComponent(match.name);
   throw Error('Missing local companion file. Import the model, .bin and textures together.');
  });
  const {KTX2Loader}=await import('three/addons/loaders/KTX2Loader.js');
  const textureManager=new T.LoadingManager();
  textureManager.setURLModifier(request=>{
   if(request.startsWith('data:')||request.startsWith('blob:')||request.startsWith('/vendor/addons/libs/basis/'))return request;
   const match=findLocalModelCompanion(assets,asset,request,{preferOriginal:true});
   if(!match)throw Error('Missing KTX2 companion. Import it with the model.');
   return '/assets/'+match.id+'/'+encodeURIComponent(match.name);
  });
  const ktx=new KTX2Loader(textureManager).setTranscoderPath('/vendor/addons/libs/basis/').setWorkerLimit(1)
   .detectSupport({extensions:{has:()=>false}});
  const load=ktx.load.bind(ktx);
  ktx.load=(request,onLoad,onProgress,onError)=>load(request,texture=>{
   if(texture.isCompressedTexture&&texture.format===T.RGBAFormat){
    const {data,width,height}=texture.mipmaps[0];
    const decoded=new T.DataTexture(data,width,height,texture.format,texture.type);
    decoded.colorSpace=texture.colorSpace;
    decoded.premultiplyAlpha=texture.premultiplyAlpha;
    decoded.needsUpdate=true;
    texture.dispose();
    onLoad(decoded);
   }else onLoad(texture);
  },onProgress,onError);
  try{
   const gltf=await new GLTFLoader(manager).setKTX2Loader(ktx).loadAsync(url);
   const {json,associations}=gltf.parser;
   const sixngDrawable=json.asset.generator==='sixng-extractor'&&gltf.scene.userData.type==='dr';
   if(asset.gta6||sixngDrawable){
    gltf.scene.userData.gta6=true;
    for(const [texture,index] of associations){
     if(!texture.isTexture||index.textures===undefined)continue;
     const uri=json.images?.[json.textures[index.textures].source]?.uri;
     if(uri&&!uri.startsWith('data:'))texture.userData.assetURL=manager.resolveURL(new URL(uri,new URL(url,location.origin)).pathname);
    }
   }
   gltf.scene.animations=gltf.animations;
   return gltf.scene;
  }finally{ktx.dispose();}
 }
 async addItem(item,assets,options={}){return measure('clothing.build',()=>this.buildItem(item,assets,options));}
 async buildItem(item,assets,{signal}={}){signal?.throwIfAborted();this.previewRevision=(this.previewRevision||0)+1;this.frameDirty=true;if(item.sample&&!this.isDemo)throw Error('This sample fits the studio mannequin only.');const group=item.sample?this.createSample(item):new T.Group();if(!item.sample){const asset=findPreviewAsset(assets,item.model,item.sourceName,item.sourceResource,Object.hasOwn(item,'sourceResource'));if(!asset)throw Error('The clothing model file is missing.');const model=await this.loadModel(asset,assets,item,signal);if(this.isNative&&model.userData.clothToolUnityBundle)model.rotateY(Math.PI);if(model.userData.gta6)this.alignGta6Clothing(model);if(this.isNative&&item.pskForward&&/\.pskx?$/i.test(asset.name)){model.rotation.y=Math.PI;group.userData.pskPreviewYaw=Math.PI;}group.add(model);if(signal?.aborted){this.dispose(group);signal.throwIfAborted();}group.userData.itemId=item.id;}this.removeItem(item.id);group.name=item.name;group.userData.component=item.component;group.visible=item.visible!==false;this.world.add(group);this.items.set(item.id,group);group.userData.renderExpressions=group.children[0]?.userData.renderExpressions||{};if(item.component==='feet')item.nativeHeelOffset=item.stockEntry?(group.userData.renderExpressions.heelOffset??item.nativeHeelOffset??0):(group.userData.renderExpressions.heelOffset||0);if(group.children[0]?.userData.clothData)group.clothPreview=new ClothPreview(this,group,group.children[0].userData.clothData);this.applyTransform(item.id,item.fit);this.setMaterial(item.id,item);if(item.meshEdits)this.applyMeshEdits(item.id,item.meshEdits);if(item.texture)await this.setTexture(item.id,assets.find(a=>a.id===item.texture));let weighted=false;group.traverse(mesh=>{if(mesh.isSkinnedMesh)weighted=true;});if(item.component?.startsWith('p_')&&this.isNative&&!weighted&&!group.children[0]?.userData.pskSource&&!group.children[0]?.userData.gta6){const bone=propAttachmentBone(this.bones,item.component);if(bone){const model=group.children[0];model.rotation.set(0,0,0);model.position.set(0,0,0);bone.add(group);group.userData.prop=true;group.userData.propBone=bone.name;}}else if((item.bound||weighted)&&!item.sample)this.bindItem(item.id,true);group.userData.weighted=weighted;if(item.boneAttachment)this.applyClothingAttachment(item.id,item.boneAttachment);return group;}
 async updateTextureVariation(item,assets){return measure('clothing.texture-change',async()=>{
  const group=this.items.get(item.id),model=group?.children[0],previous=nativeSources.get(model),asset=assets.find(a=>a.id===item.model&&a.name===item.sourceName&&(a.resourceName||null)===(item.sourceResource||null))||assets.find(a=>a.id===item.model);
  if(!previous||!asset?.name.toLowerCase().endsWith('.ydd')||previous.cloth)return this.addItem(item,assets);
  let data=await this.nativeData(asset,assets,item,undefined,!!previous.geometryKey);const meshes=[];model.traverse(m=>{if(m.isMesh)meshes.push(m);});
  if(data.format==='clothroom-materials/1'){
   if(data.geometryKey!==previous.geometryKey||data.meshes.length!==previous.meshes.length)return this.addItem(item,assets);
   const geometryFields=['positions','normals','uvs','uvs1','uvs2','tangents','gtaColour0','gtaColour1','gtaColourEncoding','joints','weights','clothBindings','indices'];
   data={...previous,meshes:data.meshes.map((material,i)=>({...Object.fromEntries(geometryFields.map(key=>[key,previous.meshes[i][key]])),...material}))};
  }
  const equal=(a,b)=>{if(a===b)return true;if(!a||!b)return !a&&!b;if(a.length!==b.length)return false;for(let i=0;i<a.length;i++)if(a[i]!==b[i])return false;return true;};
  const fields=['positions','normals','uvs','uvs1','uvs2','tangents','indices','joints','weights'];
  if(data.cloth||data.meshes.length!==meshes.length||JSON.stringify(data.skeleton)!==JSON.stringify(previous.skeleton)||data.meshes.some((m,i)=>m.clothBindings||m.component!==previous.meshes[i].component||!!m.normalsOnly!==!!previous.meshes[i].normalsOnly||fields.some(key=>!equal(m[key],previous.meshes[i][key]))))return this.addItem(item,assets);
  const old=meshes.flatMap(m=>Array.isArray(m.material)?m.material:[m.material]),materials=await this.nativeMaterials(data,old);
  meshes.forEach((mesh,i)=>{mesh.material=materials[i];if(mesh.userData.normalsOnly){mesh.material.colorWrite=false;mesh.material.depthWrite=false;}mesh.userData.ownMaterial=true;});this.disposeMaterials(old,materials);nativeSources.set(model,data);
  this.setMaterial(item.id,item);if(item.texture)await this.setTexture(item.id,assets.find(a=>a.id===item.texture));this.frameDirty=true;this.previewRevision=(this.previewRevision||0)+1;return group;
 });}
 disposeMaterials(materials,keep=[]){const retained=new Set();for(const material of keep)for(const value of Object.values(material))if(value?.isTexture)retained.add(value);const textures=new Set();for(const material of new Set(materials)){for(const value of Object.values(material))if(value?.isTexture)textures.add(value);if(material.userData.skinOriginalMap)textures.add(material.userData.skinOriginalMap);if(originalMaps.get(material))textures.add(originalMaps.get(material));originalMaps.delete(material);material.dispose();}for(const texture of textures)if(!retained.has(texture))texture.dispose();}
 setMaterial(id,item,obj=this.items.get(id)){this.frameDirty=true;if(!obj)return;obj.name=item.name;obj.traverse(m=>{if(!m.isMesh)return;if(!m.userData.ownMaterial){const old=Array.isArray(m.material)?m.material:[m.material];m.material=Array.isArray(m.material)?old.map(x=>x.clone()):old[0].clone();old.forEach(material=>material.dispose());m.userData.ownMaterial=true;}for(const material of(Array.isArray(m.material)?m.material:[m.material])){if(material.color&&!material.userData.designLayer){material.userData.baseColour??=material.color.toArray();material.color.fromArray(material.userData.baseColour).multiply(new T.Color(item.colour||'#ffffff'));}if(!material.userData.designLayer)previewSurface(material,item);material.side=m.userData.cullLining?T.FrontSide:T.DoubleSide;material.needsUpdate=true;}m.castShadow=true;m.receiveShadow=true;});}
 async setTexture(id,asset,obj){return measure('clothing.texture-replacement',()=>this.applyTexture(id,asset,obj));}
 async loadItemTexture(obj,name,url){
  const texture=name.toLowerCase().endsWith('.dds')?await new DDSLoader().loadAsync(url):new T.Texture(await decodedImage(url));
  texture.needsUpdate=true;texture.userData.assetURL=url;texture.colorSpace=T.SRGBColorSpace;texture.flipY=false;let native=false;obj.traverse(mesh=>{if(mesh.isMesh&&mesh.material.userData?.native)native=true;});if(native)texture.wrapS=texture.wrapT=T.RepeatWrapping;texture.anisotropy=Math.min(8,this.renderer.capabilities.getMaxAnisotropy());
  return texture;
 }
 async previewItemTexture(id,name,url){
  const obj=this.items.get(id);
  if(!obj?.visible)throw Error('Equip the selected clothing piece to preview a texture on it.');
  const texture=await this.loadItemTexture(obj,name,url);
  if(this.items.get(id)!==obj||!obj.visible){texture.dispose();throw Error('The clothing piece changed while the texture was loading.');}
  const maps=new Map();
  obj.traverse(mesh=>{if(mesh.isMesh)for(const material of(Array.isArray(mesh.material)?mesh.material:[mesh.material])){
   if(material.userData.designLayer)continue;
   if(!maps.has(material))maps.set(material,material.map);
   material.map=texture;material.needsUpdate=true;
  }});
  this.frameDirty=true;
  return ()=>{
   for(const [material,map] of maps)if(material.map===texture){material.map=map;material.needsUpdate=true;}
   texture.dispose();this.frameDirty=true;
  };
 }
 async applyTexture(id,asset,obj=this.items.get(id)){this.frameDirty=true;if(!obj)return;const texture=asset?await this.loadItemTexture(obj,asset.name,'/assets/'+asset.id+'/'+encodeURIComponent(asset.name)):null;const retired=new Set(),held=new Set();obj.traverse(m=>{if(m.isMesh)for(const material of(Array.isArray(m.material)?m.material:[m.material])){if(material.userData.pskBaseOverride||material.userData.designLayer)continue;if(!originalMaps.has(material))originalMaps.set(material,material.map);const original=originalMaps.get(material);if(material.map&&material.map!==original&&material.map!==texture)retired.add(material.map);material.map=texture||original;material.needsUpdate=true;for(const map of [material.map,original,material.normalMap,material.roughnessMap])if(map)held.add(map);}});for(const map of retired)if(!held.has(map))map.dispose();}
 applyTransform(id,fit){this.frameDirty=true;const obj=this.items.get(id);if(!obj)return;obj.position.fromArray(fit?.position||[0,0,0]);obj.rotation.fromArray([...(fit?.rotation||[0,0,0]),'XYZ']);obj.scale.fromArray(fit?.scale||[1,1,1]);if(this.fitObject===obj)this.syncFitHandle();}
 getTransform(id){const obj=this.items.get(id);return{position:obj.position.toArray(),rotation:[obj.rotation.x,obj.rotation.y,obj.rotation.z],scale:obj.scale.toArray()};}
 clearFitHandle(){
  this.transform.detach();this.fitHandle.removeFromParent();this.fitObject=null;this.limbHandle=null;
  if(this.rotationReadout)this.rotationReadout.hidden=true;
 }
 syncFitHandle(){
  if(this.limbHandle){
   this.fitHandle.position.copy(this.limbHandle.position());
   this.fitHandle.updateMatrixWorld(true);
   return;
  }
  const item=this.fitObject;
  if(!item)return;
  const fixedScale=this.transform.mode==='scale';
  this.fitHandle.quaternion.copy(item.quaternion);
  if(fixedScale)this.fitHandle.quaternion.identity();
  this.fitHandle.scale.copy(item.scale);
  this.fitOffset.copy(this.fitCenter).multiply(item.scale).applyQuaternion(item.quaternion);
  this.fitHandle.position.copy(item.position).add(this.fitOffset);
  if(fixedScale)item.parent.localToWorld(this.fitHandle.position);
  this.fitHandle.updateMatrixWorld(true);
 }
 select(id,show=false){
  this.selected=id;
  const item=this.items.get(id);
  if(show&&item?.visible&&item===this.fitObject)return;
  this.clearFitHandle();
  if(!show||!item?.visible||!item.parent)return;
  item.updateWorldMatrix(true,true);
  const bounds=new T.Box3().setFromObject(item,true);
  if(bounds.isEmpty())return;
  this.fitCenter.copy(item.worldToLocal(bounds.getCenter(new T.Vector3())));
  this.fitObject=item;
  (this.transform.mode==='scale'?this.scene:item.parent).add(this.fitHandle);
  this.syncFitHandle();this.transform.attach(this.fitHandle);
 }
 showLimbHandle(id,position,move,start){
  this.select(id,false);
  this.transform.setMode('translate');
  this.limbHandle={id,position,move,start};
  this.scene.add(this.fitHandle);
  this.fitHandle.quaternion.identity();
  this.fitHandle.scale.setScalar(1);
  this.syncFitHandle();
  this.transform.attach(this.fitHandle);
 }
 setMode(mode){
  this.transform.setMode(mode);
  if(this.fitObject){
   (mode==='scale'?this.scene:this.fitObject.parent).add(this.fitHandle);
   this.syncFitHandle();
  }
  if(mode!=='rotate'&&this.rotationReadout)this.rotationReadout.hidden=true;
 }
 trimHiddenItems(activeId){
  const active=this.items.get(activeId);
  if(active){this.items.delete(activeId);this.items.set(activeId,active);}
  const hidden=[...this.items].filter(([id,group])=>id!==activeId&&!group.visible);
  function bytes(group){
   const arrays=new Set(),textures=new Set();
   group.traverse(mesh=>{
    for(const attribute of Object.values(mesh.geometry?.attributes||{}))arrays.add((attribute.array||attribute.data?.array)?.buffer);
    if(mesh.geometry?.index)arrays.add(mesh.geometry.index.array.buffer);
    for(const material of Array.isArray(mesh.material)?mesh.material:[mesh.material]){
     for(const value of Object.values(material||{}))if(value?.isTexture)textures.add(value);
    }
   });
   return [...arrays].reduce((sum,array)=>sum+(array?.byteLength||0),0)
    +[...textures].reduce((sum,texture)=>sum+(texture.image?.width||0)*(texture.image?.height||0)*16/3,0);
  }
  let retained=0,total=0;
  for(const [id,group]of hidden.reverse()){
   const size=bytes(group);
   if(retained>=12||total+size>160*1024*1024)this.removeItem(id);
   else{retained++;total+=size;}
  }
 }
 applyClothingAttachment(id,attachment){
  const group=this.items.get(id);
  if(!group)return;
  const wasRigid=!!group.parent?.userData.rigidClothingPivot;
  if(attachment&&!wasRigid&&group.userData.weighted)this.bindItem(id,false);
  this.setRigidAttachment(id,attachment);
  if(!attachment&&wasRigid&&group.userData.weighted)this.bindItem(id,true);
 }
 createRigidAttachment(name,id){
  const bone=this.boneMap?.[name];
  if(!bone)return null;
  const group=this.items.get(id),reference=this.boneMap?.[group?.userData.propBone]||this.world;
  reference.updateWorldMatrix(true,false);
  bone.updateWorldMatrix(true,false);
  return {name,inverse:bone.matrixWorld.clone().invert().multiply(reference.matrixWorld).toArray()};
 }
 setRigidAttachment(id,attachment){
  const group=this.items.get(id);
  if(!group)return;
  const previous=group.parent;
  if(previous?.userData.rigidClothingPivot){
   (this.boneMap?.[group.userData.propBone]||this.world).add(group);
   previous.removeFromParent();
  }
  const bone=this.boneMap?.[attachment?.name];
  if(bone){
   const pivot=new T.Group();
   pivot.userData.rigidClothingPivot=true;
   pivot.matrixAutoUpdate=false;
   pivot.matrix.fromArray(attachment.inverse);
   bone.add(pivot);
   pivot.add(group);
  }
  this.frameDirty=true;
 }
 removeItem(id){this.frameDirty=true;const obj=this.items.get(id);if(obj){if(this.fitObject===obj||this.limbHandle?.id===id)this.clearFitHandle();const parent=obj.parent;obj.removeFromParent();if(parent?.userData.rigidClothingPivot)parent.removeFromParent();this.dispose(obj);this.items.delete(id);}}
 bindItem(id,enabled){const obj=this.items.get(id);if(!obj)return{ok:false,message:'Choose clothing first.'};if(enabled&&this.isNative&&obj.children[0]?.userData.gta6)return{ok:false,message:'Preview uses the GTA VI rig. Convert the piece to GTA V to animate it on this character.'};const meshes=[];obj.traverse(m=>{if(m.isSkinnedMesh)meshes.push(m);});if(!meshes.length)return{ok:false,message:'This model has no skin weights. It needs rigging before it can follow the character.'};if(!enabled){meshes.forEach(m=>{if(this.originalBindings.has(m)){const original=this.originalBindings.get(m);m.bind(original.skeleton,original.bind);m.bindMode=original.mode;m.onBeforeRender=original.beforeRender;m.onBeforeShadow=original.beforeShadow;}});return{ok:true,message:'Using the clothing’s original skeleton.'};}if(!this.skeleton)return{ok:false,message:'The character has no skeleton. Import a rigged character.'};const map=new Map(this.bones.map(b=>[norm(b.name),b])),tags=new Map(this.bones.filter(b=>b.userData.tag!==undefined).map(b=>[b.userData.tag,b])),bindings=new Map(),plans=[];for(const mesh of meshes){const source=this.originalBindings.get(mesh)?.skeleton||mesh.skeleton;let binding=bindings.get(source);if(!binding){const matched=source.bones.map(b=>tags.get(b.userData.tag)||map.get(norm(b.name))),missing=source.bones.filter((_,i)=>!matched[i]);if(missing.length)return{ok:false,message:`Skeleton does not match: ${missing.slice(0,3).map(b=>b.name).join(', ')}. Use clothing and a character exported with the same rig.`};binding=new T.Skeleton(matched,source.boneInverses.map(m=>m.clone()));bindings.set(source,binding);}plans.push({mesh,source,binding});}for(const{mesh,source,binding}of plans){if(!this.originalBindings.has(mesh))this.originalBindings.set(mesh,{skeleton:source,bind:mesh.bindMatrix.clone(),mode:mesh.bindMode,beforeRender:mesh.onBeforeRender,beforeShadow:mesh.onBeforeShadow});mesh.bind(binding,this.originalBindings.get(mesh).bind);mesh.bindMode='detached';const correctRotation=()=>{mesh.bindMatrixInverse.copy(mesh.bindMatrix).invert().multiply(this.world.matrixWorld.clone().invert());};this.originalBindings.get(mesh).correctRotation=correctRotation;mesh.onBeforeRender=correctRotation;installAlphaDepth(mesh);mesh.onBeforeShadow=correctRotation;}return{ok:true,message:'Attached by matching bone names. Verify the rest pose and movement.'};}
 syncPoseForPicking(){
  this.world.updateMatrixWorld(true);
  this.world.traverseVisible(mesh=>{
   const correctRotation=this.originalBindings.get(mesh)?.correctRotation;
   if(correctRotation&&mesh.onBeforeShadow===correctRotation)correctRotation();
  });
 }
 alignGta6Clothing(model){
  // SixNG drawables share a centered, +Z-forward origin. The GTA V preview
  // raises its bind origin to the character's base height and faces -Z.
  model.position.y=this.isNative?this.characterBaseY:0;
  model.rotation.y=this.isNative?Math.PI:0;
 }
 async loadCharacter(asset,assets,prepared=null,{keepPrevious=false}={}){
  this.previewRevision=(this.previewRevision||0)+1;
  this.frameDirty=true;
  const model=prepared||await this.loadModel(asset,assets);
  if(model.userData.pskSource){
   const {restorePskExportSkin}=await import('./psk.js');
   const sourceMeshes=[];
   model.traverse(mesh=>{if(mesh.isMesh&&pskFitReference(mesh))sourceMeshes.push(mesh);});
   for(const mesh of sourceMeshes){
    if(restorePskExportSkin(mesh,mesh))mesh.geometry.dispose();
   }
  }
  let skeleton=null;model.traverse(m=>{if(m.isSkinnedMesh&&!skeleton)skeleton=m.skeleton;});this.transform.detach();if(this.character){
  this.mixer?.stopAllAction();
  this.resetPose();
  if(this.character!==model){this.character.removeFromParent();if(!keepPrevious)this.dispose(this.character);}
 }this.character=model;this.defaultPedGender=null;this.nativeHeelOffset=model.userData.renderExpressions?.heelOffset||0;this.scene.userData.gtaHeelOffset=this.nativeHeelOffset;this.characterAssetID=asset.id;this.characterBaseY=model.position.y;this.pendingGround=true;this.heelDeltas=[];if(model.parent!==this.world)this.world.add(model);this.isDemo=false;this.isNative=!!model.userData.native;this.clips=model.animations||[];this.mixer=new T.AnimationMixer(model);this.action=null;this.skeleton=skeleton||model.nativeSkeleton;this.bones=this.skeleton?.bones||[];this.boneMap=Object.fromEntries(this.bones.map(b=>[b.name,b]));this.rest=new Map(this.bones.map(b=>[b,{p:b.position.clone(),q:b.quaternion.clone()}]));model.traverse(m=>{if(m.isMesh){m.castShadow=true;m.receiveShadow=true;m.userData.body=true;}});if(model.userData.clothData)model.clothPreview=new ClothPreview(this,model,model.userData.clothData);this.refreshSkeleton();
 for(const [id,group] of this.items){
  const clothing=group.children[0];
  if(!clothing?.userData.gta6)continue;
  this.bindItem(id,false);
  this.alignGta6Clothing(clothing);
  if(model.userData.gta6&&group.userData.weighted)this.bindItem(id,true);
 }
 this.frame();return{clips:this.clips.map(c=>c.name),bones:this.bones.length};}
 playClip(index){this.frameDirty=true;if(!this.mixer)return;this.mixer.stopAllAction();this.resetPose();this.action=null;if(index!==''&&this.clips[Number(index)]){this.action=this.mixer.clipAction(this.clips[Number(index)]);this.action.reset().play();this.mixer.update(0);}}
 setMotion(name){this.motion=name;if(this.isDemo)return true;if(name==='arms'){const yaw=this.world.rotation.y;this.world.rotation.y=0;this.world.updateMatrixWorld(true);this.playClip('');if(this.isNative){const root=this.boneMap.SKEL_ROOT,idle=this.clips.find(c=>/idle/i.test(c.name)),track=idle?.tracks.find(t=>t.name==='SKEL_ROOT.quaternion');const facing=this.character.userData.restRootQuaternion||track?.values;if(root&&facing)root.quaternion.fromArray(facing).normalize();for(const side of ['L','R']){const arm=this.boneMap['SKEL_'+side+'_UpperArm'],forearm=this.boneMap['SKEL_'+side+'_Forearm'];if(!arm||!forearm)continue;this.character.updateMatrixWorld(true);const start=arm.getWorldPosition(new T.Vector3()),end=forearm.getWorldPosition(new T.Vector3()),direction=end.sub(start).normalize(),target=new T.Vector3((start.x<0?-1:1)*Math.SQRT1_2,-Math.SQRT1_2,0),parent=arm.parent.getWorldQuaternion(new T.Quaternion()),world=arm.getWorldQuaternion(new T.Quaternion()),delta=new T.Quaternion().setFromUnitVectors(direction,target);arm.quaternion.copy(parent.invert().multiply(delta).multiply(world));const hand=this.boneMap['SKEL_'+side+'_Hand'];if(hand){this.character.updateMatrixWorld(true);const direction=hand.getWorldPosition(new T.Vector3()).sub(forearm.getWorldPosition(new T.Vector3())).normalize(),p=forearm.parent.getWorldQuaternion(new T.Quaternion()),q=forearm.getWorldQuaternion(new T.Quaternion());forearm.quaternion.copy(p.invert().multiply(new T.Quaternion().setFromUnitVectors(direction,target)).multiply(q));}}}this.world.rotation.y=yaw;this.world.updateMatrixWorld(true);return true;}const aliases={idle:/idle|stand/i,walk:/walk/i,run:/run|sprint/i,wave:/wave|greet/i,dance:/dance|disco/i,arms:/t.?pose|arms/i},exact=this.clips.findIndex(c=>c.name.toLowerCase()===name),preferred=this.clips.findIndex(c=>['idle','walk','run'].includes(name)&&c.name.toLowerCase()===name&&/move_[mf]@multiplayer\.ycd$/i.test(c.userData?.dictionary||'')),relaxedIdle=this.isNative&&name==='idle'?this.clips.findIndex(c=>c.name.toLowerCase()===name&&/^move_[mf]@casual@a\.ycd$/i.test(c.userData?.dictionary||'')):-1,generic=this.clips.findIndex(c=>['idle','walk'].includes(name)&&c.name.toLowerCase()===name&&/^move_[mf]@generic\.ycd$/i.test(c.userData?.dictionary||'')),index=relaxedIdle>=0?relaxedIdle:preferred>=0?preferred:generic>=0?generic:exact>=0?exact:this.clips.findIndex(c=>aliases[name]?.test(c.name));if(index>=0){this.playClip(index);return index;}this.playClip('');return false;}
 setBodyPose(pose={}){this.frameDirty=true;if(!this.isNative)return;const yaw=this.world.rotation.y;this.world.rotation.y=0;this.world.updateMatrixWorld(true);this.setMotion('arms');const aim=(bone,child,target)=>{if(!bone||!child)return;this.character.updateMatrixWorld(true);const direction=child.getWorldPosition(new T.Vector3()).sub(bone.getWorldPosition(new T.Vector3())).normalize(),parent=bone.parent.getWorldQuaternion(new T.Quaternion()),world=bone.getWorldQuaternion(new T.Quaternion());bone.quaternion.copy(parent.invert().multiply(new T.Quaternion().setFromUnitVectors(direction,target)).multiply(world));};for(const side of ['L','R']){const arm=this.boneMap['SKEL_'+side+'_UpperArm'],forearm=this.boneMap['SKEL_'+side+'_Forearm'],hand=this.boneMap['SKEL_'+side+'_Hand'];if(!arm||!forearm||!hand)continue;this.character.updateMatrixWorld(true);const sign=arm.getWorldPosition(new T.Vector3()).x<0?-1:1,angle=T.MathUtils.degToRad(T.MathUtils.clamp(Number(pose[side==='L'?'leftArm':'rightArm']??45),-80,80)),bend=T.MathUtils.degToRad(T.MathUtils.clamp(Number(pose.elbows)||0,0,120)),direction=new T.Vector3(sign*Math.cos(angle),-Math.sin(angle),0);aim(arm,forearm,direction);aim(forearm,hand,direction.clone().multiplyScalar(Math.cos(bend)).add(new T.Vector3(0,0,-Math.sin(bend))));}this.world.rotation.y=yaw;this.world.updateMatrixWorld(true);}
 setHairColour(colour){this.hairColour=colour;const tint=mesh=>{if(!mesh.isMesh||!mesh.material?.userData.hair)return;mesh.material.color.set(colour);mesh.material.sheenColor?.copy(mesh.material.color);};this.character?.traverse(tint);for(const group of this.items.values())group.traverse(tint);this.frameDirty=true;}
 groundCharacter(){
  if(!this.isNative||!this.character)return;
  this.world.updateMatrixWorld(true);
  const meshes=[];
  const usable=mesh=>mesh.isMesh&&mesh.geometry.attributes.position.count>12;
  for(const group of this.items.values())if(group.visible)group.traverse(mesh=>{
   if(usable(mesh)&&(group.userData.component==='feet'||mesh.userData.component==='feet'))meshes.push(mesh);
  });
  if(!meshes.length){
   const pants=this.items.get(this.integratedFootwear);
   if(pants?.visible)pants.traverseVisible(mesh=>{
    if(usable(mesh)&&!mesh.userData.normalsOnly&&!mesh.userData.designLayer)meshes.push(mesh);
   });
  }
  if(!meshes.length)this.character.traverse(mesh=>{
   if(usable(mesh)&&mesh.visible&&mesh.userData.component==='feet')meshes.push(mesh);
  });
  if(!meshes.length)return;
  let bottom=Infinity;
  const point=new T.Vector3();
  for(const mesh of meshes){
   mesh.onBeforeRender?.();
   mesh.skeleton?.update();
   for(let i=0;i<mesh.geometry.attributes.position.count;i++){
    mesh.getVertexPosition(i,point).applyMatrix4(mesh.matrixWorld);
    bottom=Math.min(bottom,point.y);
   }
  }
  if(!Number.isFinite(bottom))return;
  let floor=.008;
  if(this.environment?.visible){
   if(this.groundEnvironment!==this.environment){
    this.environment.updateWorldMatrix(true,true);
    const ray=new T.Raycaster(new T.Vector3(0,.25,0),new T.Vector3(0,-1,0),0,.5);
    const hits=ray.intersectObject(this.environment,true);
    this.groundFloor=hits.length?hits[0].point.y+.003:.008;
    this.groundEnvironment=this.environment;
   }
   floor=this.groundFloor;
  }
  const delta=floor-bottom;
  if(Math.abs(delta)>.0005&&Math.abs(delta)<.5){
   this.world.position.y+=delta;
   this.world.updateMatrixWorld(true);
   this.frameDirty=true;
  }
 }
 async thumbnail(item,assets,prepared=null,options={}){
  // Model extraction stays parallel; one shared GPU context renders in order.
  const render=()=>withThumbnailDeadline(signal=>measure('thumbnail.render',()=>renderThumbnail(this,item,assets,prepared,{...options,signal})),options.signal);
  const pending=(this.thumbnailRenderTail||Promise.resolve()).then(render);
  this.thumbnailRenderTail=pending.catch(()=>{});return (await pending).encoded;
 }
 frame(){
  if(this.character?.userData.gta6){
   this.world.updateMatrixWorld(true);
   const bounds=new T.Box3().setFromObject(this.character,true);
   if(bounds.isEmpty())return;
   const size=bounds.getSize(new T.Vector3()),center=bounds.getCenter(new T.Vector3());
   const halfFov=Math.tan(T.MathUtils.degToRad(this.camera.fov/2));
   const distance=.6*Math.max(size.y,size.x/this.camera.aspect)/halfFov+size.z/2;
   this.controls.target.copy(center);
   this.camera.position.copy(center).z+=distance;
   this.controls.update();this.frameDirty=true;
   return;
  }
  if(this.environment||this.isNative&&this.studioBackdrop){this.camera.fov=T.MathUtils.clamp(T.MathUtils.radToDeg(2*Math.atan(Math.tan(T.MathUtils.degToRad(19))/this.camera.aspect)),48,80);this.camera.updateProjectionMatrix();this.controls.target.set(0,.95,0);this.camera.position.set(0,1.18,-2.6);this.controls.update();return;}
  const box=new T.Box3().setFromObject(this.character);if(box.isEmpty())return;
  const size=box.getSize(new T.Vector3()),center=box.getCenter(new T.Vector3()),d=Math.max(size.y,size.x,1)*1.8;
  this.controls.target.copy(center);this.camera.position.copy(center).add(new T.Vector3(d*.45*(this.isNative?-1:1),d*.15,d*(this.isNative?-1:1)));this.controls.update();
 }
 bodyVisible(value){this.frameDirty=true;this.character.traverse(mesh=>{if(mesh.isMesh)mesh.visible=value&&!mesh.userData.normalsOnly&&(!mesh.userData.body||!this.hiddenBaseParts?.has(mesh.userData.component));});}
 wireframe(value){this.frameDirty=true;this.world.traverse(m=>{if(m.isMesh)for(const material of(Array.isArray(m.material)?m.material:[m.material]))material.wireframe=value;});}
 dark(studio){
  if(studio&&!this.studioBackdrop){
   this.studioBackdrop=createStudioBackdrop();
   this.studioShadow=new T.Mesh(this.floor.geometry,new T.ShadowMaterial({color:0x15202d,opacity:.28,depthWrite:false}));
   this.studioShadow.rotation.copy(this.floor.rotation);
   this.studioShadow.position.y=.003;
   this.studioShadow.receiveShadow=true;
   this.scene.add(this.studioShadow);
  }
  this.scene.background=studio?this.studioBackdrop:new T.Color('#f2f4ed');
  if(this.studioShadow)this.studioShadow.visible=studio;
  if(this.environment)this.environment.visible=!studio;
  this.constrainCamera();
  this.floor.visible=this.podium.visible=this.ring.visible=!studio&&!this.environment;
  this.groundCharacter();
  this.setLighting(this.lightingMode||'warm');
 }
 tick(){if(this.loading){this.clock.getDelta();return;}const dt=Math.min(this.clock.getDelta(),.05);if(this.playing){this.elapsed+=dt*this.speed;if(this.isDemo)this.pose(this.elapsed);else if(this.action){this.mixer.update(dt*this.speed);if(this.isNative)for(const [roll,source] of [['RB_L_ThighRoll','SKEL_L_Thigh'],['RB_R_ThighRoll','SKEL_R_Thigh']])if(this.boneMap[roll]&&this.boneMap[source])this.boneMap[roll].quaternion.copy(this.boneMap[source].quaternion);}}if(this.isNative){this.character.position.y=this.characterBaseY||0;for(const name of ['MH_Hair_Scale','MH_Hair_Crown']){const bone=this.boneMap[name];if(bone){bone.userData.originalHairScale??=bone.scale.toArray();const [x,y,z]=bone.userData.originalHairScale,haircut=this.haircut||0;bone.scale.set(x*(1-haircut*.35),y*(1-haircut*.35),z*(1-haircut*.6));}}}if(this.pendingGround){this.pendingGround=false;this.groundCharacter();}if(this.autoRotate)this.world.rotation.y+=dt*.3;this.controls.update();let clothMoving=false;if(this.character.clothPreview&&this.clothEnabled){this.character.clothPreview.update(dt);clothMoving=true;}for(const group of this.items.values())if(group.visible&&group.clothPreview&&this.clothEnabled){group.clothPreview.update(dt);clothMoving=true;}const moving=this.playing&&(this.isDemo||this.action);if(this.frameDirty||moving||clothMoving||this.lastYaw!==this.world.rotation.y){this.frameDirty=false;this.lastYaw=this.world.rotation.y;if(!this.transform.dragging&&(this.limbHandle||this.fitObject&&this.transform.mode==='scale'))this.syncFitHandle();this.renderer.render(this.scene,this.camera);}}
 applyMeshEdits(id,edits){this.frameDirty=true;let index=0;this.items.get(id)?.traverse(m=>{if(!m.isMesh)return;const positions=edits[index++];if(positions&&positions.length===m.geometry.attributes.position.array.length){m.geometry.attributes.position.array.set(positions);m.geometry.attributes.position.needsUpdate=true;m.geometry.computeVertexNormals();m.geometry.computeBoundingSphere();m.geometry.computeBoundingBox();}});}
 meshSnapshot(id){const positions=[];this.items.get(id)?.traverse(m=>{if(m.isMesh)positions.push(Array.from(m.geometry.attributes.position.array));});return positions;}
 enableSculpt(enabled,options,callback){
  this.sculptEnabled=enabled;this.sculptOptions=options;this.sculptCallback=callback;
  if(this.sculptSetup)return;this.sculptSetup=true;const dom=this.renderer.domElement,ray=new T.Raycaster(),mouse=new T.Vector2();let down=false;
  const stroke=e=>{this.frameDirty=true;if(!this.sculptEnabled||!this.selected)return;const rect=dom.getBoundingClientRect();mouse.set((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1);ray.setFromCamera(mouse,this.camera);const group=this.items.get(this.selected);if(!group)return;this.world.updateMatrixWorld(true);const hit=ray.intersectObject(group,true)[0];if(!hit?.object.isMesh)return;const mesh=hit.object,g=mesh.geometry,pos=g.attributes.position,normal=g.attributes.normal,opt=this.sculptOptions(),radius=opt.radius,strength=opt.strength*(opt.mode==='push'?-1:1),worldPoint=new T.Vector3(),original=Array.from(pos.array),localHit=mesh.worldToLocal(hit.point.clone());let adjacent=g.userData.sculptAdjacent;if(!adjacent){adjacent=Array.from({length:pos.count},()=>new Set());const ix=g.index;for(let t=0;t<(ix?.count||pos.count);t+=3){const ids=[0,1,2].map(j=>ix?ix.getX(t+j):t+j);for(const a of ids)for(const b of ids)if(a!==b)adjacent[a].add(b);}g.userData.sculptAdjacent=adjacent;}
   for(let i=0;i<pos.count;i++){mesh.getVertexPosition(i,worldPoint);mesh.localToWorld(worldPoint);const distance=worldPoint.distanceTo(hit.point);if(distance>radius)continue;const weight=(1-distance/radius)**2;if(opt.mode==='smooth'){let total=0,x=0,y=0,z=0;for(const j of adjacent[i]){x+=original[j*3];y+=original[j*3+1];z+=original[j*3+2];total++;}if(total){const blend=Math.min(.4,Math.abs(strength)*15)*weight;pos.setXYZ(i,T.MathUtils.lerp(original[i*3],x/total,blend),T.MathUtils.lerp(original[i*3+1],y/total,blend),T.MathUtils.lerp(original[i*3+2],z/total,blend));}}else if(opt.mode==='pinch'&&normal){const delta=localHit.clone().sub(new T.Vector3().fromBufferAttribute(pos,i)),n=new T.Vector3().fromBufferAttribute(normal,i);delta.addScaledVector(n,-delta.dot(n)).multiplyScalar(Math.min(.5,Math.abs(strength)*15)*weight);pos.setXYZ(i,pos.getX(i)+delta.x,pos.getY(i)+delta.y,pos.getZ(i)+delta.z);}else if(normal)pos.setXYZ(i,pos.getX(i)+normal.getX(i)*strength*weight,pos.getY(i)+normal.getY(i)*strength*weight,pos.getZ(i)+normal.getZ(i)*strength*weight);}
   pos.needsUpdate=true;g.computeVertexNormals();g.computeBoundingSphere();g.computeBoundingBox();
  };
  dom.addEventListener('pointerdown',e=>{if(!this.sculptEnabled||e.button!==0)return;e.stopImmediatePropagation();down=true;this.controls.enabled=false;this.playing=false;dom.setPointerCapture(e.pointerId);this.sculptBefore=this.meshSnapshot(this.selected);stroke(e);},true);
  dom.addEventListener('pointermove',e=>{if(down){e.stopImmediatePropagation();stroke(e);}},true);
  const end=e=>{if(!down)return;e.stopImmediatePropagation();down=false;this.controls.enabled=true;this.sculptCallback(this.meshSnapshot(this.selected),this.sculptBefore);};dom.addEventListener('pointerup',end,true);dom.addEventListener('pointercancel',end,true);
 }
 async exportItem(id){
  if(!this.items.has(id))throw Error('Choose a clothing model first.');
  const copy=clone(this.world),originals=[],removals=[],sourceMeshes=[],restored=[];
  this.world.traverse(object=>originals.push(object));
  copy.rotation.y=0;
  copy.updateMatrixWorld(true);
  let index=0;
  copy.traverse(object=>{
   const original=originals[index++];
   if((object.isMesh&&object.userData.body)||(object.userData.itemId&&object.userData.itemId!==id))removals.push(object);
   if(object.isMesh&&pskFitReference(original))sourceMeshes.push([original,object]);
  });
  removals.forEach(object=>object.removeFromParent());
  const visibleExport=new Set();
  copy.traverse(object=>{visibleExport.add(object);object.userData={};});
  try{
   if(sourceMeshes.length){
    const {restorePskExportSkin}=await import('./psk.js');
    for(const [original,object] of sourceMeshes){
     if(!visibleExport.has(object))continue;
     const mesh=restorePskExportSkin(original,object);
     if(mesh)restored.push(mesh);
    }
   }
   return await new GLTFExporter().parseAsync(copy,{binary:true,onlyVisible:false,animations:[]});
  }finally{
   for(const mesh of restored){mesh.geometry.dispose();mesh.skeleton.dispose();}
  }
 }
 dispose(obj,{retainMaterials=false}={}){const materials=[];obj.traverse(m=>{m.geometry?.dispose();if(m.material)materials.push(...(Array.isArray(m.material)?m.material:[m.material]));m.nativeSkeleton?.dispose();if(m.isSkinnedMesh&&m.skeleton!==this.skeleton)m.skeleton?.dispose();});if(retainMaterials)return materials;this.disposeMaterials(materials);}
 itemBounds(id,camera=null){this.world.updateMatrixWorld(true);return posedBounds(this.items.get(id),camera);}
 stats(){let triangles=0,meshes=0;this.world.traverseVisible(m=>{if(m.isMesh){meshes++;triangles+=(m.geometry.index?.count||m.geometry.attributes.position?.count||0)/3;}});return`${meshes} meshes · ${Math.round(triangles).toLocaleString()} triangles`;}
}
