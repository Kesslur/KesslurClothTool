import {workProgress} from './work_progress.js';
const pending=new Map();let listening=false,saveProgress;
export function showSaveProgress(label, percent){
 const button=document.getElementById('save-project');
 if(!saveProgress){
  saveProgress=document.createElement('span');
  saveProgress.className='visually-hidden';
  saveProgress.setAttribute('role','status');
  button.after(saveProgress);
 }
 const progress=Number.isFinite(percent)?' '+Math.floor(Math.max(0,Math.min(100,percent)))+'%':'';
 button.textContent='Saving'+progress;
 button.title=label;
 button.setAttribute('aria-busy','true');
 button.disabled=true;
 if(saveProgress.textContent!==label)saveProgress.textContent=label;
}
export function clearSaveProgress(){
 if(!saveProgress)return;
 saveProgress.textContent='';
 const button=document.getElementById('save-project');
 button.textContent='Save';
 button.removeAttribute('title');
 button.removeAttribute('aria-busy');
 button.disabled=false;
}
export function nativeExport(project,game,token,{saveOnly=false,destination=null}={}){
 const bridge=window.kesslurDesktop&&window.chrome?.webview;if(!bridge)return null;
 if(!listening){listening=true;bridge.addEventListener('message',event=>{const message=event.data,request=pending.get(message?.id);if(!request)return;if(message.type==='export-progress'){const writing=message.label==='Saving archive bytes'||message.label==='Archive saved',ratio=message.done/Math.max(1,message.total),done=writing?85+15*ratio:85*ratio;if(request.saveOnly)showSaveProgress('Saving project · '+message.label,message.total>1?100*ratio:undefined);else workProgress('Exporting pack · '+message.label,done,100);}else if(message.type==='export-complete'){pending.delete(message.id);if(!request.saveOnly&&!message.error&&!message.cancelled)document.dispatchEvent(new CustomEvent('clothroom-exported',{detail:{game:request.game,path:message.path,instructions:message.instructions,dependencies:message.dependencies,targetBuild:message.targetBuild}}));message.error?request.reject(Error(message.error)):request.resolve(!message.cancelled&&(request.saveOnly?message.path:true));}});}
 return new Promise((resolve,reject)=>{const id=crypto.randomUUID();pending.set(id,{resolve,reject,game,saveOnly});bridge.postMessage({type:'export',id,project,game,token,saveOnly,destination});});
}

export function chooseNativeProject(){
 const bridge=window.kesslurDesktop&&window.chrome?.webview;
 if(!bridge)return null;
 return new Promise(resolve=>{
  const receive=event=>{
   if(event.data?.type!=='project-file-selected')return;
   bridge.removeEventListener('message',receive);
   resolve(event.data.path);
  };
  bridge.addEventListener('message',receive);
  bridge.postMessage({type:'choose-project-file'});
 });
}

export function nativePackagePaths(files){
 const bridge=window.kesslurDesktop&&window.chrome?.webview;
 if(!bridge?.postMessageWithAdditionalObjects)return Promise.resolve([]);
 const request=crypto.randomUUID();
 return new Promise(resolve=>{
  const finish=paths=>{clearTimeout(timeout);bridge.removeEventListener('message',receive);resolve(paths);};
  const receive=({data})=>{
   if(data?.type==='import-package-paths'&&data.request===request)finish(data.paths||[]);
  };
  const timeout=setTimeout(()=>finish([]),4000);
  bridge.addEventListener('message',receive);
  try{bridge.postMessageWithAdditionalObjects({type:'resolve-import-package-paths',request},files);}
  catch{finish([]);}
 });
}

export function openNativePhoto(path){
 const bridge=window.kesslurDesktop&&window.chrome?.webview;
 if(!bridge)return null;
 return new Promise(resolve=>{
  const id=crypto.randomUUID();
  const receive=event=>{
   if(event.data?.type!=='photo-opened'||event.data.id!==id)return;
   clearTimeout(timer);
   bridge.removeEventListener('message',receive);
   resolve(event.data.opened);
  };
  const timer=setTimeout(()=>{bridge.removeEventListener('message',receive);resolve(false);},5000);
  bridge.addEventListener('message',receive);
  bridge.postMessage({type:'open-photo',id,path});
 });
}

export function setupWindowControls(){
 const bridge=window.kesslurDesktop&&window.chrome?.webview;
 if(!bridge)return;
 const header=document.querySelector('.app-header');
 const controls=document.createElement('div');
 controls.className='window-controls';
 controls.setAttribute('role','group');
 controls.setAttribute('aria-label','Window controls');
 const send=action=>bridge.postMessage({type:'window-control',action});
 function button(action,label,icon){
  const control=document.createElement('button');
  control.type='button';control.dataset.windowAction=action;
  control.title=label;control.setAttribute('aria-label',label);control.textContent=icon;
  control.onclick=()=>send(action);
  controls.append(control);
  return control;
 }
 button('minimize','Minimize','\u2212');
 const maximize=button('maximize','Restore window','\u2750');
 button('close','Close','\u00d7');
 header.append(controls);
 document.body.classList.add('desktop-window');
 bridge.addEventListener('message',event=>{
  if(event.data?.type!=='window-state')return;
  const label=event.data.maximized?'Restore window':'Maximize';
  maximize.title=label;maximize.setAttribute('aria-label',label);
  maximize.textContent=event.data.maximized?'\u2750':'\u25a1';
 });
 if(window.kesslurNativeCaptionDrag){
  document.body.classList.add('native-caption-drag');
  send('state');
  return;
 }
 const isDragArea=target=>!target.closest('button,input,select,label,a,summary,[role=button]');
 let start=null;
 header.addEventListener('pointerdown',event=>{
  if(event.button!==0||!isDragArea(event.target))return;
  event.preventDefault();
  start={x:event.clientX,y:event.clientY,id:event.pointerId};
 });
 window.addEventListener('pointermove',event=>{
  if(event.pointerId!==start?.id)return;
  if(!start||!(event.buttons&1)){start=null;return;}
  if(Math.hypot(event.clientX-start.x,event.clientY-start.y)<5)return;
  start=null;send('drag');
 },true);
 const stopDrag=event=>{if(event.pointerId===start?.id)start=null;};
 window.addEventListener('pointerup',stopDrag,true);
 window.addEventListener('pointercancel',stopDrag,true);
 header.addEventListener('dblclick',event=>{if(isDragArea(event.target))send('maximize');});
 send('state');
}
