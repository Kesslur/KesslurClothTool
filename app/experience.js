import {openNativePhoto} from './desktop_bridge.js';
import {Box3,Raycaster,Vector2,Vector3} from 'three';
import {setupInspection} from './inspection.js';
import {setupWardrobePicker} from './wardrobe_picker.js';
import {setupImportFeedback} from './import_feedback.js';
import {posedBounds} from './posed_bounds.js';
function captureCollage({renderer,scene,camera,world,character,items,isNative},resolution){
 const source=renderer.domElement;
 const previewSize=renderer.getSize(new Vector2());
 const pixelRatio=renderer.getPixelRatio();
 const collage=document.createElement('canvas');
 const context=collage.getContext('2d');
 const view=camera.clone();
 view.clearViewOffset();
 view.aspect=1;
 view.updateProjectionMatrix();
 const yaw=world.rotation.y;
 const angles=[0,Math.PI,Math.PI/2,-Math.PI/2];
 try{
  const meshes=[];
  for(const subject of [character,...items.values()])subject.traverseVisible(mesh=>{
   if(mesh.isMesh&&mesh.geometry.attributes.position)meshes.push(mesh);
  });
  world.rotation.y=0;
  world.updateMatrixWorld(true);
  const bounds=new Box3();
  for(const mesh of meshes)bounds.expandByObject(mesh);
  if(bounds.isEmpty())throw Error('The preview has no visible model.');
  const pivot=world.getWorldPosition(new Vector3());
  const center=new Vector3(pivot.x,(bounds.min.y+bounds.max.y)/2,pivot.z);
  const distance=bounds.getSize(new Vector3()).length()+center.distanceTo(bounds.getCenter(new Vector3()));
  view.position.copy(center);
  view.position.z+=distance*(isNative?-1:1);
  view.lookAt(center);
  view.updateMatrixWorld(true);
  const vertex=new Vector3();
  const frames=angles.map(angle=>{
   world.rotation.y=angle;
   world.updateMatrixWorld(true);
   const silhouette=new Box3();
   for(const mesh of meshes){
    mesh.skeleton?.update();
    for(let i=0;i<mesh.geometry.attributes.position.count;i++){
     mesh.getVertexPosition(i,vertex).applyMatrix4(mesh.matrixWorld).project(view);
     silhouette.expandByPoint(vertex);
    }
   }
   return {
    center:silhouette.getCenter(new Vector3()),
    width:silhouette.max.x-silhouette.min.x,
    height:silhouette.max.y-silhouette.min.y
   };
  });
  const aspect=Math.max(1024/1200,...frames.map(frame=>frame.width/frame.height));
  const maxSide=resolution/2;
  const height=Math.min(maxSide,Math.floor((maxSide-2)/aspect)+2);
  const width=Math.min(maxSide,Math.ceil((height-2)*aspect)+2);
  if(!Number.isFinite(aspect)||height<3)throw Error('The model has no usable photo bounds.');
  collage.width=width*2;
  collage.height=height*2;
  renderer.setDrawingBufferSize(width,height,1);
  for(const [index,frame] of frames.entries()){
   // Crop the square projection in scene space so each silhouette gets one pixel of vertical padding.
   const cropHeight=frame.height*height/(height-2);
   const cropWidth=cropHeight*width/height;
   view.setViewOffset(2,2,1+frame.center.x-cropWidth/2,1-frame.center.y-cropHeight/2,cropWidth,cropHeight);
   world.rotation.y=angles[index];
   renderer.render(scene,view);
   context.drawImage(source,index%2*width,Math.floor(index/2)*height,width,height);
  }
 }finally{
  world.rotation.y=yaw;
  renderer.setDrawingBufferSize(previewSize.x,previewSize.y,pixelRatio);
  renderer.render(scene,camera);
 }
 return new Promise((resolve,reject)=>collage.toBlob(blob=>blob?resolve(blob):reject(Error('Could not encode the PNG.')),'image/png'));
}
function captureCurrentView({renderer,scene,camera},resolution,view=camera){
 const source=renderer.domElement;
 const previewSize=renderer.getSize(new Vector2());
 const pixelRatio=renderer.getPixelRatio();
 const scale=resolution/Math.max(source.width,source.height);
 const image=document.createElement('canvas');
 image.width=Math.max(1,Math.round(source.width*scale));
 image.height=Math.max(1,Math.round(source.height*scale));
 try{
  renderer.setDrawingBufferSize(image.width,image.height,1);
  renderer.render(scene,view);
  image.getContext('2d').drawImage(source,0,0);
 }finally{
  renderer.setDrawingBufferSize(previewSize.x,previewSize.y,pixelRatio);
  renderer.render(scene,camera);
 }
 return new Promise((resolve,reject)=>image.toBlob(blob=>blob?resolve(blob):reject(Error('Could not encode the PNG.')),'image/png'));
}

