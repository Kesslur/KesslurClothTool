import * as T from 'three';
import {inspectionProject} from './preview_companions.js';
import {artworkCoverage,artworkFits,designAnchor,designSurface,projectClothingDesign} from './clothing_design_projection.js';

const artTypes='.png,.jpg,.jpeg,.webp';

function isPatchMesh(mesh){
 const material=mesh.material?.userData;
 return !!mesh.userData.nativeSource&&[2,3].includes(material?.nativeRenderBucket)&&
  /^(?:ped_decal(?:_|\.|$)|hash_cfdc0d22$)/i.test(material.shader);
}

function patchIsland(face){
 const {surface}=face,{mesh}=surface;
 const positions=mesh.geometry.attributes.position;
 const key=vertex=>[positions.getX(vertex),positions.getY(vertex),positions.getZ(vertex)].map(value=>Math.round(value*100000)).join(',');
 const byPosition=new Map();
 for(const entry of surface.faces)for(const vertex of entry.vertices){
  const position=key(vertex);
  if(!byPosition.has(position))byPosition.set(position,[]);
  byPosition.get(position).push(entry);
 }
 const island=new Set([face]),faces=[face];
 for(let i=0;i<faces.length;i++){
  for(const vertex of faces[i].vertices)for(const neighbor of byPosition.get(key(vertex)))if(!island.has(neighbor)){
   island.add(neighbor);
   faces.push(neighbor);
   if(faces.length>256)return null;
  }
 }
 const vertices=[...new Set(faces.flatMap(entry=>entry.vertices))];
 const rawBounds=new T.Box3().setFromPoints(vertices.map(vertex=>new T.Vector3().fromBufferAttribute(positions,vertex)));
 const extent=rawBounds.getSize(new T.Vector3());
 if(Math.max(extent.x,extent.y,extent.z)>.35)return null;
 const center=new T.Vector3();
 let area=0;
 for(const entry of faces){
  const [a,b,c]=entry.vertices.map(vertex=>surface.points[vertex]);
  const weight=b.clone().sub(a).cross(c.clone().sub(a)).length();
  for(const point of [a,b,c])center.addScaledVector(point,weight/3);
  area+=weight;
 }
 if(!area)return null;
 return {mesh,island,center:center.multiplyScalar(1/area),points:vertices.map(vertex=>surface.rest[vertex])};
}

function visibleArtwork({width,height,visible}){
 if(!visible.length)return {width:1,height:1,u:.5,v:.5};
 const x=visible.map(index=>index%width),y=visible.map(index=>Math.floor(index/width));
 const [left,right,top,bottom]=[Math.min(...x),Math.max(...x)+1,Math.min(...y),Math.max(...y)+1];
 return {width:(right-left)/width,height:(bottom-top)/height,u:(left+right)/(2*width),v:(top+bottom)/(2*height)};
}

