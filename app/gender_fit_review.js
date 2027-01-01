import * as T from 'three';
import {DressingRoom} from './scene.js';
import {updateMotionCard} from './motion_cards.js';
import {linkComparisonCameras} from './comparison_camera.js';
import {previewCompanions} from './preview_companions.js';

export function compareGenderFit({api,gender,parts,exact,reshaped,assets,staged}){
 const dialog=document.createElement('dialog');
 dialog.id='gender-fit-review';
 dialog.className='studio-dialog';
 dialog.innerHTML='<button type="button" class="dialog-close" aria-label="Cancel copy">×</button><h2>Compare the fit</h2><div class="fit-preview-controls"><div class="motion-tabs" role="group" aria-label="Animation"></div><details class="fit-display"><summary>Preview display</summary><div class="fit-display-options"><label class="check"><input type="checkbox" data-display="body" checked disabled> Show character body</label><label class="check"><input type="checkbox" data-display="wireframe" disabled> Inspect mesh edges</label><label class="check"><input type="checkbox" data-display="skeleton" disabled> Show skeleton</label><label class="check"><input type="checkbox" data-display="rotate" disabled> Rotate model slowly</label></div></details></div><div class="review-comparison"><section><h3>Exact copy</h3><div class="review-viewport"></div><p role="status">Loading preview…</p></section><section><h3>Reshaped copy</h3><div class="review-viewport"></div><p role="status">Loading preview…</p></section></div><div class="button-row"><button type="button" data-choice="exact" disabled>Use exact copy</button><button type="button" data-choice="reshaped" disabled>Use reshaped copy</button></div>';
 document.body.append(dialog);
 const sections=[...dialog.querySelectorAll('.review-comparison section')],views=[];
 const motionTabs=dialog.querySelector('.motion-tabs');
 const motionButtons=[...document.querySelectorAll('#motion-tabs [data-motion]')].map(original=>{
  const button=original.cloneNode(true),preset=button.dataset.motion;
  delete button.dataset.motion;
  button.dataset.fitMotion=preset;
  button.type='button';button.disabled=true;
  motionTabs.append(button);
  return button;
 });
 const display=Object.fromEntries([...dialog.querySelectorAll('[data-display]')].map(input=>[input.dataset.display,input]));
 const candidates=new Map();
 const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 const controller=new AbortController(),signal=controller.signal;
 let clockStart=0,frame=0,unlink,requestedMotion='arms',lastFrame;
 const updateIcons=()=>motionButtons.forEach(button=>updateMotionCard(button,button.dataset.fitMotion,gender,reduced.matches));
 reduced.addEventListener('change',updateIcons,{signal});
 updateIcons();
 const setSelectedMotion=preset=>{
  for(const button of motionButtons){
   const selected=button.dataset.fitMotion===preset;
   button.classList.toggle('selected',selected);
   button.setAttribute('aria-pressed',String(selected));
  }
 };
 setSelectedMotion('arms');
 dialog.querySelector('.dialog-close').onclick=()=>dialog.close();
 const choice=new Promise(resolve=>{
  dialog.addEventListener('close',()=>{
   controller.abort();cancelAnimationFrame(frame);unlink?.();
   for(const view of views){
    view.renderer.setAnimationLoop(null);view.observer.disconnect();view.controls.dispose();
    view.dispose(view.scene);view.reflections?.dispose();view.studioBackdrop?.dispose();
    view.renderer.dispose();view.renderer.forceContextLoss();
   }
   dialog.remove();resolve(dialog.returnValue);
  },{once:true});
 });
 dialog.querySelectorAll('[data-choice]').forEach(button=>button.onclick=()=>dialog.close(button.dataset.choice));
 dialog.showModal();
 const setup=async()=>{
  const defaults=await api('appearance-defaults',undefined,false,{signal});
  const body=await api('body-character',{gender,parts:{...defaults[gender],...parts}},false,{signal,progress:false});
  if(signal.aborted)return;
  const items=[exact,reshaped],records=[assets,[...assets,...staged]];
  for(const [index,item] of items.entries()){
   if(!item){sections[index].querySelector('p').textContent='No fit adjustment is available for this model.';continue;}
   const view=new DressingRoom(sections[index].querySelector('.review-viewport'),()=>{},{deferEnvironment:true});
   views.push(view);
   view.renderer.setAnimationLoop(null);view.playing=false;
   view.nativePreview=(asset,item,records)=>api('native-preview',{
    id:asset.id,name:asset.name,component:item.component,resource:asset.resourceName||null,gender,
    assets:previewCompanions(asset,item,records),variation:item.nativeTextureSource||null,cloth:item.clothSource||null
   },false,{signal,progress:false});
   try{
    await view.loadCharacter(body,[body]);signal.throwIfAborted();
    const candidate={...item,visible:true};
    await view.addItem(candidate,records[index],{signal});signal.throwIfAborted();
    candidates.set(view,candidate); view.syncBaseOutfit([candidate]);view.setMotion('arms');view.dark(true);view.groundCharacter();
    sections[index].querySelector('p').hidden=true;
    dialog.querySelectorAll('[data-choice]')[index].disabled=false;
   }catch(error){
    if(signal.aborted)return;
    sections[index].querySelector('p').textContent=error.message;
   }
  }
  if(signal.aborted||!views.length)return;
  // Frame the same area on both target bodies and keep orbit gestures linked.
  const bounds=new T.Box3();
  for(const view of views){const box=view.itemBounds(exact.id);if(box&&!box.isEmpty())bounds.union(box);}
  if(!bounds.isEmpty()){
   const center=bounds.getCenter(new T.Vector3()),size=bounds.getSize(new T.Vector3());
   const distance=Math.max(.55,Math.max(size.x,size.y)*2.1);
   for(const view of views){
    view.controls.target.copy(center);
    view.camera.position.set(center.x,center.y+.03,center.z-distance);
    view.controls.update();
   }
  }
  unlink=linkComparisonCameras(views,()=>dialog.open);
  for(const button of motionButtons)button.disabled=false;
  for(const input of Object.values(display))input.disabled=false;
  display.body.onchange=()=>{for(const [view,candidate] of candidates){if(display.body.checked){view.syncBaseOutfit([candidate]);view.frameDirty=true;}else view.bodyVisible(false);}};
  display.wireframe.onchange=()=>views.forEach(view=>view.wireframe(display.wireframe.checked));
  display.skeleton.onchange=()=>views.forEach(view=>view.setSkeletonVisible(display.skeleton.checked));
  let animationLoad;
  for(const button of motionButtons)button.onclick=async()=>{
   const preset=requestedMotion=button.dataset.fitMotion;
   try{
    if(preset!=='arms'&&views.some(view=>view.clips.some(clip=>clip.userData?.deferred))){
     animationLoad??=api('character-animations/'+gender,undefined,false,{signal,progress:false});
     const clips=await animationLoad;
     if(signal.aborted)return;
     for(const view of views)view.clips=view.nativeClips(clips);
    }
    if(requestedMotion!==preset)return;
    setSelectedMotion(preset);
    clockStart=performance.now();
    for(const view of views)view.setMotion(preset);
   }catch(error){
    animationLoad=null;
    if(!signal.aborted)for(const section of sections){const status=section.querySelector('p');status.textContent=error.message;status.hidden=false;}
   }
  };
  const render=time=>{
   if(display.rotate.checked&&lastFrame!==undefined){
    const yaw=views[0].world.rotation.y+Math.min(time-lastFrame,50)*.0003;
    for(const view of views)view.world.rotation.y=yaw;
   }
   lastFrame=time;
   for(const view of views){
    if(view.action){
     view.action.time=(time-clockStart)/1000%view.action.getClip().duration;
     view.mixer.update(0);
     for(const side of ['L','R']){
      const roll=view.boneMap['RB_'+side+'_ThighRoll'],bone=view.boneMap['SKEL_'+side+'_Thigh'];
      if(roll&&bone)roll.quaternion.copy(bone.quaternion);
     }
     view.frameDirty=true;
    }
    view.tick();
   }
   frame=requestAnimationFrame(render);
  };
  frame=requestAnimationFrame(render);
 };
 setup().catch(error=>{
  if(signal.aborted)return;
  for(const section of sections)section.querySelector('p').textContent=error.message;
  dialog.querySelector('[data-choice="exact"]').disabled=false;
 });
 return choice;
}