function closeUpDepth(room,subject,center=new Vector2()){
 const {camera,controls}=room;
 const meshes=[];
 subject.forEach(mesh=>{
  if(!mesh.isMesh||!mesh.geometry?.attributes.position||mesh.userData.normalsOnly)return;
  if(mesh.isSkinnedMesh){
   mesh.computeBoundingSphere();
   if(mesh.boundingBox)mesh.computeBoundingBox();
  }
  meshes.push(mesh);
 });
 const ray=new Raycaster(),pointer=new Vector2(),point=new Vector3();
 const depthOf=worldPoint=>-point.copy(worldPoint).applyMatrix4(camera.matrixWorldInverse).z;
 // Use the garment beneath the center of the frame, including after a pan.
 // Nearby rays can still find a surface when the center falls in a gap.
 for(const [x,y] of [[0,0],[0,.4],[0,-.4],[-.4,0],[.4,0]]){
  pointer.set(Math.max(-1,Math.min(1,center.x+x)),Math.max(-1,Math.min(1,center.y+y)));
  ray.setFromCamera(pointer,camera);
  for(const hit of ray.intersectObjects(meshes,false)){
   const depth=depthOf(hit.point);
   if(depth>camera.near&&depth<camera.far)return depth;
  }
 }
 return Math.max(camera.near*2,depthOf(controls.target));
}

function equippedPhotoGarment(room,item){
 const garment=item?.visible&&room.items.get(item.id);
 if(!garment?.visible)throw Error('Equip the selected garment first.');
 return garment;
}

function garmentPhotoCamera(room,garment,patch=null){
 room.camera.updateMatrixWorld(true);
 const view=room.camera.clone();
 view.updateMatrixWorld(true);
 // Move the photo camera back before projecting the crop. Bare hands and other
 // equipped pieces can sit even closer to the lens than the selected garment.
 const subject=posedBounds(room.world).applyMatrix4(view.matrixWorldInverse);
 if(subject.isEmpty()||!Number.isFinite(subject.max.z-subject.min.z))throw Error('The selected garment has no usable photo bounds.');
 const depth=subject.max.z-subject.min.z;
 const clearance=Math.max(.35,1.5*depth,2*view.near);
 const retreat=Math.max(0,subject.max.z+clearance);
 if(!retreat)return room.camera;
 const subjectMeshes=patch?.meshes||[];
 if(!patch)garment.traverseVisible(mesh=>subjectMeshes.push(mesh));
 const focus=closeUpDepth(room,subjectMeshes,patch?.center);
 const magnification=(focus+retreat)/focus;
 // Match the viewport at the focal surface with a longer lens, even for an
 // off-center projection. The arm and hand can no longer crowd the lens.
 view.translateZ(retreat);
 view.zoom*=magnification;
 view.filmOffset/=magnification;
 view.far=Math.max(view.far,retreat-subject.min.z+clearance);
 view.updateProjectionMatrix();
 return view;
}

function captureEmbeddedPatch(room,garment,resolution){
 const layers=new Map();
 garment.traverseVisible(mesh=>{
  const name=mesh.material?.userData?.designTextureName;
  if(!mesh.isMesh||!name||!mesh.material.map)return;
  if(!layers.has(name))layers.set(name,[]);
  layers.get(name).push(mesh);
 });
 const view=room.camera;
 let patch=null,nearest=Infinity;
 for(const meshes of layers.values()){
  const bounds=new Box3();
  for(const mesh of meshes)bounds.union(posedBounds(mesh,view));
  if(bounds.isEmpty()||bounds.min.x>1||bounds.max.x< -1||bounds.min.y>1||bounds.max.y< -1)continue;
  const {x,y}=bounds.getCenter(new Vector3());
  const distance=x*x+y*y;
  if(distance<nearest){
   nearest=distance;
   patch={meshes,center:new Vector2(Math.max(-1,Math.min(1,x)),Math.max(-1,Math.min(1,y)))};
  }
 }
 if(!patch)throw Error('Frame an embedded patch on the selected garment.');
 const camera=garmentPhotoCamera(room,garment,patch);
 const visible=new Set(patch.meshes),hidden=[];
 room.world.traverseVisible(mesh=>{
  if(mesh.isMesh&&!visible.has(mesh))hidden.push(mesh);
 });
 try{
  for(const mesh of hidden)mesh.visible=false;
  return captureCurrentView(room,resolution,camera);
 }finally{
  for(const mesh of hidden)mesh.visible=true;
 }
}

