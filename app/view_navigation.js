// Keep navigation local to the focused preview so form fields retain their keys.
export function installViewNavigation(room){
 const canvas=room.renderer.domElement;
 canvas.tabIndex=0;
 canvas.setAttribute('aria-label','3D preview. Left and right arrows turn, up and down arrows move the view, plus and minus zoom.');
 const actions={ArrowLeft:'left',ArrowRight:'right',ArrowUp:'up',ArrowDown:'down','+':'in','=':'in','-':'out','−':'out'};
 const navigate=action=>{
  if(!room.controls.enabled||room.sculptEnabled||room.texturePainting||room.modelPainting||room.transform.dragging)return;
  if(action==='left'||action==='right')room.world.rotation.y+=(action==='left'?-1:1)*.12;
  else if(action==='up'||action==='down'){
   const next=Math.max(.15,Math.min(2.15,room.controls.target.y+(action==='up'?.06:-.06)));
   room.camera.position.y+=next-room.controls.target.y;room.controls.target.y=next;
  }else{
   const offset=room.camera.position.clone().sub(room.controls.target),distance=offset.length();
   if(!distance)return;
   const next=Math.max(room.controls.minDistance,Math.min(room.controls.maxDistance,distance*(action==='in'?.9:1/.9)));
   room.camera.position.copy(room.controls.target).add(offset.multiplyScalar(next/distance));
  }
  room.constrainCamera();room.controls.update();room.frameDirty=true;room.controls.dispatchEvent({type:'change'});
 };
 const viewport=canvas.parentElement;
 const mouseMode=()=>viewport.classList.remove('keyboard-navigation');
 canvas.addEventListener('pointerdown',()=>{
  mouseMode();canvas.classList.add('pointer-focused');canvas.focus({preventScroll:true});
 },true);
 canvas.addEventListener('pointermove',mouseMode,true);
 canvas.addEventListener('wheel',mouseMode,{capture:true,passive:true});
 canvas.addEventListener('blur',()=>{mouseMode();canvas.classList.remove('pointer-focused');});
 canvas.addEventListener('keydown',event=>{
  if(event.ctrlKey||event.metaKey||event.altKey||!actions[event.key])return;
  event.preventDefault();event.stopPropagation();canvas.classList.remove('pointer-focused');viewport.classList.add('keyboard-navigation');navigate(actions[event.key]);
 });
}