export function setupClothingDesign(c){
 const {$,getProject,getRoom,current,task,toast}=c;
 const viewport=$('viewport');
 const tools=document.createElement('div');
 tools.className='clothing-design-tools';
 tools.hidden=true;
 tools.innerHTML=`<span data-placement-status aria-live="polite"></span>
  <div class="clothing-design-controls">
   <label>Width <input type="range" min="2" max="80" step="0.5" value="14" aria-label="Design width in centimeters"><output>14 cm</output></label>
   <div class="clothing-design-buttons" role="group" aria-label="Rotate artwork">
    <button type="button" data-turn="-5" aria-label="Rotate design left" title="Rotate 5° left">↶</button>
    <button type="button" data-turn="5" aria-label="Rotate design right" title="Rotate 5° right">↷</button>
   </div>
   <button type="button" data-smooth-patch aria-pressed="true" title="Smooth artwork across fabric folds">Smooth patch</button>
   <div class="clothing-design-buttons">
    <button type="button" data-replace-patch hidden>Replace patch</button>
    <button type="button" data-keep-patch hidden>Keep original</button>
    <button type="button" class="primary" id="place-embedded-texture" disabled>Place texture</button>
    <button type="button" data-cancel title="Cancel placement (Esc)">Cancel</button>
   </div>
  </div>`;
 viewport.append(tools);
 const size=tools.querySelector('input'),sizeValue=tools.querySelector('output'),status=tools.querySelector('[data-placement-status]'),place=$('place-embedded-texture');
 const replacePatch=tools.querySelector('[data-replace-patch]'),keepPatch=tools.querySelector('[data-keep-patch]');
 const rotate=tools.querySelectorAll('[data-turn]');
 const smoothPatch=tools.querySelector('[data-smooth-patch]');
 const patchMenu=document.createElement('div');
 patchMenu.className='clothing-patch-menu';
 patchMenu.setAttribute('role','menu');
 patchMenu.setAttribute('aria-label','Patch actions');
 patchMenu.innerHTML='<button type="button" role="menuitem">Replace patch…</button>';
 patchMenu.hidden=true;
 viewport.append(patchMenu);
 const patchMenuAction=patchMenu.querySelector('button');
 const ray=new T.Raycaster(),pointer=new T.Vector2();
 let placing=null,drag=null,patchMenuTarget=null,rightDrag=null,hoverFrame=0,hoverEvent=null;

 function patchFace(placement){
  if(!placement.pinned||placement.replacing||placement.basePatch)return null;
  const face=placement.anchor?.face;
  return face&&isPatchMesh(face.surface.mesh)?face:null;
 }

 function refreshTools(){
  if(!placing)return;
  const target=patchFace(placing);
  const message=placing.applying?'Saving artwork…':target?'Choose Replace patch to fit the artwork over this patch.':
   placing.anchor&&!placing.fits?'Move or shrink the artwork to fit the fabric.':
   placing.basePatch?'Replacement preview. Drag to turn or click to adjust its position.':
   placing.pinned?'Drag to turn. Shift-scroll to zoom. Click to reposition.':
   placing.anchor?'Click to set the artwork here. Scroll to resize.':'Click to place artwork or right-click a patch to replace.';
  if(status.textContent!==message)status.textContent=message;
  sizeValue.value=size.value+' cm';
  replacePatch.hidden=!target;
  replacePatch.disabled=placing.applying;
  keepPatch.hidden=!placing.basePatch;
  keepPatch.disabled=placing.applying;
  size.disabled=placing.applying;
  for(const button of rotate)button.disabled=placing.applying;
  smoothPatch.disabled=placing.applying;
  smoothPatch.setAttribute('aria-pressed',String(placing.smooth));
  place.textContent=placing.basePatch?'Replace patch':'Place texture';
  place.disabled=placing.applying||!placing.pinned||!placing.fits;
 }

 function restorePatch(placement){
  const patch=placement.basePatch;
  if(!patch)return;
  if(placement.room.items.get(placement.item.id)===placement.group)patch.mesh.geometry=patch.original;
  else patch.original.dispose();
  patch.temporary.dispose();
  placement.basePatch=null;
  placement.pose=null;
 }

 function closePatchMenu(restoreFocus=false){
  if(!patchMenuTarget)return;
  patchMenuTarget=null;
  patchMenu.hidden=true;
  if(restoreFocus)getRoom().renderer.domElement.focus({preventScroll:true});
 }

 function openPatchMenu(event){
  closePatchMenu();
  if(c.getBusy()||placing?.applying||placing?.basePatch||placing?.replacing)return;
  const project=getProject(),room=getRoom(),hit=hitAt(event,room);
  if(!hit||!isPatchMesh(hit.object))return;
  const item=project.items.find(item=>item.visible&&item.nativeSource&&room.items.get(item.id)?.getObjectById(hit.object.id));
  if(!item||placing&&placing.item!==item)return;
  const group=room.items.get(item.id),mesh=hit.object,triangle=hit.faceIndex;
  const face=designSurface(group).meshes.get(mesh)?.faces[triangle];
  if(!face||!patchIsland(face))return;
  patchMenuTarget={project,item,group,mesh,triangle};
  patchMenuAction.textContent=placing?'Replace patch':'Replace patch…';
  patchMenu.hidden=false;
  const rect=viewport.getBoundingClientRect();
  patchMenu.style.left=Math.max(6,Math.min(event.clientX-rect.left,rect.width-patchMenu.offsetWidth-6))+'px';
  patchMenu.style.top=Math.max(6,Math.min(event.clientY-rect.top,rect.height-patchMenu.offsetHeight-6))+'px';
  patchMenuAction.focus({preventScroll:true});
 }

 patchMenuAction.onclick=()=>{
  const target=patchMenuTarget;
  closePatchMenu(true);
  if(!target||getProject()!==target.project||getRoom().items.get(target.item.id)!==target.group)return;
  if(placing){
   if(beginPatchReplacement(placing,target.mesh,target.triangle))place.focus({preventScroll:true});
  }else{
   const {item,project}=target;
   const canvas=getRoom().renderer.domElement;
   c.choose(artTypes,([file])=>start({file,patchTarget:target},item,project,canvas),false,
    {interactive:true,beforeTask:()=>equipForPlacement(item,project)});
  }
 };
 patchMenu.addEventListener('keydown',event=>{
  if(event.key==='Escape'||event.key==='Tab'){
   if(event.key==='Escape')event.preventDefault();
   event.stopPropagation();
   closePatchMenu(true);
  }
 });
 document.addEventListener('pointerdown',event=>{
  if(patchMenuTarget&&!patchMenu.contains(event.target))closePatchMenu();
 },true);

 function stop(restoreFocus=false){
  closePatchMenu();
  if(!placing)return;
  const placement=placing;
  const {item,room,preview,texture,playing,clothEnabled,returnFocus,hiddenLayers}=placing;
  placing=null;
  drag=null;
  cancelAnimationFrame(hoverFrame);
  hoverFrame=0;
  hoverEvent=null;
  preview.removeFromParent();
  preview.geometry.dispose();
  preview.material.dispose();
  for(const mesh of hiddenLayers)mesh.visible=true;
  restorePatch(placement);
  texture.dispose();
  texture.image.close();
  room.texturePainting=false;
  room.playing=playing;
  room.clothEnabled=clothEnabled;
  room.renderer.domElement.style.cursor='';
  room.frameDirty=true;
  tools.hidden=true;
  viewport.classList.remove('clothing-design-active');
  if(restoreFocus){
   const row=returnFocus?.isConnected?returnFocus:$('item-list').querySelector(`[data-item="${CSS.escape(item.id)}"]`);
   row?.focus({preventScroll:true});
  }
 }

 function valid(placement){
  return current()===placement.item&&getProject()===placement.project&&placement.item.visible&&
   placement.room.items.get(placement.item.id)===placement.group&&placement.item.nativeTextureSource===placement.variation&&
   placement.item.nativeTextureSlot===placement.slot;
 }

 function hitAt(event,room,ignoredMesh){
  const rect=room.renderer.domElement.getBoundingClientRect();
  pointer.set((event.clientX-rect.left)/rect.width*2-1,1-(event.clientY-rect.top)/rect.height*2);
  room.syncPoseForPicking();
  room.camera.updateMatrixWorld();
  ray.setFromCamera(pointer,room.camera);
  const visible=[];
  for(const group of [room.character,...room.items.values()])group?.traverseVisible(mesh=>{
   if(mesh.isMesh&&mesh!==ignoredMesh&&!mesh.userData.designLayer&&!mesh.userData.normalsOnly)visible.push(mesh);
  });
  return ray.intersectObjects(visible,false)[0];
 }

 function anchorAt(event){
  const {room,group,basePatch}=placing;
  const hit=hitAt(event,room,basePatch?.mesh);
  if(!hit||!group.getObjectById(hit.object.id))return null;
  const pose=group.matrixWorld.elements.join(',');
  if(placing.pose!==pose){
   placing.pose=pose;
   placing.surface=designSurface(group,basePatch?.mesh);
  }
  return designAnchor(placing.surface,hit,room.camera);
 }

 function beginPatchReplacement(placement,mesh,triangle){
  if(!placement||placement.applying||placement.basePatch||placement.replacing)return;
  const {room,group}=placement;
  room.syncPoseForPicking();
  const face=designSurface(group).meshes.get(mesh)?.faces[triangle];
  const patch=face&&isPatchMesh(mesh)&&patchIsland(face);
  if(!patch){
   toast('Select a separate patch. Artwork can be added over a shared garment texture.');
   return false;
  }
  const original=mesh.geometry,temporary=original.clone();
  temporary.setIndex(face.surface.faces.filter(entry=>!patch.island.has(entry)).flatMap(entry=>entry.vertices));
  mesh.geometry=temporary;
  placement.basePatch={mesh,original,temporary,request:{geometry:mesh.userData.nativeSource,lod:mesh.material.userData.sourceLod,triangle}};
  placement.pose=null;
  const point=group.localToWorld(patch.center.clone()).project(room.camera);
  const rect=room.renderer.domElement.getBoundingClientRect();
  const anchor=anchorAt({clientX:rect.left+(point.x+1)*rect.width/2,clientY:rect.top+(1-point.y)*rect.height/2});
  if(!anchor){
   restorePatch(placement);
   toast('Turn the garment until the fabric behind the patch is visible.');
   refreshTools();
   return false;
  }
  const [width,height]=[anchor.right,anchor.up].map(axis=>{
   const projected=patch.points.map(point=>point.dot(axis));
   return Math.max(...projected)-Math.min(...projected);
  });
  const painted=placement.visibleArtwork;
  const fit=Math.min(width/painted.width,height*placement.aspect/painted.height)*100;
  if(fit>0)size.value=T.MathUtils.clamp(Math.round(fit*2)/2,Number(size.min),Number(size.max));
  placement.pinned=true;
  show(anchor);
  return true;
 }

 replacePatch.onclick=()=>{
  const face=placing&&patchFace(placing);
  if(face&&beginPatchReplacement(placing,face.surface.mesh,face.triangle))place.focus({preventScroll:true});
 };
 keepPatch.onclick=()=>{
  if(!placing||placing.applying)return;
  restorePatch(placing);
  placing.pinned=false;
  show(null);
  getRoom().renderer.domElement.focus({preventScroll:true});
 };

 function centeredAnchor(placement,anchor,width){
  if(!placement.basePatch)return anchor;
  const {u,v}=placement.visibleArtwork,angle=placement.angle;
  const x=(u-.5)*width,y=(.5-v)*width/placement.aspect;
  const dx=x*Math.cos(angle)+y*Math.sin(angle),dy=-x*Math.sin(angle)+y*Math.cos(angle);
  const center=anchor.center.clone().addScaledVector(anchor.right,-dx).addScaledVector(anchor.up,-dy);
  return {...anchor,center};
 }

 function show(anchor){
  const placement=placing;
  placement.anchor=anchor;
  const width=Number(size.value)/100;
  const projection=placement.projection=anchor?projectClothingDesign(centeredAnchor(placement,anchor,width),width,placement.aspect,placement.angle,placement.smooth):null;
  placement.fits=artworkFits(projection,placement.coverage);
  const {preview,room}=placement;
  preview.visible=!!projection?.positions.length;
  preview.material.opacity=placement.fits?1:.38;
  if(preview.visible){
   const geometry=new T.BufferGeometry();
   geometry.setAttribute('position',new T.Float32BufferAttribute(projection.positions,3));
   geometry.setAttribute('uv',new T.Float32BufferAttribute(projection.uvs,2));
   preview.geometry.dispose();
   preview.geometry=geometry;
  }
  room.frameDirty=true;
  refreshTools();
 }

 async function start({file,record,replacing,patchTarget},item,project,returnFocus){
  const room=getRoom(),group=room.items.get(item.id);
  if(current()!==item||getProject()!==project||!group?.visible)return;
  if(patchTarget&&patchTarget.group!==group)throw Error('The patch changed. Right-click it again.');
  if(room.texturePainting)throw Error('Finish the current placement before adding an embedded texture.');
  const artwork=file||await fetch('/assets/'+record.id+'/'+encodeURIComponent(record.name)).then(response=>{
   if(!response.ok)throw Error('Could not load the embedded artwork.');
   return response.blob();
  });
  const bitmap=await createImageBitmap(artwork).catch(()=>{throw Error('Choose a valid PNG, JPEG or WebP image.');});
  if(current()!==item||getProject()!==project||room.items.get(item.id)!==group){bitmap.close();return;}
  if(Math.max(bitmap.width,bitmap.height)>Math.min(4096,room.renderer.capabilities.maxTextureSize)){
   bitmap.close();
   throw Error('Embedded artwork must be at most 4096 pixels per side.');
  }
  const texture=new T.Texture(bitmap);
  texture.flipY=false;
  texture.colorSpace=T.SRGBColorSpace;
  texture.anisotropy=Math.min(8,room.renderer.capabilities.getMaxAnisotropy());
  texture.needsUpdate=true;
  const preview=new T.Mesh(new T.BufferGeometry(),new T.MeshBasicMaterial({map:texture,transparent:true,
   alphaTest:.002,side:T.DoubleSide,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-4,polygonOffsetUnits:-4}));
  preview.name='Clothing design placement preview';
  preview.userData.designLayer=true;
  preview.frustumCulled=false;
  preview.renderOrder=2;
  preview.visible=false;
  group.add(preview);
  const hiddenLayers=[];
  if(replacing)group.traverseVisible(mesh=>{
   if(mesh.material?.userData.designTextureName===replacing){hiddenLayers.push(mesh);mesh.visible=false;}
  });
  const coverage=artworkCoverage(bitmap);
  placing={item,room,project,group,preview,texture,file,record,replacing,hiddenLayers,returnFocus,playing:room.playing,clothEnabled:room.clothEnabled,
   variation:item.nativeTextureSource,slot:item.nativeTextureSlot,aspect:bitmap.width/bitmap.height,coverage,visibleArtwork:visibleArtwork(coverage),
   fits:false,angle:0,smooth:true,pinned:false,anchor:null,projection:null,applying:false};
  room.select(item.id,false);
  room.texturePainting=true;
  room.playing=false;
  room.clothEnabled=false;
  room.renderer.domElement.style.cursor='crosshair';
  room.frameDirty=true;
  size.value=14;
  tools.hidden=false;
  viewport.classList.add('clothing-design-active');
  refreshTools();
  if(patchTarget&&beginPatchReplacement(placing,patchTarget.mesh,patchTarget.triangle))place.focus({preventScroll:true});
 }

 async function pngFile(file,image,name){
  if(file.type==='image/png'||/\.png$/i.test(file.name))return file;
  const canvas=document.createElement('canvas');
  canvas.width=image.width;
  canvas.height=image.height;
  canvas.getContext('2d').drawImage(image,0,0);
  const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
  if(!blob)throw Error('Could not read the artwork as a PNG.');
  return new File([blob],name+'.png',{type:'image/png'});
 }

 async function apply(placement){
  const {item,project,texture,projection,file,record,replacing,basePatch}=placement;
  const name=(file||record).name.replace(/\.[^.]+$/,'');
  const request=inspectionProject(project,item,{forTool:true});
  const image=record||await c.upload(await pngFile(file,texture.image,name));
  if(placing!==placement||!valid(placement))return;
  request.assets.push(image);
  const result=await c.api('native-tool',{project:request,item:item.id,action:'embed-design-texture',model:item.nativeSource,
   image:image.id,surfaces:projection.surfaces,name,replaceLayer:replacing,replaceBasePatch:basePatch?.request});
  if(placing!==placement||!valid(placement))return;
  stop();
  document.dispatchEvent(new Event('clothroom-history-checkpoint'));
  result.assets.forEach(c.remember);
  project.items[project.items.indexOf(item)]=result.item;
  c.changed();
  await c.rebuild(undefined,item.id,{preservePreview:true});
  toast(replacing?'Embedded texture repositioned.':basePatch?'Patch replaced.':'Embedded texture added.');
 }

 place.onclick=()=>{
  if(place.disabled||!placing)return;
  const placement=placing;
  placement.applying=true;
  refreshTools();
  void task(()=>apply(placement),placement.basePatch?'Replacing clothing patch…':'Embedding clothing texture…',{interactive:true}).finally(()=>{
   placement.applying=false;
   refreshTools();
  });
 };
 size.oninput=()=>{if(placing&&!placing.applying)show(placing.anchor);};
 for(const turn of rotate)turn.onclick=()=>{
  if(!placing||placing.applying)return;
  placing.angle+=Number(turn.dataset.turn)*Math.PI/180;
  show(placing.anchor);
 };
 smoothPatch.onclick=()=>{
  if(!placing||placing.applying)return;
  placing.smooth=!placing.smooth;
  show(placing.anchor);
 };
 tools.querySelector('[data-cancel]').onclick=()=>stop(true);

 document.addEventListener('clothroom-ready',()=>{
  const canvas=getRoom().renderer.domElement;
  viewport.addEventListener('pointerdown',event=>{
   if(event.target===canvas&&event.button===2)rightDrag={id:event.pointerId,x:event.clientX,y:event.clientY,moved:false};
  },true);
  viewport.addEventListener('pointermove',event=>{
   if(rightDrag?.id===event.pointerId&&Math.hypot(event.clientX-rightDrag.x,event.clientY-rightDrag.y)>4)rightDrag.moved=true;
  },true);
  viewport.addEventListener('pointerup',event=>{
   if(rightDrag?.id!==event.pointerId||event.button!==2)return;
   const {moved}=rightDrag;
   rightDrag=null;
   if(!moved)queueMicrotask(()=>openPatchMenu(event));
  },true);
  viewport.addEventListener('pointercancel',()=>{rightDrag=null;},true);
  canvas.addEventListener('pointerdown',event=>{
   if(!placing||event.button!==0)return;
   event.preventDefault();event.stopImmediatePropagation();
   if(placing.applying)return;
   drag={id:event.pointerId,x:event.clientX,y:event.clientY,yaw:placing.room.world.rotation.y,moved:false};
   canvas.setPointerCapture(event.pointerId);
  },true);
  canvas.addEventListener('pointermove',event=>{
   if(!placing||placing.applying)return;
   if(drag?.id===event.pointerId){
    if(Math.hypot(event.clientX-drag.x,event.clientY-drag.y)>4)drag.moved=true;
    if(drag.moved){
     const {room}=placing;
     if(!placing.pinned&&placing.anchor)show(null);
     room.world.rotation.y=drag.yaw+(event.clientX-drag.x)*.008;
     room.frameDirty=true;
    }
    return;
   }
   if(placing.pinned||event.buttons)return;
   hoverEvent=event;
   if(!hoverFrame)hoverFrame=requestAnimationFrame(()=>{
    hoverFrame=0;
    if(placing&&!placing.pinned&&!drag&&!placing.applying&&hoverEvent)show(anchorAt(hoverEvent));
   });
  });
  canvas.addEventListener('pointerup',event=>{
   if(!placing||drag?.id!==event.pointerId)return;
   const {moved}=drag;
   drag=null;
   if(moved&&placing.pinned)return;
   const anchor=anchorAt(event);
   if(anchor){
    placing.pinned=!moved;
    show(anchor);
   }
  },true);
  canvas.addEventListener('pointercancel',()=>{drag=null;},true);
  canvas.addEventListener('pointerleave',event=>{
   hoverEvent=null;
   if(placing&&!placing.pinned&&!placing.applying&&event.relatedTarget?.closest?.('.clothing-design-tools')!==tools)show(null);
  });
  canvas.addEventListener('wheel',event=>{
   if(!placing||placing.applying||event.shiftKey||!event.deltaY)return;
   event.preventDefault();event.stopImmediatePropagation();
   size.value=T.MathUtils.clamp(Number(size.value)+(event.deltaY<0?1:-1),2,80);
   show(placing.pinned?placing.anchor:anchorAt(event));
  },{capture:true,passive:false});
 });
 for(const event of ['clothroom-inspector','clothroom-character','clothroom-changed','clothroom-wear'])
  document.addEventListener(event,()=>{closePatchMenu();if(placing&&!valid(placing))stop();});
 document.addEventListener('clothroom-tab',event=>{if(placing&&event.detail!=='item')stop();});
 document.addEventListener('click',event=>{if(placing&&event.target.closest('[data-motion],#play-pause'))stop();},true);
 $('clip-select').addEventListener('change',()=>stop(),true);
 document.addEventListener('keydown',event=>{
  if((placing||patchMenuTarget)&&event.key==='Escape'){
   event.preventDefault();event.stopImmediatePropagation();
   if(patchMenuTarget)closePatchMenu(true);
   else stop(true);
  }
 },true);

 async function equipForPlacement(item,project){
  if(getProject()!==project||!project.items.includes(item))return false;
  if(!item.visible)await c.toggleEquip(item.id);
  if(getProject()!==project||!item.visible||!getRoom().items.get(item.id)?.visible)return false;
  if(current()!==item)c.inspectItem(item.id);
  return getProject()===project&&current()===item;
 }
 const add=(item,returnFocus)=>{
  if(!item?.nativeSource)return;
  if(placing)stop();
  const project=getProject();
  c.choose(artTypes,([file])=>start({file},item,project,returnFocus),false,
   {interactive:true,beforeTask:()=>equipForPlacement(item,project)});
 };
 add.reposition=async(item,entry,record,returnFocus)=>{
  if(placing)stop();
  const project=getProject();
  if(await equipForPlacement(item,project))await task(()=>start({record,replacing:entry.name},item,project,returnFocus),
   'Preparing embedded artwork…',{interactive:true});
 };
 return add;
}