function captureTransparent(room,capture){
 const {renderer,scene,camera}=room;
 const background=scene.background,alpha=renderer.getClearAlpha();
 const props=[room.environment,room.floor,room.podium,room.ring,room.studioShadow,room.skeletonHelper,room.transform?.getHelper()]
  .filter(Boolean).map(object=>[object,object.visible]);
 try{
  scene.background=null;
  renderer.setClearAlpha(0);
  for(const [object] of props)object.visible=false;
  return capture();
 }finally{
  scene.background=background;
  renderer.setClearAlpha(alpha);
  for(const [object,visible] of props)object.visible=visible;
  renderer.render(scene,camera);
 }
}

export function setupExperience(c){
 const {$,getRoom,getProject,current,api,toast}=c;
 const photos=document.createElement('details');
 photos.id='camera-photo-menu';
 photos.className='camera-tools';
 photos.innerHTML='<summary id="camera-collage" aria-label="Take outfit photo" title="Take outfit photo"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M3 7h4l2-3h6l2 3h4v13H3z"/><circle cx="12" cy="13" r="4"/></svg></summary><div class="camera-menu"><label class="photo-resolution">Resolution<select id="photo-resolution"><option value="1280">HD / 720p</option><option value="1920">Full HD / 1080p</option><option value="2560" selected>QHD / 1440p</option><option value="3840">4K UHD</option></select></label><div class="photo-options"><label><input type="checkbox" id="photo-clipboard"> Copy to clipboard</label><label title="Transparent background"><input type="checkbox" id="photo-transparent" aria-label="Transparent background"> Transparent</label></div><button type="button" data-photo="current">Current view</button><button type="button" data-photo="quad">Four-angle collage</button><button type="button" data-photo="close-up" title="Keep the viewport framing">Selected garment close-up</button><button type="button" data-photo="patch" title="Capture the embedded patch nearest the center on a transparent background">Embedded patch only</button></div>';
 document.querySelector('.view-actions').append(photos);
 let takingPhoto=false;
 photos.addEventListener('click',async event=>{
  const option=event.target.closest('[data-photo]');
  if(!option||takingPhoto)return;
  const room=getRoom();
  if(!room?.character||room.loading){toast('Wait for the character preview to load.');return;}
  photos.open=false;
  takingPhoto=true;
  const mode=option.dataset.photo,copy=$('photo-clipboard').checked;
  const label=({'quad':'outfit collage','close-up':'garment close-up','patch':'embedded patch photo'})[mode]||'viewport photo';
  try{
   const resolution=Number($('photo-resolution').value);
   if(copy&&(!navigator.clipboard?.write||typeof ClipboardItem==='undefined'))throw Error('Image copying is unavailable in this browser.');
   const takePhoto=()=>{
    if(mode==='quad')return captureCollage(room,resolution);
    if(mode==='current')return captureCurrentView(room,resolution);
    const garment=equippedPhotoGarment(room,current());
    if(mode==='patch')return captureEmbeddedPatch(room,garment,resolution);
    return captureCurrentView(room,resolution,garmentPhotoCamera(room,garment));
   };
   const capture=mode==='patch'||$('photo-transparent').checked?captureTransparent(room,takePhoto):takePhoto();
   if(copy){
    await navigator.clipboard.write([new ClipboardItem({'image/png':capture})]);
    toast('Copied '+label+' to the clipboard.');
    return;
   }
   const png=await capture;
   const desktop=window.kesslurDesktop&&window.chrome?.webview;
   const result=await api(desktop?'outfit-collage?open=0':'outfit-collage',png,false,{binary:true,headers:{'Content-Type':'image/png'}});
   const opened=desktop?await openNativePhoto(result.path):result.opened;
   toast(opened?'Saved '+label+' to Pictures.':'Saved '+label+' to Pictures. Windows could not open the PNG viewer.');
  }catch(error){toast('Could not '+(copy?'copy ':'save ')+label+': '+error.message);}
  finally{takingPhoto=false;}
 });
 const cameras=document.createElement('details');cameras.id='camera-tools';cameras.className='camera-tools';cameras.innerHTML='<summary>Views</summary><div class="camera-menu"><div class="camera-presets">'+['Front','Back','Left','Right','Face','Torso','Feet'].map(name=>`<button data-camera-view="${name.toLowerCase()}">${name}</button>`).join('')+'</div><button type="button" id="camera-auto-focus" class="focus-toggle" aria-pressed="false" title="Automatically focus equipped clothing">Focus</button></div>';document.querySelector('.view-actions').prepend(cameras);
 const lighting=document.createElement('section');
 lighting.className='camera-lighting';
 lighting.setAttribute('aria-label','Preview lighting');
 lighting.append($('preview-lighting'));
 cameras.querySelector('.camera-menu').prepend(lighting);
 photos.querySelector('summary').addEventListener('click',()=>{cameras.open=false;});
 cameras.querySelector('summary').addEventListener('click',()=>{photos.open=false;});
 const cameraMenus=[cameras,photos];
 function positionCameraMenu(menu){
  if(!menu.open)return;
  const popup=menu.querySelector('.camera-menu'),trigger=menu.getBoundingClientRect();
  const below=innerHeight-trigger.bottom-8,above=trigger.top-8;
  const contentHeight=popup.scrollHeight+2;
  const openAbove=contentHeight>below&&above>below;
  popup.classList.toggle('open-above',openAbove);
  popup.style.maxHeight=Math.max(0,openAbove?above:below)+'px';
 }
 for(const menu of cameraMenus){
  menu.querySelector('summary').addEventListener('click',event=>{
   event.preventDefault();
   menu.open=!menu.open;
   positionCameraMenu(menu);
  });
  menu.addEventListener('toggle',()=>positionCameraMenu(menu));
 }
 const repositionCameraMenus=()=>cameraMenus.forEach(positionCameraMenu);
 window.addEventListener('resize',repositionCameraMenus);
 document.addEventListener('scroll',event=>{
  if(!event.target.closest?.('.camera-menu'))repositionCameraMenus();
 },true);
 function closeOutsideCameraMenus(event){
  const path=event.composedPath();
  for(const menu of cameraMenus)if(menu.open&&!path.includes(menu))menu.open=false;
 }
 for(const event of ['pointerdown','click'])document.addEventListener(event,closeOutsideCameraMenus,true);
 window.addEventListener('blur',()=>{for(const menu of cameraMenus)menu.open=false;});
 for(const menu of cameraMenus)menu.addEventListener('keydown',event=>{
  if(event.key!=='Escape'||!menu.open)return;
  menu.open=false;
  menu.querySelector('summary').focus();
 });
 let preferences={},restoring=true,ready=false,timer;
 const loaded=api('workspace-preferences').catch(()=>({}));
 function photoPreferences(){
  return {resolution:Number($('photo-resolution').value),copy:$('photo-clipboard').checked,transparent:$('photo-transparent').checked};
 }
 function restorePhotoPreferences(photo={}){
  $('photo-resolution').value=String([1280,1920,2560,3840].includes(photo.resolution)?photo.resolution:2560);
  $('photo-clipboard').checked=photo.copy===true;
  $('photo-transparent').checked=photo.transparent===true;
 }
 for(const id of ['photo-resolution','photo-clipboard','photo-transparent'])$(id).addEventListener('change',saveSoon);
 function cameraState(){const r=getRoom();return {position:r.camera.position.toArray(),target:r.controls.target.toArray(),yaw:r.world.rotation.y};}
 function restoreCamera(camera){if(!camera)return;const r=getRoom();r.camera.position.fromArray(camera.position);r.controls.target.fromArray(camera.target);r.world.rotation.y=camera.yaw||0;r.constrainCamera();r.controls.update();r.frameDirty=true;}
 function saveSoon(){if(restoring||!ready)return;clearTimeout(timer);timer=setTimeout(async()=>{const r=getRoom();preferences={...preferences,layout:document.body.dataset.layout||'standard',autoFocus:($('camera-auto-focus').getAttribute('aria-pressed')==='true'),lighting:r.lightingMode||'warm',camera:cameraState(),photo:photoPreferences(),sections:Object.fromEntries([...document.querySelectorAll('.inspector details[id]')].map(e=>[e.id,e.open]))};try{await api('workspace-preferences',preferences);}catch(error){toast('Could not save workspace preferences: '+error.message);}},250);}
 function cameraView(name){const r=getRoom();if(!r)return;const yaw={front:0,back:Math.PI,left:Math.PI/2,right:-Math.PI/2},focus={face:[1.62,.68],torso:[1.12,1.25],feet:[.22,.8]};r.world.rotation.y=yaw[name]??0;if(focus[name]){const [height,distance]=focus[name];r.controls.target.set(0,height,0);r.camera.position.set(0,height+.035,-distance);r.controls.update();}else r.frame();r.constrainCamera();r.frameDirty=true;document.querySelectorAll('[data-camera-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.cameraView===name)));cameras.open=false;saveSoon();}
 cameras.addEventListener('click',event=>{const button=event.target.closest('[data-camera-view]');if(button)cameraView(button.dataset.cameraView);});const focus=$('camera-auto-focus');
 function setFocus(enabled){focus.setAttribute('aria-pressed',String(enabled));}
 const frame=$('reset-camera');
 frame.addEventListener('click',()=>{
  cameras.open=false;
  for(const preset of cameras.querySelectorAll('[data-camera-view]'))preset.setAttribute('aria-pressed','false');
  saveSoon();
 });
 focus.onclick=()=>{setFocus(focus.getAttribute('aria-pressed')!=='true');saveSoon();};frame.before(focus);cameras.querySelector('.camera-presets').append(frame);
 document.addEventListener('clothroom-inspector',()=>{
  if(!ready||!($('camera-auto-focus').getAttribute('aria-pressed')==='true'))return;
  const item=current(),view=getRoom(),group=item&&view.items.get(item.id);
  if(!item?.visible||!group?.visible||!group.parent){delete cameras.dataset.lastFocused;return;}
  for(let parent=group.parent;parent;parent=parent.parent)if(!parent.visible){delete cameras.dataset.lastFocused;return;}
  const key=item.id+':'+item.model;if(key===cameras.dataset.lastFocused)return;
  const yaw=view.world.rotation.y;view.world.rotation.y=0;view.world.updateMatrixWorld(true);
  const box=view.itemBounds(item.id);if(box.isEmpty()){view.world.rotation.y=yaw;view.world.updateMatrixWorld(true);return;}
  cameras.dataset.lastFocused=key;
  const center=box.getCenter(new Vector3()),size=box.getSize(new Vector3()),distance=Math.max(.12,Math.max(size.y,size.x)*1.5);
  view.controls.target.copy(center);view.camera.position.copy(center).add(new Vector3(0,.025,-distance));view.controls.update();view.frameDirty=true;saveSoon();
 });
 const workspace=document.querySelector('.workspace'),handles=[];
 function widths(){if(innerWidth<1000){handles.forEach(h=>h.hidden=true);return;}const total=workspace.clientWidth,inspector=Math.max(280,Math.min(preferences.inspectorWidth??total/3,total*.38)),library=Math.max(240,Math.min(preferences.libraryWidth??total/3,total-inspector-280));workspace.style.setProperty('--kct-library',library+'px');workspace.style.setProperty('--kct-inspector',inspector+'px');handles.forEach((h,i)=>{h.hidden=false;h.style.left=(i?total-inspector:library)-4+'px';});}
 for(const side of ['library','inspector']){const handle=document.createElement('div');handle.className='workspace-splitter';handle.tabIndex=0;handle.setAttribute('role','separator');handle.setAttribute('aria-orientation','vertical');handle.setAttribute('aria-label','Resize '+side+' panel');workspace.append(handle);handles.push(handle);let start=null;handle.onpointerdown=event=>{start={x:event.clientX,width:document.querySelector('.'+side).getBoundingClientRect().width};handle.setPointerCapture(event.pointerId);};handle.onpointermove=event=>{if(!start)return;const proposed=start.width+(event.clientX-start.x)*(side==='library'?1:-1);preferences[side+'Width']=Math.max(side==='library'?240:280,Math.min(side==='library'?Math.min(900,workspace.clientWidth-610):480,proposed));widths();};handle.onpointerup=()=>{start=null;saveSoon();};handle.onpointercancel=()=>start=null;handle.onkeydown=event=>{if(!['ArrowLeft','ArrowRight'].includes(event.key))return;event.preventDefault();const direction=(event.key==='ArrowRight'?1:-1)*(side==='library'?1:-1);preferences[side+'Width']=Math.max(side==='library'?240:280,Math.min(side==='library'?900:480,(preferences[side+'Width']||document.querySelector('.'+side).clientWidth)+direction*16));widths();saveSoon();};}
 new ResizeObserver(widths).observe(workspace);
 window.addEventListener('resize',widths);
 $('workspace-layout').addEventListener('change',()=>{if($('workspace-layout').value==='standard')delete preferences.libraryWidth;else if($('workspace-layout').value==='wide')preferences.libraryWidth=workspace.clientWidth*.26;widths();saveSoon();});$('workspace-reset')?.addEventListener('click',()=>{widths();saveSoon();});
 const reset=document.createElement('button');reset.id='workspace-preferences-reset';reset.className='wide';reset.textContent='Reset workspace preferences';$('advanced-library-actions').append(reset);reset.onclick=async()=>{restoring=true;preferences={};restorePhotoPreferences();await api('workspace-preferences',{});document.body.dataset.layout='standard';$('workspace-layout').value='standard';setFocus(false);getRoom().setLighting('warm');document.dispatchEvent(new Event('clothroom-lighting-ui'));getRoom().frame();for(const d of document.querySelectorAll('.inspector details[id]'))d.open=['settings-textures'].includes(d.id);widths();restoring=false;toast('Workspace preferences reset. Clothing is unchanged.');};
 document.addEventListener('clothroom-ready',async()=>{
  preferences=await loaded;
  restorePhotoPreferences(preferences.photo);
  ready=true;
  if(preferences.layout){document.body.dataset.layout=preferences.layout;$('workspace-layout').value=preferences.layout;}
  getRoom().setLighting(preferences.lighting||getProject().previewLighting||'warm');
  document.dispatchEvent(new Event('clothroom-lighting-ui'));
  setFocus(!!preferences.autoFocus);
  for(const [id,open]of Object.entries(preferences.sections||{}))if($(id))$(id).open=open;
  cameraView('front');
  preferences.camera=cameraState();
  widths();
  const room=getRoom();
  room.controls.addEventListener('end',saveSoon);
  room.renderer.domElement.parentElement.addEventListener('pointerup',saveSoon,true);
  for(const details of document.querySelectorAll('.inspector details[id]'))details.addEventListener('toggle',saveSoon);
  restoring=false;
  document.documentElement.dataset.workspaceRestored='true';
 });
 document.addEventListener('clothroom-character',()=>{if(ready&&preferences.camera&&!getRoom().character?.userData.gta6)restoreCamera(preferences.camera);});document.addEventListener('clothroom-preferences',saveSoon);
 const category=document.createElement('label');category.className='field';category.append(document.createTextNode('GTA category'));const categorySelect=document.createElement('select');categorySelect.id='item-component';categorySelect.append(new Option('Choose category',''));for(const [value,label]of Object.entries({head:'Head',berd:'Mask',hair:'Hair',uppr:'Arms / torso',lowr:'Pants',hand:'Bag',feet:'Shoes',teef:'Neck accessory',accs:'Undershirt',task:'Vest',decl:'Decal',jbib:'Top / jacket',p_head:'Hat',p_eyes:'Glasses',p_ears:'Earrings',p_lwrist:'Watch',p_rwrist:'Bracelet'}))categorySelect.append(new Option(label,value));category.append(categorySelect);$('settings-piece').querySelector('.settings-content').append(category);document.addEventListener('clothroom-inspector',()=>{categorySelect.value=current()?.component||'';});categorySelect.onchange=()=>c.task(async()=>{const item=current();if(!item)return;item.component=categorySelect.value;item.componentOverride=true;item.slot=({jbib:'tops',uppr:'tops',lowr:'legs',feet:'feet'})[item.component]||'accessories';if(item.nativeSource)item.forceNew=true;await c.rebuild();c.renderList();c.changed();});
 setupInspection(c);setupWardrobePicker(c);setupImportFeedback(c);
}
