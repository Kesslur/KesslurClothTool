import {clothingIssues} from './clothing_issues.js';
import {setupItemIssues} from './item_issues.js';
import {enableTextureDrag,setTexturePreviewCaption,showPreviewPngSize,textureSlotLabel} from './texture_preview.js';
import {setupModelTextures} from './model_textures.js';
import {setupClothingDesign} from './clothing_design.js';
import {nativePedMatcher,removePedClothing} from './native_ped_import.js';
import {findNativePlaceholders,isNativePlaceholder,reserveNativePlaceholder} from './reserved_drawables.js';
import {alignSleeve,automaticAttachmentBone,limbFitPositions,pickSleevePoint,prepareLimbFit,restoreLimbNormals,limbRegionGroups,limbHandlePosition} from './limb_fit.js';
import {isTextureImage,snapshotDroppedTextures,readTextureDrop} from './texture_drop.js';
import {needsTextureConversion,texturePNG} from './imported_texture.js';
import {acceptFiles,archiveExtensions,isArchiveFile,isBlenderModel,isLibraryFile,isModelFile,isUnrealFile,modelExtensions,modelImportAccept,textureAccept,textureExtensions,unrealExtensions} from './import_formats.js';
import {setupInterfaceZoom} from './interface_zoom.js';
import {setupCategoryCounts} from './category_counts.js';
import {setupReliability} from './reliability.js';
import {setupFirstRun} from './first_run.js';
import {thumbnailAppearance,thumbnailItem} from './thumbnail_key.js';
import {setupAmericanEnglish} from './us_english.js';
import {nativeExport,chooseNativeProject,nativePackagePaths,setupWindowControls,showSaveProgress,clearSaveProgress} from './desktop_bridge.js';
import {updatePlaybackButton} from './playback_button.js';
import {setupMotionCards} from './motion_cards.js';
import {progressUI,workProgress,setupWorkProgress} from './work_progress.js';
import {previewCompanions,previewTextureVariations,findPreviewAsset,hasLooseAsset,replaceNativeAsset,inspectionProject} from './preview_companions.js';
import {measure,startTiming} from './loading_metrics.js';
import {finishWelcomeStartup,loadingStage} from './loading_status.js';
import {previewResponse,packetType,decodePreview} from './preview_packet.js';
import {setupExperience} from './experience.js';
import {chooseGloveBodyStyle} from './wardrobe_picker.js';
import {setupPolish} from './polish.js';
import {setupAnimationLibrary} from './animation_library.js';
import {VirtualCatalog,libraryMatch,matchesClothingCategory,matchingTattoos} from './catalog.js';
import {libraryPosition} from './library_position.js';
import {setupWorkflowImprovements} from './improvements.js';
import {setupCatalogLayout,layoutAdvancedImportActions} from './layout.js';
import {setupOutfits} from './outfits.js';
import {setupFacialOverlays} from './facial_overlays.js';
import {setupPedProjects} from './peds.js';
import {setupTattoos} from './tattoos.js';
import {setupClothPhysics} from './cloth_physics.js';
import {setupWorkflows} from './workflows.js';
import {setupModelStudio} from './model_studio.js';
import {setupMetadata} from './metadata.js';
import {setupTextureStudio} from './texture_studio.js';
import {setupMaterials} from './materials.js';
import {setupWorkspace} from './workspace.js';
import {setupAdvanced} from './advanced.js';
import {DressingRoom} from './scene.js';
import {compareGenderFit} from './gender_fit_review.js';
import {setupFeatures} from './features.js';
import {thumbnailRetryMarkup} from './thumbnail.js';
const $=id=>document.getElementById(id), $$=q=>[...document.querySelectorAll(q)];
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const compareNames=new Intl.Collator(undefined,{numeric:true}).compare;
const fresh=()=>({format:'clothroom/1',id:crypto.randomUUID(),name:'My first pack',assets:[],items:[],ped:null,gender:'male'});
const slots={character:'Character',tops:'Top / jacket',legs:'Pants',feet:'Shoes',accessories:'Accessory'},icons={tops:'♧',legs:'⋀',feet:'⌁',accessories:'◇'};
let project=fresh(),selected=null,token='',toastTimer,dirty=false,revision=0,saving=null,transformMode='translate',dark=true,busy=false;
let issueImportScope=null;
let room;
const savedProjects=new Set();
function saveStatus(){const saved=savedProjects.has(project.id)&&!dirty;const state=$('save-state');state.textContent=saved?'Saved':'Unsaved';state.dataset.state=saved?'saved':'dirty';}
const catalog=new VirtualCatalog($('item-list'));
const library=libraryPosition($,catalog,()=>project);
let importing=null,studioStarting=true,studioStartup;
const projectReady=Promise.withResolvers();
let droppedTexturePreview=null;

function toast(message,action){
 const notice=$('toast');
 notice.textContent=message;
 notice.classList.toggle('has-action',!!action);
 if(action){
  const open=document.createElement('button');
  open.type='button';open.textContent=action.label;
  open.onclick=()=>{notice.classList.remove('visible');action.run();};
  notice.append(open);
 }
 notice.classList.add('visible');
 clearTimeout(toastTimer);
 toastTimer=setTimeout(()=>notice.classList.remove('visible'),action?15000:6500);
}
function fail(error){console.error(error);toast(error.message||String(error));}
let startingImport=false;
async function task(fn,label='Updating preview…',options={}){
 if(options.startupImport){
  if(busy||importing||startingImport){toast('Please wait for the current operation to finish.');return;}
  startingImport=true;
  try{return await fn();}catch(error){if(error.name!=='AbortError')fail(error);}
  finally{startingImport=false;}
  return;
 }
 if(importing&&!options.duringImport){toast('Wait for the import to finish before making this change.');return;}
if(studioStarting&&!options.startupImport)await studioStartup;if(busy){toast('Please wait for the current operation to finish.');return;}busy=true;document.dispatchEvent(new Event('clothroom-busy'));const view=room,wasLoading=view?.loading,revisionBefore=view?.previewRevision||0;if(view){view.loading=options.interactive?wasLoading:true;view.element.classList.add('preview-busy');view.element.classList.toggle('preview-background',!!options.interactive);}const overlay=$('loading-overlay');overlay.hidden=false;overlay.classList.toggle('background-work',!!options.interactive);progressUI(overlay,label,0,1);workProgress(label,0,1);try{clearDroppedTexturePreview();return await fn();}catch(e){if(e.name!=='AbortError')fail(e);}finally{busy=false;if(view){if(!options.startupImport)view.loading=wasLoading;view.frameDirty=true;view.element.classList.remove('preview-busy','preview-background');if((view.previewRevision||0)!==revisionBefore){view.element.classList.remove('preview-arrived');requestAnimationFrame(()=>view.element.classList.add('preview-arrived'));}}if(overlay){overlay.hidden=true;overlay.classList.remove('background-work');overlay.replaceChildren();document.querySelectorAll('.modal-work-progress').forEach(host=>host.hidden=true);}document.dispatchEvent(new Event('clothroom-idle'));}}
async function api(...args){return measure('api.'+args[0].split('/')[0],()=>apiRequest(...args));}
async function apiRequest(path,body,blob=false,options={}){if(path==='stock-thumbnail-source'&&body?.prepare)body={...body,packed:true};const signal=options.signal===null?undefined:options.signal||(importing&&!importing.rollback&&['upload-start','upload-chunk-binary','upload-finish','import-archive','import-folders','import-decisions','import-category','blender-import'].includes(path)?importing.controller.signal:undefined);const workId=crypto.randomUUID(),watch=(typeof options.progress==='function'||options.progress!==false&&(busy||!!importing)&&['native-preview','export-fivem','export','build','native-tool','convert-mesh','pack-review','body-character','import-archive','import-folders'].some(name=>path.includes(name)));const progressImport=importing;let polling=false,requestFinished=false;const poll=watch?setInterval(async()=>{if(polling)return;polling=true;try{const response=await fetch('/api/work-progress/'+workId);if(response.ok){const state=await response.json();if(requestFinished)return;if(typeof options.progress==='function'){options.progress(state);return;}if(path==='import-archive'||path==='import-folders'){if(progressImport&&importing===progressImport&&!progressImport.controller.signal.aborted){const fraction=state.done/Math.max(1,state.total);importProgress(state.label,state.indeterminate?null:path==='import-folders'?80*fraction:80+14*fraction,!!state.indeterminate);}}else workProgress(state.label,state.done,state.total);}}catch{}finally{polling=false;}},200):null;let res;try{res=await fetch('/api/'+path,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-Clothroom-Token':token,'X-Work-Id':workId,...(path==='native-preview'?{Accept:packetType}:{}),...options.headers}:watch?{'X-Work-Id':workId}:{},body:options.binary?body:body?JSON.stringify(body):undefined,signal});}catch(error){if(error.name==='TypeError'&&/fetch/i.test(error.message))throw Object.assign(Error('The local app connection was interrupted. Retry the import; your previous pack is kept.'),{retryable:true});throw error;}finally{requestFinished=true;if(poll)clearInterval(poll);}if(watch&&typeof options.progress!=='function')workProgress('Request complete',1,1);if(!res.ok){let detail;try{detail=await res.json();}catch{}throw Object.assign(Error(detail?.error||'The local server could not complete this request.'),{code:detail?.code});}if(blob){const payload=await res.blob(),guide=res.headers.get('X-Export-Guide');if(guide)try{payload.exportGuide=JSON.parse(atob(guide));}catch{}return payload;}const result=await previewResponse(res);if(result?.previewPacket){const a=result.previewPacket,response=await fetch('/assets/'+a.id+'/'+encodeURIComponent(a.name));if(!response.ok)throw Error('Could not load prepared preview');result.preview=decodePreview(await response.arrayBuffer());}return result;}
function importProgress(message,percent=null,indeterminate=false){
 const state=importing;
 if(state&&percent!==null)state.progress=Math.max(state.progress||0,Math.min(100,percent));
 const value=Math.floor(state?.progress||0);
 $('loading-overlay').textContent=message;
 const bar=$('import-progress-bar');
 if(!bar)return;
 const status=$('import-progress-text');
 if(status.textContent!==message)status.textContent=message;
 status.title=message;
 const percentage=$('import-progress-percent');
 percentage.hidden=indeterminate;
 percentage.textContent=value+'%';
 bar.style.width=(indeterminate?35:value)+'%';
 bar.classList.toggle('indeterminate',indeterminate);
 if(indeterminate)bar.parentElement.removeAttribute('aria-valuenow');
 else bar.parentElement.setAttribute('aria-valuenow',String(value));
}
function planImport(files){if(!importing||importing.planned)return;importing.planned=true;importing.inputFiles=[...files];importing.totalBytes=files.reduce((n,f)=>n+f.size+65536,0)||1;importing.completedBytes=0;}
function uploadProgress(file,bytes){if(!importing)return;importProgress('Importing '+file.name,80*((importing.completedBytes||0)+bytes)/(importing.totalBytes||file.size+65536));}

function restoreImportSnapshot(snapshot){
 if(project.id!==snapshot.id){project=snapshot;return;}
 const surviving=new Map(project.items.map(item=>[item.id,item]));
 project={...project,assets:snapshot.assets,items:snapshot.items.flatMap(item=>surviving.has(item.id)?[surviving.get(item.id)]:[])};
}

async function runImport(fn){if(!await projectReady.promise)throw Error('The local workspace could not be opened.');if(importing)return fn();const before=structuredClone(project),state={controller:new AbortController(),rollback:false,operation:crypto.randomUUID(),progress:0,uploaded:0,inputFiles:[],failureEntries:[],retryFiles:[],skipped:[]};importing=state;
 const preview=room,wasInteractive=preview?.element.classList.contains('preview-background');
 if(preview)preview.element.classList.add('preview-background');
 $('add-dialog').close();$('loading-overlay').hidden=true;const panel=document.createElement('div');panel.id='import-progress';panel.setAttribute('role','status');panel.innerHTML='<div><b>Importing clothing <span id="import-progress-percent">0%</span></b><span id="import-progress-text">Preparing files…</span></div><button id="cancel-import">Cancel</button><div class="import-progress-track" role="progressbar" aria-label="Whole import progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><div id="import-progress-bar"></div></div>';const welcomeImport=$('welcome-import-files');const placeInLibrary=!$('welcome-import').hidden;if(placeInLibrary){welcomeImport.hidden=true;panel.classList.add('library-import-progress');welcomeImport.after(panel);}else $('viewport').after(panel);$('cancel-import').onclick=()=>{state.controller.abort();api('import-cancel',{operation:state.operation},false,{signal:null}).catch(()=>{});$('import-progress-text').textContent='Cancelling import…';};document.dispatchEvent(new CustomEvent('clothroom-import-start',{detail:before}));let success=false;
 try{await fn();state.finishing=true;if(studioStarting)importProgress('Files ready · finishing studio startup',95);await studioStartup;await state.pedSwitch;await state.previewTask;if(state.controller.signal.aborted)throw new DOMException('Import cancelled','AbortError');success=true;importProgress('Import complete',100);await new Promise(resolve=>setTimeout(resolve,60));}
 catch(error){state.finishing=true;state.rollback=true;await studioStartup;await state.pedSwitch;await state.previewTask;if(error.name!=='AbortError'){state.failureEntries.push({name:'Import job',reason:error.message});state.retryFiles=[...state.inputFiles];}restoreImportSnapshot(before);await rebuild(null,selected,{preservePreview:true});changed();if(error.name==='AbortError')toast('Import cancelled. Your previous pack is restored.');else throw error;}
 finally{await api('import-finished',{operation:state.operation},false,{signal:null}).catch(()=>{});importing=null;if(preview){preview.frameDirty=true;preview.element.classList.toggle('preview-background',wasInteractive);}panel.remove();if(placeInLibrary)welcomeImport.hidden=false;const existingIds=new Set(before.items.map(item=>item.id));const addedIds=project.items.filter(item=>!existingIds.has(item.id)).map(item=>item.id);if(success&&addedIds.length)catalog.resetScroll();document.dispatchEvent(new CustomEvent('clothroom-import-finished',{detail:{success}}));document.dispatchEvent(new CustomEvent('clothroom-import-report',{detail:{success,models:addedIds.length,ids:addedIds,uploaded:state.uploaded,failures:state.failureEntries,retryFiles:[...new Set(state.retryFiles)],skipped:state.skipped,rolledBack:state.rollback,cancelled:state.controller.signal.aborted}}));}
}
const current=()=>project.items.find(i=>i.id===selected),asset=id=>findPreviewAsset(project.assets,id),assetURL=a=>'/assets/'+a.id+'/'+encodeURIComponent(a.name);
function changed({outfitOnly=false,exportSlotsChanged=true,preserveExportSlots=false}={}){
 document.dispatchEvent(new CustomEvent('clothroom-changed',{detail:{outfitOnly}}));
 dirty=true;
 revision++;
 if(exportSlotsChanged)exportSlotRevision++;
 saveStatus();
 refreshExportSlots(preserveExportSlots);
}
let projectDestination=null;
async function save(explicit=false){
 if(!explicit)return true;
 if(importing&&!importing.finishing)throw Error('Wait for the import to finish before saving.');
 if(saving)return saving;
 const snapshot={...structuredClone(project),workspaceHint:$('storage-path').textContent},at=revision;
 showSaveProgress('Saving project');
 saving=(async()=>{
  const destination=projectDestination?.id===snapshot.id?projectDestination:null;
  const native=nativeExport(snapshot,false,token,{saveOnly:true,destination:destination?.path});
  if(native){
   const path=await native;
   if(!path)return false;
   projectDestination={id:snapshot.id,path};
   await api('remember-project-file',{path},false,{signal:null}).catch(console.warn);
  }
  else{
   if(!window.showSaveFilePicker)throw Error('Open the desktop app to choose where to save your project.');
   let handle=destination?.handle;
   try{if(!handle)handle=await window.showSaveFilePicker({suggestedName:snapshot.name.replace(/[^a-z0-9 _-]/gi,'_')+'.clothroom',types:[{description:'Clothing project',accept:{'application/json':['.clothroom']}}]});}
   catch(error){if(error.name==='AbortError')return false;throw error;}
   const writable=await handle.createWritable();
   await new Blob([JSON.stringify(snapshot)],{type:'application/json'}).stream().pipeTo(writable);
   projectDestination={id:snapshot.id,handle};
  }
  savedProjects.add(snapshot.id);
  if(project.id===snapshot.id){if(at===revision)dirty=false;saveStatus();}
  return true;
 })();
 try{return await saving;}finally{saving=null;clearSaveProgress();}
}
let projectChangePrompt=null;
async function confirmProjectChange(){
 if(!dirty)return true;if(projectChangePrompt)return projectChangePrompt;
 projectChangePrompt=new Promise(resolve=>{const dialog=document.createElement('dialog');dialog.id='unsaved-project-dialog';const title=document.createElement('h2');title.textContent='Save your changes?';const copy=document.createElement('p');copy.textContent='Save this pack before opening another project. Choosing Discard leaves its latest changes unsaved.';const actions=document.createElement('div');actions.className='button-row';for(const [label,value]of [['Cancel','cancel'],['Discard changes','discard'],['Save and continue','save']]){const button=document.createElement('button');button.textContent=label;button.dataset.unsavedChoice=value;if(value==='save')button.className='primary';button.onclick=async()=>{if(value==='save'){button.disabled=true;try{if(!await save(true)){button.disabled=false;return;}}catch(error){fail(error);button.disabled=false;return;}}dialog.close(value);};actions.append(button);}dialog.append(title,copy,actions);dialog.addEventListener('close',()=>{const proceed=['save','discard'].includes(dialog.returnValue);dialog.remove();resolve(proceed);});document.body.append(dialog);dialog.showModal();});
 try{return await projectChangePrompt;}finally{projectChangePrompt=null;}
}
function newItem(slot='tops',sample=false){return{id:crypto.randomUUID(),name:sample?({tops:'Everyday tee',legs:'Straight-leg pants',feet:'Studio sneakers'}[slot]||'Sample accessory'):'New clothing',slot,sample,model:null,texture:null,colour:sample?({tops:'#748268',legs:'#4b5553',feet:'#e3ddcd'}[slot]||'#8f917e'):'#ffffff',roughness:.8,visible:true,bound:sample,sourceResource:null,isResourceItem:false,fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]}};}
let slotProject=null,slotRevision=-1,exportSlotRevision=0,slotTimer,exportSlots={},cardExportSlots={};
function fetchExportSlots({id,name,gender,items,assets,buildSettings,customPed}){
 return api('fivem-slots',{id,name,gender,items,assets,buildSettings,customPed},false,{signal:null});
}
function refreshExportSlots(preserve=false){
 if(slotProject===project&&slotRevision===exportSlotRevision)return;
 if(slotProject!==project)cardExportSlots={};
 if(slotProject!==project||!preserve)exportSlots={};
 slotProject=project;
 slotRevision=exportSlotRevision;
 renderDrawableField();
 clearTimeout(slotTimer);
 if(!project.items.some(item=>item.nativeSource)){
  cardExportSlots={};
  refreshCardExportSlots();
  return;
 }
 const currentProject=project,currentRevision=exportSlotRevision;
 slotTimer=setTimeout(async()=>{
  if(project!==currentProject||exportSlotRevision!==currentRevision)return;
  try{
   const slots=await fetchExportSlots(currentProject);
   if(project!==currentProject||exportSlotRevision!==currentRevision)return;
   exportSlots=cardExportSlots=slots;
   renderDrawableField();
   if(sortImportedDrawableGroups())renderList(true);
   else refreshCardExportSlots();
  }catch{
   if(project===currentProject&&exportSlotRevision===currentRevision){
    cardExportSlots=exportSlots;
    refreshCardExportSlots();
   }
  }
 },180);
}
function renderDrawableField(){
 const field=$('item-drawable');
 if(!field)return;
 const item=current(),slot=item&&exportSlots[item.id];
 field.value=slot?.drawable??'';
 field.disabled=!slot?.group;
 field.placeholder=slot?'':'—';
 const earlier=$('drawable-earlier'),later=$('drawable-later');
 earlier.disabled=neighboringDrawable(slot,-1)===undefined;
 later.disabled=neighboringDrawable(slot,1)===undefined;
 field.title=slot?.continuous?'Move within this gender and category':slot?.group?'Move within this FiveM collection':slot?'This slot is fixed or has no editable collection registration':'No FiveM drawable is assigned';
}
function neighboringDrawable(slot,delta){
 if(!slot?.group)return undefined;
 return Object.values(exportSlots).find(peer=>peer.group===slot.group&&(slot.continuous||peer.collection===slot.collection)
  &&peer.position===slot.position+delta)?.drawable;
}
function shareDrawableOrder(source,target){
 return !!source?.group&&source.group===target?.group&&(source.continuous||source.collection===target.collection);
}
function libraryOrder(){
 const items=[...project.items];
 if(items.some(item=>Number.isInteger(item.libraryOrder))){
  items.sort((a,b)=>(a.libraryOrder??Number.MAX_SAFE_INTEGER)-(b.libraryOrder??Number.MAX_SAFE_INTEGER));
 }
 return items;
}
function storeLibraryOrder(items){
 items.forEach((item,index)=>item.libraryOrder=index);
}
function updateOrderedPeers(peers){
 if(!project.items.some(item=>Number.isInteger(item.libraryOrder)))return;
 const ids=new Set(peers.map(item=>item.id));
 let next=0;
 storeLibraryOrder(libraryOrder().map(item=>ids.has(item.id)?peers[next++]:item));
}
function drawablePeers(slot){
 return Object.entries(exportSlots).filter(([,peer])=>shareDrawableOrder(slot,peer))
  .sort(([,a],[,b])=>a.position-b.position);
}
function applyDrawableMove(peers,sourceId,targetId,side){
 const from=peers.findIndex(([id])=>id===sourceId),target=peers.findIndex(([id])=>id===targetId);
 const boundary=target+(side==='after'?1:0),to=boundary-(from<boundary?1:0);
 if(from<0||target<0||from===to)return false;
 const positions=peers.map(([,entry])=>entry);
 const [moved]=peers.splice(from,1);
 peers.splice(to,0,moved);
 const orders=new Map(peers.map(([id],order)=>[id,order]));
 for(const piece of project.items)if(orders.has(piece.id))piece[moved[1].imported?'importedDrawableOrder':'order']=orders.get(piece.id);
 peers.forEach(([id],index)=>{exportSlots[id]=cardExportSlots[id]=positions[index];});
 return true;
}
function finishLibraryMove(drawablesChanged){
 changed({exportSlotsChanged:drawablesChanged,preserveExportSlots:true});
 renderList();
 document.dispatchEvent(new Event('clothroom-history-checkpoint'));
}
function reorderDrawable(sourceId,targetId){
 const slot=exportSlots[sourceId],target=exportSlots[targetId];
 if(busy||importing||sourceId===targetId||!shareDrawableOrder(slot,target))return;
 const peers=drawablePeers(slot);
 document.dispatchEvent(new Event('clothroom-history-checkpoint'));
 const side=slot.position<target.position?'after':'before';
 if(!applyDrawableMove(peers,sourceId,targetId,side))return;
 const byId=new Map(project.items.map(item=>[item.id,item]));
 updateOrderedPeers(peers.map(([id])=>byId.get(id)));
 finishLibraryMove(true);
}
function moveLibraryCard(sourceId,targetId,side){
 const items=libraryOrder(),from=items.findIndex(item=>item.id===sourceId),target=items.findIndex(item=>item.id===targetId);
 const boundary=target+(side==='after'?1:0),to=boundary-(from<boundary?1:0);
 if(busy||importing||from<0||target<0||from===to)return;
 document.dispatchEvent(new Event('clothroom-history-checkpoint'));
 const [source]=items.splice(from,1);
 items.splice(to,0,source);
 const slot=exportSlots[sourceId];
 const predecessor=items.slice(0,to).findLast(item=>shareDrawableOrder(slot,exportSlots[item.id]));
 const successor=items.slice(to+1).find(item=>shareDrawableOrder(slot,exportSlots[item.id]));
 // Drawable indices belong to a single category or registered collection.
 const peer=predecessor||successor;
 const renumbered=!!peer&&applyDrawableMove(drawablePeers(slot),sourceId,peer.id,predecessor?'after':'before');
 storeLibraryOrder(items);
 finishLibraryMove(renumbered);
}
function setDrawableNumber(number){
 const item=current(),slot=item&&exportSlots[item.id];
 if(busy||importing||!slot?.group){renderDrawableField();return;}
 const target=Object.entries(exportSlots).find(([,entry])=>shareDrawableOrder(slot,entry)&&entry.drawable===number);
 if(target)reorderDrawable(item.id,target[0]);
 else{
  toast(slot.continuous?'Choose an existing drawable number in this gender and category.':'Choose an existing drawable number in this collection.');
  renderDrawableField();
 }
}
function cardDrawableBadge(id){
 const slot=cardExportSlots[id];
 if(!slot)return '';
 const label='Drawable '+slot.drawable+(slot.collection?' · '+slot.collection:'');
 const exportLabel=slot.continuous?'Pack drawable '+slot.drawable+' · FiveM: '+slot.collection+' · Local drawable '+slot.localDrawable:'FiveM: '+label;
 return '<span class="card-drawable" title="'+esc(exportLabel)+'">'+esc(slot.drawable)+'</span>';
}
function refreshCardExportSlots(){
 for(const row of catalog.content.querySelectorAll('[data-item]')){
  const thumbnail=row.querySelector('.item-swatch');
  if(!thumbnail)continue;
  const previous=thumbnail.querySelector('.card-drawable');
  const badge=cardDrawableBadge(row.dataset.item);
  if(previous)previous.outerHTML=badge;
  else if(badge)thumbnail.insertAdjacentHTML('beforeend',badge);
 }
}
function cardGenderBadge(gender){
 if(gender==='male'||gender==='female'){
  const [label,symbol]=gender==='male'?['Male','♂']:['Female','♀'];
  return `<span class="gender-badge" data-fit="${gender}" role="img" aria-label="${label}" title="${label}">${symbol}</span>`;
 }
 return `<span class="gender-badge" title="${esc(gender||'Unassigned')}">${esc(gender||'Unassigned')}</span>`;
}
function pieceAction(item){
 if(item.slot==='character')return {label:'Use',description:'Use '+item.name+' as preview character'};
 const label=item.id===preparingEquipId&&!item.visible?'Preparing…':item.visible?'Unequip':'Equip';
 return {label,description:label+' '+item.name};
}
function itemCard(i){const row=document.createElement('div');row.className=`item ${i.id===selected?'selected':''} ${i.visible?'':'off'} ${i.keepEquipped?'pinned':''}`;if(i.model&&!i.nativeSource){
  row.classList.add('needs-rigging');
  row.title='Needs rigging for FiveM';
  row.setAttribute('aria-description',row.title);
 }row.dataset.item=i.id;row.draggable=!!i.model;row.tabIndex=0;row.setAttribute('role','article');row.setAttribute('aria-label',i.name);row.setAttribute('aria-current',String(i.id===selected));const variations=nativeVariations(i),freshThumb=i.thumbnail&&i.thumbnailAppearance===thumbnailAppearance(thumbnailItem(i,variations),room?.hairColour);const thumbnail=freshThumb&&asset(i.thumbnail);const action=pieceAction(i),count=i.nativeSource?variations.length:(i.texture?1:0),category=componentLabels[i.component]||(i.nativeSource?'Category needed':slots[i.slot]||'Clothing');row.innerHTML=`<div class="item-swatch ${!freshThumb&&!i.thumbnailError?'thumbnail-pending':''}"><div class="thumbnail-content">${thumbnail?`<img src="${assetURL(thumbnail)}" alt="${esc(i.name)} preview" loading="lazy" draggable="false">`:i.thumbnailError?thumbnailRetryMarkup:'<span class="thumbnail-loading-label">Loading preview…</span>'}</div><button type="button" class="card-model-export" title="Export model with textures" aria-label="Export model with textures"><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M8 10H5v10h14V10h-3M12 15V3m-4 4 4-4 4 4"/></svg></button><span class="equipped-indicator" aria-hidden="true">${i.keepEquipped?'Pinned':i.visible?'Equipped':''}</span>${cardDrawableBadge(i.id)}</div><div class="item-copy"><b title="${esc(i.name)}">${esc(i.name)}</b><div class="card-badges"><span class="category-badge" title="${esc(category)}">${esc(category)}</span>${cardGenderBadge(i.gender)}<span class="texture-count" title="${count} texture variations">${count?count+' texture'+(count===1?'':'s'):'Original'}</span></div></div><div class="item-primary-actions"><button class="visibility" data-visibility="${i.id}" ${i.id===preparingEquipId&&!i.visible?'aria-busy="true"':''} aria-label="${esc(action.description)}">${action.label}</button><button class="remove-piece" data-remove="${i.id}" aria-label="Remove ${esc(i.name)} from library">Remove</button></div>`;row.querySelector('.card-model-export').onclick=event=>{event.stopPropagation();exportItemFiles(i);};return row;}
let tattooCard;
function renderList(filterOnly=false){
 refreshExportSlots();
 const savedAnchor=library.restore();
 if(filterOnly!==true)sortClothing();
 const genderFilter=$('gender-filter');
 const term=$('search').value.trim().toLowerCase(),slot=$('slot-filter').value,gender=genderFilter?.value||'all';
 $('library-favourites')?.setAttribute('aria-pressed',String(slot==='favorites'));
 const libraryItems=libraryOrder().filter(item=>!item.reserveDrawable);
 const genderCounts={all:libraryItems.length,male:0,female:0,custom:0};
 for(const item of libraryItems){
  const key=item.gender||'custom';
  if(key!=='all'&&Object.hasOwn(genderCounts,key))genderCounts[key]++;
 }
 for(const option of genderFilter?.querySelectorAll('option[data-label]')||[]){
  option.textContent=option.dataset.label+' ('+genderCounts[option.value].toLocaleString()+')';
 }
 const categoryItems=libraryItems.filter(item=>(gender==='all'||(item.gender||'custom')===gender)&&
  [item.name,...(item.tags||[]),item.notes||''].join(' ').toLowerCase().includes(term));
 if(!hasImportIssueScope())issueImportScope=null;
 const items=categoryItems.filter(item=>libraryMatch(item,$,project)&&(slot==='issues'
  ?(!issueImportScope||issueImportScope.ids.has(item.id))&&itemIssues(item).length
  :matchesClothingCategory(item,slot)));
 $('item-count').textContent=libraryItems.length;
 const tattooRows=slot==='all'&&tattooCard?matchingTattoos(project.tattoos||[],gender,term).map(row=>({...row,id:'tattoo:'+row.tattoo.id})):[];
 const viewKey=[term,slot,gender,issueImportScope?[...issueImportScope.ids].join(','):'',$('library-source')?.value,$('library-favourites')?.getAttribute('aria-pressed'),project.id].join('|');
 catalog.setImported([...items,...tattooRows],entry=>entry.tattoo?tattooCard(entry):itemCard(entry),viewKey,savedAnchor);
 if(filterOnly!==true){syncStock();room.groundCharacter();$('scene-info').textContent=room.stats();}
 document.dispatchEvent(new CustomEvent('clothroom-library',{detail:{categoryItems}}));
}
function renderInspector(){document.dispatchEvent(new Event('clothroom-inspector'));const item=current();if(!room?.limbHandle||room.limbHandle.id!==item?.id)room?.select(item?.id||null,$('gizmo-toggle').checked&&!!item?.visible&&!$('item-panel').hidden);$('item-controls').hidden=!item;$('selected-name').closest('.inspector-title').hidden=!!item;if(!item)return;$('item-name').value=item.name;renderDrawableField();if($('item-gender'))$('item-gender').value=item.gender||'custom';$('item-slot').value=item.slot;$('item-colour').value=item.colour;$('roughness').value=item.roughness??.8;$('bind-rig').checked=item.bound;$('bind-rig').disabled=item.sample;renderTexture();renderAxes();renderVariations();}
function clothingMap(){
 let map=null;
 const item=current();
 if(item)room.items.get(item.id)?.traverse(mesh=>{
  if(!map&&mesh.isMesh)map=(Array.isArray(mesh.material)?mesh.material:[mesh.material]).find(material=>material?.map?.image)?.map;
 });
 return map;
}
function clothingImage(){return clothingMap()?.image;}
const fullTexturePreviews=new Map();
let texturePreviewSequence=0;
async function renderTexture(){
 const host=$('texture-preview'),item=current(),request=++texturePreviewSequence;
 $('texture-preview-export').hidden=isNativePlaceholder(item);
 if(isNativePlaceholder(item)){
  host.textContent='Reserved drawable slot';
  setTexturePreviewCaption(host,{label:'',status:''});
  delete host.dataset.textureItem;
  delete host.dataset.textureModel;
  $('clear-texture').disabled=true;
  return;
 }
 if(hasModelTextureSelection(item))return;
 const currentRequest=()=>request===texturePreviewSequence&&current()===item&&!hasModelTextureSelection(item);
 const replacement=item&&asset(item.texture);
 let previewRecord=replacement;
  const variations=nativeVariations(item);
  const active=activeTextureVariation(item,variations);
 const slot=active?variations.indexOf(active):0;
 const label=active?textureSlotLabel(slot):'Original texture';
 setTexturePreviewCaption(host,{label,status:''});
 delete host.dataset.textureItem;
 delete host.dataset.textureModel;
 $('clear-texture').disabled=!item?.texture;
 // A native drawable can render glass or another secondary material first.
 // Use the selected slot's diffuse for preview and drag-out, as for export.
 const map=!replacement&&!item?.nativeSource?clothingMap():null;
 let source=replacement?(/\.dds$/i.test(replacement.name)?null:assetURL(replacement)):map?.userData.assetURL||map?.image?.src;
 if(!source&&item?.model&&!item.nativeSource&&!replacement){
  const model=findPreviewAsset(project.assets,item.model,item.sourceName,item.sourceResource,true);
  if(/\.pskx?$/i.test(model?.name||'')){
   host.textContent='Loading texture…';
   try{
    const assets=project.assets,{pskPreviewTexture}=await import('./psk.js');
    const record=await pskPreviewTexture(assetURL(model),model,assets,item.pskTextureOverrides);
    if(!currentRequest())return;
    if(record)source=assetURL(record);
   }catch{
    if(currentRequest())host.textContent='Texture preview unavailable';
    return;
   }
  }
 }
 if(!source&&(replacement||item?.nativeSource)){
  host.textContent='Loading texture…';
  if(active&&!replacement)void getTextureSwatch(active).then(async record=>{
   if(!record||!currentRequest()||host.querySelector('img'))return;
   const swatch=new Image();
   swatch.src=assetURL(record);
   swatch.alt='Current clothing texture';
   swatch.draggable=false;
   try{await swatch.decode();}catch{return;}
   if(currentRequest()&&!host.querySelector('img'))host.replaceChildren(swatch);
  });
  const key=JSON.stringify(replacement?[replacement.id]:[active?.id||item.nativeSource,active?.name||item.sourceName]);
  let job=fullTexturePreviews.get(key);
  if(!job){
   job={percent:0};
   job.promise=api('texture-export',{item,assets:inspectionProject(project,item).assets,format:'png',previewAsset:true},false,{progress:state=>{
    if(state.indeterminate||state.done>=state.total)return;
    job.percent=Math.max(job.percent,Math.floor(100*state.done/state.total));
    job.onProgress?.();
   }}).then(record=>{
    // The server has saved the PNG. The browser still has to load and decode it.
    job.percent=80;
    job.onProgress?.();
    return record;
   });
   fullTexturePreviews.set(key,job);
   if(fullTexturePreviews.size>64)fullTexturePreviews.delete(fullTexturePreviews.keys().next().value);
   job.promise.catch(()=>{if(fullTexturePreviews.get(key)===job)fullTexturePreviews.delete(key);});
  }
  const showProgress=()=>{
   if(currentRequest())setTexturePreviewCaption(host,{status:'Preparing full-resolution PNG…',percent:job.percent});
  };
  job.onProgress=showProgress;
  showProgress();
  try{
   const record=await job.promise;
   if(!currentRequest())return;
   previewRecord=record;
   source=assetURL(record);
  }catch(error){
   if(currentRequest()){
    const missingColor=error.code==='missing-color-texture'||/No diffuse image/i.test(error.message);
    if(missingColor)markMissingColor(item,active);
    if(host.querySelector('img'))setTexturePreviewCaption(host,{status:'Full-resolution PNG unavailable'});
    else{
     host.textContent=missingColor?'No color texture found':'Texture preview unavailable';
     setTexturePreviewCaption(host,{label:'',status:''});
    }
   }
   return;
  }finally{
   if(job.onProgress===showProgress)job.onProgress=null;
  }
 }
 if(!source){host.textContent='No texture · solid color';setTexturePreviewCaption(host,{label:'',status:''});return;}
 const image=new Image();
 image.src=source;image.alt='Current clothing texture';image.draggable=true;image.title='Drag to share this texture';
 if(replacement||!item?.nativeSource)host.textContent='Loading texture…';
 try{await image.decode();}catch{
  if(currentRequest()){
   if(host.querySelector('img'))setTexturePreviewCaption(host,{status:'Full-resolution PNG unavailable'});
   else{
    host.textContent='Texture preview unavailable';
    setTexturePreviewCaption(host,{label:'',status:''});
   }
  }
  return;
 }
 if(!currentRequest())return;
 enableTextureDrag(image,(item.name||'Texture')+'-'+textureSlotLabel(slot).slice(5));
 host.replaceChildren(image);
 setTexturePreviewCaption(host,{status:''});
 showPreviewPngSize(image,previewRecord,active);
 host.dataset.textureItem=item.id;
 host.dataset.textureModel=item.model||'';
 document.dispatchEvent(new Event('clothroom-texture-preview'));
}
function renderAxes(){const item=current();if(!item)return;const key={translate:'position',rotate:'rotation',scale:'scale'}[transformMode];['x','y','z'].forEach((a,i)=>{$('fit-'+a).value=(item.fit[key][i]*(transformMode==='rotate'?180/Math.PI:1)).toFixed(3);});}
function wear(item){if(!item)return;for(const other of project.items){if(other.id!==item.id&&!other.keepEquipped){other.visible=false;const group=room.items.get(other.id);if(group)group.visible=false;}}item.visible=true;if(room.items.has(item.id))room.items.get(item.id).visible=true;room.trimHiddenItems(item.id);document.dispatchEvent(new CustomEvent('clothroom-wear',{detail:item}));}
function refreshOutfitCards(){
 const items=new Map(project.items.map(item=>[item.id,item]));
 for(const row of catalog.content.querySelectorAll('[data-item]')){
  const item=items.get(row.dataset.item);
  if(!item)continue;
  row.classList.toggle('selected',item.id===selected);
  row.classList.toggle('off',!item.visible);
  row.classList.toggle('pinned',!!item.keepEquipped);
  row.setAttribute('aria-current',String(item.id===selected));
  const button=row.querySelector('[data-visibility]');
  if(button){
   const preparing=item.id===preparingEquipId&&!item.visible;
   const {label,description}=pieceAction(item);
   if(button.textContent!==label)button.textContent=label;
   if(button.getAttribute('aria-label')!==description)button.setAttribute('aria-label',description);
   button.setAttribute('aria-busy',String(preparing));
  }
 }
}
function outfitChanged(){
 syncStock();
 room.pendingGround=true;
 room.frameDirty=true;
 refreshOutfitCards();
 $('scene-info').textContent=room.stats();
 renderInspector();
 changed({outfitOnly:true});
}
function inspectItem(id){const item=project.items.find(i=>i.id===id);if(!item||item.reserveDrawable)return;clearDroppedTexturePreview();equipController?.abort();pendingEquip=null;selected=id;room.select(id,false);refreshOutfitCards();renderInspector();tab('item',true);}
let equipController=null,pendingEquip=null,texturePreload=null,preparingEquipId=null;
function hideEquippedItem(item){
 if(texturePreload?.id===item.id){texturePreload.controller.abort();texturePreload=null;}
 item.visible=false;
 item.keepEquipped=false;
 const group=room.items.get(item.id);
 if(group)group.visible=false;
}
function unequip(item){
 hideEquippedItem(item);
 outfitChanged();
}
function unequipAll(){
 if(busy||importing)return;
 const gender=project.gender||'male';
 for(const item of project.items){
  if(!item.reserveDrawable&&(item.visible||item.keepEquipped)&&(!item.gender||item.gender===gender||project.ped))hideEquippedItem(item);
 }
 const stock=project.stockOutfits?.[gender];
 if(stock){
  for(const item of Object.values(stock))room.removeItem(item.id);
  delete project.stockOutfits[gender];
 }
 outfitChanged();
}
function toggleEquip(id){
 if(importing?.rollback)return;
 if(busy){if(equipController){pendingEquip=id;equipController.abort();}return;}
 const item=project.items.find(i=>i.id===id);if(!item||item.reserveDrawable)return;
 if(item.slot==='character'){
  const source=findPreviewAsset(project.assets,item.model,item.sourceName,item.sourceResource,true);
  if(source?.importedCharacter)return task(()=>activateImportedCharacter(source,item),'Loading preview character…');
 }
 if(item.visible){unequip(item);return;}
 if(item.nativeSource&&!componentLabels[item.component]){
  select(id);tab('item',true);toast('Choose a GTA category before equipping this piece.');return;
 }
 texturePreload?.controller.abort();texturePreload=null;
 document.dispatchEvent(new CustomEvent('clothroom-equip-start',{detail:{id}}));
 const show=()=>{
  wear(item);selected=id;room.select(id,false);outfitChanged();tab('item',true);
  const variations=nativeVariations(item);
  if(variations.length<2)return;
  const controller=new AbortController(),view=room,owner=project,group=room.items.get(id);
  const preload={id,controller};texturePreload=preload;
  view.prewarmTextureVariations(item,owner.assets,variations,controller.signal,
   ()=>project===owner&&item.visible&&view.items.get(id)===group
  ).finally(()=>{
   if(texturePreload!==preload)return;
   texturePreload=null;
  });
 };
 if(room.items.has(id)&&(project.ped||!item.gender||item.gender===(project.gender||'male'))){show();return;}
 const controller=new AbortController();equipController=controller;
 preparingEquipId=id;
 refreshOutfitCards();
 document.dispatchEvent(new CustomEvent('clothroom-equip-progress',{detail:{id}}));
 const preparation=task(async()=>{if(item.gender&&item.gender!==(project.gender||'male')&&!project.ped){controller.signal.throwIfAborted();project.gender=item.gender;await rebuild();}
 controller.signal.throwIfAborted();if(!room.items.has(id))await room.addItem({...item,visible:false},project.assets,{signal:controller.signal});controller.signal.throwIfAborted();show();},'Preparing selected clothing…',{interactive:true,duringImport:true}).finally(()=>{preparingEquipId=null;refreshOutfitCards();document.dispatchEvent(new CustomEvent('clothroom-equip-progress',{detail:{id:null}}));equipController=null;const next=pendingEquip;pendingEquip=null;if(next)toggleEquip(next);});
 if(importing)importing.previewTask=preparation;
 return preparation;
}
function select(id,openEditor=false){clearDroppedTexturePreview();const item=project.items.find(i=>i.id===id);if(item?.reserveDrawable)return;if(item?.nativeSource&&!componentLabels[item.component]){selected=id;room.select(id,false);renderList();renderInspector();tab('item',openEditor);return;}if(item?.bodyProfile&&project.activeBodyProfile!==item.bodyProfile.id){task(async()=>{const p=item.bodyProfile;project.activeBodyProfile=p.id;project.gender=p.gender;project.ped=null;(project.bodyParts||={})[p.gender]=structuredClone(p.parts);(project.bodyPose||={})[p.gender]=structuredClone(p.pose);await rebuild();select(id,openEditor);changed();});return;}if(item&&(!room.items.has(id)||item.gender&&item.gender!==(project.gender||'male')&&!project.ped)){task(async()=>{if(item.gender&&item.gender!==(project.gender||'male')&&!project.ped){project.gender=item.gender;await rebuild();}if(!room.items.has(id))await room.addItem(item,project.assets);wear(item);select(id,openEditor);changed();});return;}if(item){wear(item);changed();}selected=id;room.select(id,$('gizmo-toggle').checked);renderList();renderInspector();tab('item',openEditor);}
function modelInfo(item,a){item.sourceName=a.name;item.sourceResource=a.resourceName||null;item.isResourceItem=!!a.resourcePath;const short=a.name.split('^').pop(),match=short.match(/^(p_head|p_eyes|p_ears|p_lwrist|p_rwrist|[a-z]+)_(\d{3,4})/i);item.component=match?.[1]?.toLowerCase()||null;item.sourceDrawable=match?Number(match[2]):null;const origin=[a.sourcePath||'',a.name,a.resourceName||''].join('/').toLowerCase();const canonical=(a.name+'/'+(a.resourceName||'')).toLowerCase();item.gender=canonical.includes('mp_f_freemode')?'female':canonical.includes('mp_m_freemode')?'male':origin.includes('mp_f_freemode')?'female':origin.includes('mp_m_freemode')?'male':/(^|[\\/ _-])(female|women)([\\/ _.-]|$)/.test(origin)?'female':/(^|[\\/ _-])(male|men)([\\/ _.-]|$)/.test(origin)?'male':null;item.genderConfirmed=!!item.gender;if(match){const label={jbib:'Top',uppr:'Torso',lowr:'Pants',feet:'Shoes',decl:'Decal',task:'Vest',accs:'Accessory',berd:'Mask',hair:'Hair',head:'Head',teef:'Neck accessory',hand:'Bag',p_head:'Hat',p_eyes:'Glasses',p_ears:'Earrings',p_lwrist:'Watch',p_rwrist:'Bracelet'}[match[1]]||match[1];const collection=a.name.includes('^')?a.name.split('^')[0].replace(/^mp_[mf]_freemode_01_?/,'').replaceAll('_',' '):'';item.name=label+' '+String(Number(match[2])+1).padStart(3,'0')+(collection?' · '+collection:'');}}
function tab(name,open=true){if($('stock-panel'))$('stock-panel').hidden=true;$('item-panel').hidden=name!=='item';$('character-panel').hidden=name!=='character';if($('tattoo-dialog'))$('tattoo-dialog').hidden=name!=='tattoos';$$('[data-tab]').forEach(b=>b.classList.toggle('selected',b.dataset.tab===name));room?.select(selected,name==='item'&&$('gizmo-toggle').checked);document.dispatchEvent(new CustomEvent('clothroom-tab',{detail:name}));document.dispatchEvent(new CustomEvent('clothroom-editor',{detail:{name,open}}));}
function characterUI(){document.dispatchEvent(new Event('clothroom-character'));renderOutfits();const a=asset(project.ped);$('character-name').textContent=a?.name||(project.gender==='female'?'GTA V · Female freemode':'GTA V · Male freemode');$('ped-label').textContent=a?.name||(project.gender==='female'?'GTA V · Female freemode':'GTA V · Male freemode');$('character-detail').textContent=!project.ped?'Default GTA freemode character · '+room.bones.length+' bones':`${room.bones.length} bones · ${room.clips.length} animation clips`;$('rig-status').textContent=!project.ped?'Legacy · original game skeleton':`${room.bones.length} bones · imported character`;const seen=new Set();$('clip-select').replaceChildren(new Option('Arms out / rest pose',''),...room.clips.flatMap((clip,index)=>{const key=(clip.name+'|'+(clip.userData?.dictionary||'')).toLowerCase();if(seen.has(key))return[];seen.add(key);const label=clip.name+(clip.userData?.dictionary?' · '+clip.userData.dictionary.replace(/\.ycd$/,''):'');return[new Option(label,index)];}));$('clip-info').textContent=room.isDemo?'Walk, run and emotes are demonstration motions on the studio rig.':'Original animation clips are sampled locally from GTA V. Walk, Run and emote buttons select the matching clip.';}
let appearanceDefaults=null;
const preloadedPeds=new Map();
let activeDefaultPed=null;
function cacheDefaultPed(gender,key,pending){
 const previous=preloadedPeds.get(gender);
 if(previous?.pending===pending)return;
 preloadedPeds.set(gender,{key,pending});
 previous?.pending.then(result=>{
  if(result&&result.model!==room.character)room.dispose(result.model);
 }).catch(()=>{});
}
function defaultPedParts(gender){
 const saved=project.appearanceDefaultsVersion===2
  ? project.bodyParts?.[gender]||{}
  : {...project.bodyParts?.[gender],...appearanceDefaults[gender]};
 return {...appearanceDefaults[gender],...saved};
}
function pedKey(gender,parts){return JSON.stringify([gender,Object.entries(parts).sort()]);}
function requestDefaultPed(gender,parts){
 return api('body-character',{gender,parts},false,{signal:null,progress:false});
}
async function preloadInactivePeds(){
 appearanceDefaults||=await api('appearance-defaults',undefined,false,{signal:null});
 const genders=project.ped?['male','female']:[project.gender==='female'?'male':'female'];
 await Promise.all(genders.map(async gender=>{
  const parts=defaultPedParts(gender),key=pedKey(gender,parts);
  if(activeDefaultPed?.key===key||preloadedPeds.get(gender)?.key===key)return;
  const pending=(async()=>{
   const asset=await requestDefaultPed(gender,parts);
   return {asset,model:await room.loadModel(asset,[asset])};
  })().catch(()=>null);
  cacheDefaultPed(gender,key,pending);
  await pending;
 }));
}
async function prepareDefaultPed(gender,parts){
 const key=pedKey(gender,parts);
 if(activeDefaultPed?.key===key&&activeDefaultPed.model===room.character)return activeDefaultPed;
 const saved=preloadedPeds.get(gender);
 let cached=null;
 if(saved?.key===key){
  preloadedPeds.delete(gender);
  cached=await saved.pending;
 }
 if(cached)return cached;
 const asset=await requestDefaultPed(gender,parts);
 return {asset,model:await room.loadModel(asset,[asset])};
}
async function loadDefaultPed(gender,parts,prepared){
 const key=pedKey(gender,parts),{asset,model}=prepared||await prepareDefaultPed(gender,parts);
 const previous=activeDefaultPed,keepPrevious=previous?.model===room.character&&previous.key!==key&&previous.gender!==gender;
 await room.loadCharacter(remember(asset),project.assets,model,{keepPrevious});
 activeDefaultPed={asset,model,key,gender};
 if(keepPrevious)cacheDefaultPed(previous.gender,previous.key,Promise.resolve(previous));
 room.defaultPedGender=gender;
 room.setHairColour(room.hairColour);
}
const automaticSlots=new WeakMap();
const checkedLegacyColors=new WeakSet();
async function auditDrawableSlots(sources,signal=importing?.controller.signal){
 try{return await findNativePlaceholders(api,sources,signal);}
 catch(error){
  if(error.name==='AbortError')throw error;
  console.warn('Could not check reserved drawable slots.',error);
  return new Set();
 }
}
async function reserveProjectPlaceholders(){
 const owner=project;
 const items=owner.items.filter(item=>item.nativeSource&&!item.isPedBody);
 const reserved=await auditDrawableSlots(items.filter(item=>!isNativePlaceholder(item)).map(item=>item.nativeSource));
 if(project!==owner)return false;
 let updated=false;
 for(const item of items){
  if(isNativePlaceholder(item)||reserved.has(item.nativeSource)){
   if(reserveNativePlaceholder(item))updated=true;
  }else if(item.nativePlaceholder){
   delete item.nativePlaceholder;
   item.reserveDrawable=false;
   updated=true;
  }
 }
 return updated;
}
async function recoverLegacyVariationColors(){
 const owner=project;
 const items=owner.items.filter(item=>item.nativeTarget&&item.sourceResource?.startsWith('edit:')&&
  item.toolReport?.operation==='add-variation'&&!checkedLegacyColors.has(item)&&nativeVariations(item).length);
 if(!items.length)return 0;
 try{
  const {recovered,errors}=await api('recover-legacy-variation-colors',{project:owner,items:items.map(item=>item.id)},false,
   {progress:false,signal:importing?.controller.signal});
  importing?.controller.signal.throwIfAborted();
  if(project!==owner)return 0;
  const failures=new Set(errors.map(error=>error.item));
  for(const item of items)if(!failures.has(item.id))checkedLegacyColors.add(item);
  let count=0;
  const candidates=new Map(items.map(item=>[item.id,item]));
  for(const result of recovered){
   const item=candidates.get(result.item.id),index=owner.items.indexOf(item);
   if(index<0)continue;
   for(const {oldId,asset} of result.replaced){
    const at=owner.assets.findIndex(record=>record.id===oldId&&record.name===asset.name&&record.resourceName===asset.resourceName);
    if(at>=0)replaceNativeAsset(owner,at,asset);
   }
   owner.items[index]=result.item;
   checkedLegacyColors.add(result.item);
   count+=result.report.recovered;
  }
  if(errors.length)toast('Could not check older texture variations for '+errors.map(error=>error.name).join(' · '));
  return count;
 }catch(error){
  if(error.name==='AbortError')throw error;
  toast('Could not check older texture variations. '+error.message);
  return 0;
 }
}
function canSeedTextureSlot(item){
 if(!item?.nativeSource||isNativePlaceholder(item)||item.automaticSlotMainOnly||item.disabledVariations?.length||item.toolReport?.operation==='remove-variation')return false;
 return nativeVariations(item).length===(item.pskSlotAInitialized?1:0);
}
async function seedTextureSlots(items,options={}){
 const owner=project;
 const candidates=items.filter(item=>canSeedTextureSlot(item)&&!automaticSlots.has(item));
 if(!candidates.length)return false;
 for(const item of candidates)automaticSlots.set(item,'pending');
 try{
  const {added,removed,errors,missingColors=[]}=await api('seed-texture-slots',{project:owner,items:candidates.map(item=>item.id)},false,{progress:false,...options});
  options.signal?.throwIfAborted();
  if(project!==owner)return false;
  const byId=new Map(candidates.map(item=>[item.id,item]));
  let migrated=false;
  for(const {item:id,asset,replaces} of added){
   const item=byId.get(id);
   if(!owner.items.includes(item)||!canSeedTextureSlot(item))continue;
   if(replaces){
    const old=nativeVariations(item).find(record=>record.id===replaces&&record.name===asset.name);
    if(!old)continue;
    replaceNativeAsset(owner,owner.assets.indexOf(old),asset);
   }else remember(asset);
   Object.assign(item,{nativeTextureSource:asset.id,nativeTextureSlot:0,pskSlotAInitialized:true,automaticSlotMainOnly:true});
   migrated=true;
  }
  for(const {item:id,variation} of removed){
   const item=byId.get(id);
   if(!owner.items.includes(item)||!canSeedTextureSlot(item)||nativeVariations(item)[0]?.id!==variation)continue;
   item.disabledVariations=[variation];
   item.nativeTextureSource=null;
   delete item.nativeTextureSlot;
   migrated=true;
  }
  for(const id of missingColors){
   const item=byId.get(id);
   if(owner.items.includes(item)&&!item.texture&&!nativeVariations(item).length&&item.missingColorTexture!==item.nativeSource){
    item.missingColorTexture=item.nativeSource;
   }
  }
  if(errors.length)toast('Could not create Slot A for '+errors.join(' · '));
  return migrated;
 }catch(error){
  if(error.name==='AbortError')throw error;
  toast('Could not create Slot A automatically. '+error.message);
  return false;
 }finally{
  for(const item of candidates)automaticSlots.set(item,'finished');
 }
}
async function seedSelectedTextureSlot(item){
 if(!project.items.includes(item)||!canSeedTextureSlot(item)||automaticSlots.has(item))return;
 if(await seedTextureSlots([item])){
  changed();
  renderList();
 }
 if(current()===item)renderInspector();
}
async function rebuild(preparedPed=null,restoredSelection=undefined,{preservePreview=false}={}){
 const reservedSlots=await reserveProjectPlaceholders();
 const recoveredColors=await recoverLegacyVariationColors();
 const seededSlots=await seedTextureSlots(project.items);
 const view=preservePreview?{
  position:room.camera.position.clone(),target:room.controls.target.clone(),
  yaw:room.world.rotation.y,fov:room.camera.fov,zoom:room.camera.zoom
 }:null;
 const action=preservePreview?room.action:null;
 const motion=action?{
  clip:action.getClip(),time:action.time,clips:[...room.clips],playing:room.playing,motion:room.motion,
  preset:document.querySelector('[data-motion].selected')?.dataset.motion,
  showClip:$('clip-select').value!==''
 }:null;
if(!studioStarting)loadingStage('character');appearanceDefaults||=await api('appearance-defaults',undefined,false,{signal:null});if(project.appearanceDefaultsVersion!==2){for(const gender of ['male','female']){(project.bodyParts||={})[gender]={...(project.bodyParts?.[gender]||{}),...appearanceDefaults[gender]};for(const component of Object.keys(appearanceDefaults[gender]))if(project.stockOutfits?.[gender])delete project.stockOutfits[gender][component];}project.appearanceDefaultsVersion=2;project.baseTopDefaultsVersion=1;}for(const item of project.items){const prop=(item.sourceName||'').split('^').pop().match(/^(p_head|p_eyes|p_ears|p_lwrist|p_rwrist)_/i);if(item.nativeSource&&prop&&!item.componentOverride){item.component=prop[1].toLowerCase();item.slot='accessories';}}if(project.poseConvention!==2){for(const pose of Object.values(project.bodyPose||{}))for(const key of ['leftArm','rightArm']){const old=Number(pose[key]??0);pose[key]=Math.abs(Math.abs(old)-45)<=2?45:(old===0?45:-old);}project.poseConvention=2;}if(!studioStarting)preloadInactivePeds().catch(()=>{});const previous=restoredSelection===undefined?selected:restoredSelection;for(const id of [...room.items.keys()])room.removeItem(id);if(project.ped){activeDefaultPed=null;await measure('character.build',()=>room.loadCharacter(asset(project.ped),project.assets));if(project.customPed?.body)room.character.traverse(m=>{if(m.isMesh)m.userData.component='pedBody';});}else{const gender=project.gender||'male';project.bodyParts||={};project.bodyParts[gender]||={};const parts=project.bodyParts[gender];for(const [key,value]of Object.entries(appearanceDefaults[gender]))if(parts[key]===undefined)parts[key]=value;room.hairColour=project.hairColours?.[gender]||'#3b2c23';await measure('character.build',()=>loadDefaultPed(gender,parts,preparedPed));room.setBodyPose(project.bodyPose?.[project.gender||'male']||{});}if(!studioStarting)loadingStage('character','ready');if(!studioStarting)loadingStage('clothing');const errors=[];for(const item of project.items){if(item.sample||item.reserveDrawable||item.visible===false||item.gender&&item.gender!==(project.gender||'male')&&!project.ped)continue;try{await room.addItem(item,project.assets);}catch(e){errors.push(item.name+': '+e.message);}}selected=project.items.find(i=>!i.reserveDrawable&&i.id===previous&&(restoredSelection!==undefined||!i.gender||i.gender===(project.gender||'male')))?.id||(restoredSelection===undefined?project.items.find(i=>!i.reserveDrawable&&(!i.gender||i.gender===(project.gender||'male')))?.id:null)||null;for(const stock of Object.values(project.stockOutfits?.[project.gender||'male']||{})){try{await room.addItem(stock,project.assets);}catch(e){errors.push(stock.name+': '+e.message);}}const preview=project.items.find(i=>i.id===selected&&i.visible&&room.items.has(i.id))||project.items.findLast(i=>i.visible&&!i.keepEquipped&&room.items.has(i.id));if(preview&&restoredSelection===undefined)selected=preview.id;if(!studioStarting)loadingStage('clothing','ready');room.select(selected);$('project-name').value=project.name;
 let clipIndex=-1;
 if(motion){
  room.clips=motion.clips;
  clipIndex=room.clips.indexOf(motion.clip);
  if(clipIndex<0)clipIndex=room.clips.push(motion.clip)-1;
  room.playClip(clipIndex);
  if(room.action){
   room.action.time=motion.time;
   room.mixer.update(0);
   room.playing=motion.playing;
   room.motion=motion.motion;
  }
 }
 characterUI();
 if(view){
  room.camera.position.copy(view.position);
  room.controls.target.copy(view.target);
  room.world.rotation.y=view.yaw;
  room.camera.fov=view.fov;
  room.camera.zoom=view.zoom;
  room.camera.updateProjectionMatrix();
  room.controls.update();
  room.frameDirty=true;
 }
 $('clip-select').value=motion?.showClip&&clipIndex>=0?String(clipIndex):'';
 $$('[data-motion]').forEach(b=>b.classList.toggle('selected',b.dataset.motion===(motion?motion.preset:'arms')));
 renderList();renderInspector();if(seededSlots||recoveredColors||reservedSlots)changed();if(errors.length)toast(errors.join(' · '));
 else if(recoveredColors)toast(`Recovered color in ${recoveredColors} texture ${recoveredColors===1?'variation':'variations'}.`);
}
async function uploadRaw(file,{progress=(bytes,finished)=>uploadProgress(file,finished?0:bytes),track=true}={}){let id;try{if(file.size>100*1024**3)throw Error('Files can be up to 100 GB.');({upload:id}=await api('upload-start',{name:file.name,size:file.size}));for(let offset=0;offset<file.size;offset+=4*1024**2){const chunk=file.slice(offset,offset+4*1024**2);for(let attempt=0;;attempt++){try{await api('upload-chunk-binary',chunk,false,{binary:true,headers:{'Content-Type':'application/octet-stream','X-Clothroom-Upload':id,'X-Clothroom-Offset':String(offset)}});break;}catch(error){if(!error.retryable||attempt>=3||importing?.controller.signal.aborted)throw error;importProgress('Connection interrupted; retrying '+file.name+' (attempt '+(attempt+2)+')');await new Promise(resolve=>setTimeout(resolve,250*2**attempt));}}progress(Math.min(file.size,offset+4*1024**2));}const a=await api('upload-finish',{upload:id});a.sourcePath=file.sourcePath||file.webkitRelativePath||file.name;if(importing&&track){importing.uploaded++;importing.completedBytes=(importing.completedBytes||0)+file.size+65536;progress(file.size,true);}return a;}catch(error){if(importing&&track&&error.name!=='AbortError'){importing.failureEntries.push({name:file.name,reason:error.message});importing.retryFiles.push(file);importing.completedBytes=(importing.completedBytes||0)+file.size+65536;}if(id)await api('upload-cancel',{upload:id},false,{signal:null}).catch(()=>{});throw error;}}
async function normalizeImportedTexture(record){
 if(!needsTextureConversion(record.name))return record;
 const image=await texturePNG(record,assetURL(record),api);
 const converted=image instanceof File?await uploadRaw(image,{progress:()=>{},track:false}):image;
 return {...converted,resourceName:record.resourceName,sourcePath:record.sourcePath||record.name};
}
async function upload(file,{convertTexture=true,...options}={}){
 const record=await uploadRaw(file,options);
 return convertTexture?normalizeImportedTexture(record):record;
}
function isIoStoreCompanion(record,records){
 const path=record.sourcePath||record.webkitRelativePath||record.name;
 return /\.pak$/i.test(path)&&records.some(other=>
  (other.sourcePath||other.webkitRelativePath||other.name).toLowerCase()===path.toLowerCase().replace(/\.pak$/,'.utoc'));
}
function remember(a){if(!hasLooseAsset(project.assets,a))project.assets.push(a);return a;}
function choose(accept,callback,multiple=true,{beforeTask,...options}={}){
 const input=$('file-input');
 input.value='';input.accept=accept;input.multiple=multiple;
 input.onchange=async()=>{
  const files=[...input.files];
  if(!files.length)return;
  try{
   if(beforeTask&&await beforeTask(files)===false)return;
   await task(()=>callback(files),undefined,options);
  }catch(error){fail(error);}
 };
 input.click();
}
function download(blob,name){const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),15000);}
async function importModels(files,replace=false){if(!replace)return importFolder(files);const uploaded=[];for(const file of files)uploaded.push(remember(await upload(file,{convertTexture:false})));for(let i=0;i<uploaded.length;i++)if(isBlenderModel(uploaded[i].name))uploaded[i]=remember(await api('blender-import',{model:uploaded[i],assets:uploaded}));for(const source of uploaded)if(needsTextureConversion(source.name))remember(await normalizeImportedTexture(source));const models=uploaded.filter(a=>isModelFile(a.name)&&!isBlenderModel(a.name)&&!/\.(yft|bundle)$/i.test(a.name));if(!models.length)throw Error('Choose a supported clothing model and any companion files.');if(replace){const item=current();if(!item)throw Error('Select clothing first.');const candidate={...item,originalSource:item.originalSource||{model:item.model,sourceName:item.sourceName,sourceResource:item.sourceResource,nativeTextureSource:item.nativeTextureSource},model:models[0].id,nativeTarget:item.nativeTarget||item.nativeSource||item.model,targetName:item.targetName||item.sourceName||asset(item.model)?.name,targetResource:item.targetResource||item.sourceResource,targetIsResource:item.targetIsResource??item.isResourceItem,sourceName:models[0].name,sourceResource:models[0].resourceName||null,nativeSource:models[0].name.toLowerCase().endsWith('.ydd')?models[0].id:null,sample:false,bound:models[0].name.toLowerCase().endsWith('.ydd'),meshEdits:null,rigProfile:null};await room.addItem(candidate,project.assets);Object.assign(item,candidate);select(item.id);}else{for(const a of models){const item=newItem();item.model=a.id;item.name=a.name.replace(/\.[^.]+$/,'');if(a.name.toLowerCase().endsWith('.ydd')){item.nativeSource=a.id;item.bound=true;modelInfo(item,a);const part=a.name.split('^').pop().split('_')[0].toLowerCase();item.slot={jbib:'tops',uppr:'tops',lowr:'legs',feet:'feet'}[part]||'accessories';}wear(item);await room.addItem(item,project.assets);project.items.push(item);select(item.id);}}changed();$('add-dialog').close();toast('Model imported. Adjust its type and fit on the right.');}
async function textureFiles(files){const item=current();if(!item)throw Error('Choose clothing first.');await applyTextureRecord(await upload(files[0]),item);}
async function applyTextureRecord(a,item){
 a=await normalizeImportedTexture(a);
 await room.setTexture(item.id,a);
 document.dispatchEvent(new Event('clothroom-history-checkpoint'));
 remember(a);item.texture=a.id;renderTexture();changed();
 document.dispatchEvent(new Event('clothroom-history-checkpoint'));
 toast('Texture applied to the preview.');
}
async function addSample(slot){const defaults=await api('default-clothing/'+(project.gender||'male'));const component={tops:'jbib',legs:'lowr',feet:'feet'}[slot],entry=defaults.find(x=>x.component===component);if(!entry)throw Error('This default clothing item is not available.');const scope='default:'+(project.gender||'male');entry.model.resourceName=scope;entry.textures.forEach(a=>a.resourceName=scope);remember(entry.model);entry.textures.forEach(remember);const item=newItem(slot,false);item.sourceResource=scope;item.name={tops:'Default top',legs:'Default pants',feet:'Default shoes'}[slot];item.model=entry.model.id;item.bound=true;item.component=component;item.nativeSource=entry.model.id;item.sourceName=entry.model.name;item.gender=project.gender||'male';wear(item);wear(item);await room.addItem(item,project.assets);project.items.push(item);select(item.id);changed();$('add-dialog').close();}
async function importCharacter(files){
 const assets=[];
 for(const file of files)assets.push(remember(await upload(file)));
 const source=assets.find(a=>/\.(glb|gltf|vrm)$/i.test(a.name));
 if(!source)throw Error('Choose a rigged GLB, glTF or VRM character.');
 await activateImportedCharacter(source);
}
async function activateImportedCharacter(source,item=null){
 await room.loadCharacter(source,project.assets);
 if(source.gta6){room.world.rotation.y=0;room.frame();}
 project.ped=source.id;
 for(const clothing of project.items){
  if(clothing.sample||clothing===item){
   if(clothing===item)clothing.visible=false;
   room.removeItem(clothing.id);
  }else if(clothing.bound){
   const result=room.bindItem(clothing.id,true);
   if(!result.ok){clothing.bound=false;toast(result.message);}
  }
 }
 characterUI();renderList();renderInspector();changed();
 toast('Character ready in the preview.');
}
async function exportProject(game=false){const native=nativeExport(project,game,token);if(native){const complete=await native;toast(complete?'Pack exported.':'Export cancelled.');return complete;}const blob=await api(game?'build':'export',project,true);download(blob,project.name.replace(/[^a-z0-9_-]/gi,'_')+(game?'.fivem.zip':'.clothroom.zip'));document.dispatchEvent(new CustomEvent('clothroom-exported',{detail:{game,...(blob.exportGuide||{})}}));toast(game?'Original native files packaged with the in-game inspector.':'Portable project exported with all its assets.');}
function exportChecks(){const native=project.assets.filter(a=>a.resourcePath),hasManifest=native.some(a=>['fxmanifest.lua','__resource.lua'].includes(a.resourcePath.toLowerCase()));$('export-checks').textContent=`${project.items.length} preview items · ${project.assets.length} local assets · ${native.length} native resource files. ${hasManifest?'FiveM manifest imported. Native contents are preserved.':'Native clothing can be built into a new addon collection, or you can import an existing resource.'}`;$('download-fivem').disabled=!hasManifest&&!project.items.some(i=>i.nativeSource)&&!project.tattoos?.length&&!project.customPed&&!project.facialOverlays?.length;}

$('add-button').onclick=()=>$('add-dialog').showModal();$$('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close());$$('dialog').forEach(d=>d.addEventListener('click',e=>{if(e.target===d){const r=d.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)d.close();}}));
$$('[data-nav]').forEach(b=>b.onclick=()=>tab('item'));$$('[data-tab]').forEach(b=>b.onclick=()=>tab(b.dataset.tab));
$('search').oninput=()=>renderList(true);$('slot-filter').onchange=()=>renderList(true);
$('item-list').onclick=e=>{const remove=e.target.closest('[data-remove]');if(remove){removeItem(remove.dataset.remove);return;}const equip=e.target.closest('[data-visibility]');if(equip){toggleEquip(equip.dataset.visibility);return;}if(e.target.closest('button,input,select'))return;const row=e.target.closest('[data-item]');if(row)inspectItem(row.dataset.item);};$('item-list').onkeydown=e=>{if((e.key==='Enter'||e.key===' ')&&e.target.dataset.item){e.preventDefault();inspectItem(e.target.dataset.item);}};
$$('[data-sample]').forEach(b=>b.onclick=()=>task(()=>addSample(b.dataset.sample)));
$('import-model').onclick=()=>choose(modelImportAccept,files=>importModels(files),true,{interactive:true,startupImport:true});$('replace-model').onclick=()=>choose(acceptFiles([...modelExtensions.filter(ext=>ext!=='bundle'),...textureExtensions,'mtl','bin','ytd']),files=>importModels(files,true));$('replace-texture').onclick=()=>choose(textureAccept,textureFiles,false);
$('clear-texture').onclick=()=>task(async()=>{const i=current();if(!i?.texture)return;await room.setTexture(i.id,null);i.texture=null;renderTexture();changed();});
$('item-name').oninput=()=>{const i=current();if(!i)return;i.name=$('item-name').value||'Untitled clothing';renderList();changed();};
$('item-slot').onchange=()=>task(async()=>{const i=current();if(!i)return;i.slot=$('item-slot').value;if(i.sample)await room.addItem(i,project.assets);renderList();changed();});
for(const id of['item-colour','roughness'])$(id).oninput=()=>{const i=current();if(!i)return;i.colour=$('item-colour').value;i.roughness=Number($('roughness').value);i.roughnessEdited=true;room.setMaterial(i.id,i);renderList();changed();};
const configureRig={};
let configuration=null;
const configurePanel=document.createElement('section');
configurePanel.id='clothing-configure';
configurePanel.hidden=true;
configurePanel.innerHTML=`<div id="configure-heading"><h2>Configure</h2><button type="button" id="configure-close" aria-label="Close Configure" title="Close Configure">×</button></div><p id="configure-name"></p>
 <div class="segmented" role="group" aria-label="Configuration mode">
  <button type="button" data-configure-mode="translate">Move</button>
  <button type="button" data-configure-mode="rotate">Rotate</button>
  <button type="button" data-configure-mode="scale">Scale</button>
  <button type="button" data-configure-mode="limbs">Limbs</button>
  <button type="button" data-configure-mode="attach">Attach</button>
  <button type="button" data-configure-mode="rig">Rig</button>
 </div>
 <div id="configure-limbs" hidden>
  <label class="field">Clothing region<select id="configure-limb">${limbRegionGroups.map(({label,options})=>'<optgroup label="'+label+'">'+options.map(region=>'<option value="'+region.key+'">'+region.label+'</option>').join('')+'</optgroup>').join('')}</select></label>
  <p class="helper">Offsets in meters from the last saved fit.</p>
  <div class="button-row"><button type="button" data-align-sleeve="left">Align left sleeve</button><button type="button" data-align-sleeve="right">Align right sleeve</button></div>
  <p class="helper" role="status" id="sleeve-alignment-status" hidden></p>
  <button type="button" id="cancel-sleeve-alignment" hidden>Cancel picking</button>
 </div>
 <div id="configure-axes" class="axis-inputs">
  <label>X <input type="number" step="any" id="configure-x"></label>
  <label>Y <input type="number" step="any" id="configure-y"></label>
  <label>Z <input type="number" step="any" id="configure-z"></label>
 </div>
 <div id="configure-attach" hidden><label class="field">Attachment<select id="configure-bone"></select></label><p class="helper" id="configure-attachment-status"></p></div>
 <div id="configure-rig" hidden><p class="helper">Save compiles the GTA rig using the current fit.</p></div>
 <div class="button-row configure-actions"><button type="button" id="configure-cancel">Cancel</button><button type="button" id="configure-save" class="primary">Save</button></div>`;
$('item-panel').prepend(configurePanel);
const fitKeys={translate:'position',rotate:'rotation',scale:'scale'};
const configurationModes=[...configurePanel.querySelectorAll('[data-configure-mode]')];
function configurationHistoryChanged(){document.dispatchEvent(new Event('clothroom-configuration-history'));}
function recordConfiguration(){
 const state=configuration;
 if(!state)return;
 const snapshot=JSON.stringify({fit:state.fit,attachment:state.attachment,offsets:state.offsets,alignments:state.alignments});
 if(state.history[state.cursor]!==snapshot){
  state.history.splice(state.cursor+1);
  state.history.push(snapshot);
  if(state.history.length>100)state.history.shift();
  state.cursor=state.history.length-1;
  if(state.sleeveEdits.size){
   const retained=new Set(state.history.flatMap(entry=>JSON.parse(entry).alignments));
   for(const id of state.sleeveEdits.keys())if(!retained.has(id))state.sleeveEdits.delete(id);
  }
 }
 configurationHistoryChanged();
}
const configurationHistory={
 status(){
  const state=configuration;
  if(!state)return null;
  const available=!state.saving&&!room.transform.dragging;
  return {undo:available&&state.cursor>0,redo:available&&state.cursor<state.history.length-1};
 },
 step(delta){
  const state=configuration,status=this.status();
  if(!status?.[delta<0?'undo':'redo'])return;
  stopSleevePicking();
  const {fit,attachment,offsets,alignments}=JSON.parse(state.history[state.cursor+=delta]);
  state.fit=fit;
  const attachmentChanged=JSON.stringify(state.attachment)!==JSON.stringify(attachment);
  state.attachment=attachment;
  if(state.canAttach&&attachmentChanged){
   // The handle shares the clothing's parent and must move with it.
   room.select(state.id,false);
   room.applyClothingAttachment(state.id,attachment);
   updateAttachmentControls();
  }
  room.applyTransform(state.id,fit);
  if(JSON.stringify([state.offsets,state.alignments])!==JSON.stringify([offsets,alignments])){
   state.offsets=offsets;state.alignments=alignments;previewLimbOffsets(state);
  }
  if(state.mode==='limbs')showConfigurationLimbHandle();
  else if(fitKeys[state.mode])room.select(state.id,true);
  updateConfigurationAxes();
  configurationHistoryChanged();
 }
};
function sleeveStatus(message=''){
 const status=$('sleeve-alignment-status');
 status.textContent=message;
 status.hidden=!message;
}
function stopSleevePicking(){
 if(configuration)configuration.sleevePick=null;
 $('cancel-sleeve-alignment').hidden=true;
 sleeveStatus();
}
for(const button of configurePanel.querySelectorAll('[data-align-sleeve]'))button.onclick=()=>{
 const state=configuration;
 if(!state||state.saving||room.transform.dragging)return;
 state.sleevePick={side:button.dataset.alignSleeve,points:[]};
 room.playing=false;
 room.select(state.id,false);
 $('cancel-sleeve-alignment').hidden=false;
 sleeveStatus(`Click the shoulder on the ${state.sleevePick.side} sleeve.`);
};
$('cancel-sleeve-alignment').onclick=()=>{stopSleevePicking();showConfigurationLimbHandle();};
$('viewport').addEventListener('pointerdown',event=>{
 const pick=configuration?.sleevePick;
 if(pick&&event.target===room.renderer.domElement&&event.button===0)pick.start=[event.clientX,event.clientY];
},true);
$('viewport').addEventListener('click',event=>{
 const state=configuration,pick=state?.sleevePick;
 if(!pick?.start||event.target!==room.renderer.domElement)return;
 const [x,y]=pick.start;
 pick.start=null;
 if(Math.hypot(event.clientX-x,event.clientY-y)>5)return;
 event.stopPropagation();
 const hit=pickSleevePoint(room,state.group,event.clientX,event.clientY);
 if(!hit){sleeveStatus(`Click the ${['shoulder','elbow','cuff'][pick.points.length]} on the sleeve mesh.`);return;}
 pick.points.push(hit);
 if(pick.points.length<3){sleeveStatus(`Click the ${['shoulder','elbow','cuff'][pick.points.length]} on the same sleeve.`);return;}
 try{
  const changes=alignSleeve(room,state.limbFit,pick.side,pick.points);
  const id=++state.sleeveEditId;
  state.sleeveEdits.set(id,changes);
  state.alignments.push(id);
  previewLimbOffsets(state);
  recordConfiguration();
  stopSleevePicking();
  sleeveStatus('Sleeve aligned. Adjust the other sleeve or save the fit.');
 }catch(error){stopSleevePicking();sleeveStatus(error.message);}
 showConfigurationLimbHandle();
},true);
function showConfigurationLimbHandle(){
 const state=configuration;
 if(!state||state.mode!=='limbs'||state.sleevePick)return;
 const region=$('configure-limb').value;
 const origin=()=>limbHandlePosition(room,region);
 if(!origin()){room.select(state.id,false);return;}
 let dragOrigin;
 room.showLimbHandle(state.id,()=>{
  const point=origin(),offset=state.offsets[region];
  if(offset)point.set(point.x+offset[0],point.y+offset[1],point.z+offset[2]);
  return room.world.localToWorld(point);
 },position=>{
  if(configuration!==state||state.mode!=='limbs')return;
  state.offsets[region]=room.world.worldToLocal(position).sub(dragOrigin||origin()).toArray();
  previewLimbOffsets(state);
  updateConfigurationAxes();
 },()=>{dragOrigin=origin();});
}
function previewLimbOffsets(state){
 if(!state.limbFit)return;
 room.applyMeshEdits(state.id,configurationLimbPositions(state));
 if(!hasConfigurationLimbEdits(state))restoreLimbNormals(state.limbFit);
}
function configurationLimbPositions(state){return limbFitPositions(state.limbFit,state.offsets,state.alignments.map(id=>state.sleeveEdits.get(id)));}
function hasConfigurationLimbEdits(state){return !!state.alignments.length||Object.values(state.offsets).some(offset=>offset.some(Boolean));}
function updateAttachmentControls(){
 const state=configuration;
 $('configure-bone').value=state.attachment?.auto?'auto':state.attachment?.name||((state.group.userData.weighted||state.group.userData.prop)?'auto':'');
 $('configure-attachment-status').textContent=state.attachment
  ?'Follows '+state.attachment.name+' as a rigid piece.'
  :state.group.userData.weighted?'Follows the character using the existing skin weights.':state.group.userData.prop?'Follows the default prop bone.':'Choose Automatic or a character bone.';
}
function updateConfigurationAxes(){
 if(!configuration)return;
 const {mode,fit,offsets}=configuration;
 const values=mode==='limbs'?(offsets[$('configure-limb').value]||[0,0,0]):fit[fitKeys[mode]];
 if(!values)return;
 for(const [index,axis] of ['x','y','z'].entries()){
  const input=$('configure-'+axis);
  input.step=mode==='limbs'?'0.005':'any';
  input.value=(values[index]*(mode==='rotate'?180/Math.PI:1)).toFixed(3);
 }
}
function setConfigurationMode(mode){
 if(!configuration||configuration.saving||room.transform.dragging)return;
 stopSleevePicking();
 configuration.mode=mode;
 for(const button of configurationModes)button.setAttribute('aria-pressed',String(button.dataset.configureMode===mode));
 $('configure-axes').hidden=!fitKeys[mode]&&mode!=='limbs';
 $('configure-limbs').hidden=mode!=='limbs';
 $('configure-rig').hidden=mode!=='rig';
 $('configure-attach').hidden=mode!=='attach';
 if(!fitKeys[mode]){ $('gizmo-toggle').checked=false;room.select(selected,false); }
 else enablePlacement(mode);
 if(mode==='limbs'){
  configuration.limbFit||=prepareLimbFit(room,configuration.group);
  showConfigurationLimbHandle();
 }
 updateConfigurationAxes();
}
function closeConfiguration(){
 const state=configuration;
 if(!state)return;
 stopSleevePicking();
 configuration=null;
 configurationHistoryChanged();
 const item=state.owner.items.find(piece=>piece.id===state.id);
 if(room.items.get(state.id)===state.group){
  if(state.added&&!item?.visible)room.removeItem(state.id);
  else if(item){state.group.visible=!!item.visible;if(state.canAttach)room.applyClothingAttachment(item.id,item.boneAttachment);room.applyTransform(item.id,item.fit);if(state.limbFit){room.applyMeshEdits(item.id,limbFitPositions(state.limbFit,{}));restoreLimbNormals(state.limbFit);}}
 }
 configureRig.unmount();
 configurePanel.hidden=true;
 $('gizmo-toggle').checked=false;
 room.select(current()?.id||null,false);
 syncStock();
}
function initializeConfiguration(item,group,added,mode){
 configuration={owner:project,id:item.id,group,added,fit:structuredClone(item.fit),offsets:{},alignments:[],sleeveEdits:new Map(),sleeveEditId:0,history:[],cursor:-1};
 $('configure-name').textContent=item.name;
 const allowRig=!!item.model&&(!item.nativeSource||item.rigImported||item.toolReport?.operation==='mesh-import'||/\.(fbx|psk|blend|dae|stl|ply|glb|gltf|obj)$/i.test(item.targetName||''));
 configurationModes.find(button=>button.dataset.configureMode==='rig').hidden=!allowRig;
 if(allowRig)configureRig.mount($('configure-rig'),item);
 const bones=room.bones.filter(bone=>bone.name);
 configuration.canAttach=bones.length>0;
 configuration.attachment=item.boneAttachment||null;
 configuration.suggestAttachment=!configuration.attachment&&!group.userData.weighted&&!group.userData.prop;
 $('configure-bone').replaceChildren(new Option('Automatic','auto'),...(!group.userData.weighted&&!group.userData.prop?[new Option('Detached','')]:[]),...bones.map(bone=>new Option(bone.name==='SKEL_Spine2'?'Upper spine · '+bone.name:bone.name,bone.name)));
 updateAttachmentControls();
 configurationModes.find(button=>button.dataset.configureMode==='attach').hidden=!configuration.canAttach;
 const canFitLimbs=bones.some(bone=>/^SKEL_[LR]_(UpperArm|Thigh|Foot)$/.test(bone.name))&&!group.userData.prop;
 configurationModes.find(button=>button.dataset.configureMode==='limbs').hidden=!canFitLimbs;
 configurePanel.hidden=false;
 recordConfiguration();
 setConfigurationMode(mode);
 syncStock();
}
async function openConfiguration(item){
 if(configuration)closeConfiguration();
 inspectItem(item.id);
 await task(async()=>{
  const existing=room.items.get(item.id);
  const group=existing||await room.addItem({...item,visible:true},project.assets);
  group.visible=true;
  initializeConfiguration(item,group,!existing,'translate');
  configurationModes[0].focus();
 });
}
for(const button of configurationModes)button.onclick=()=>{
 setConfigurationMode(button.dataset.configureMode);
 const state=configuration;
 if(state?.mode==='attach'&&state.suggestAttachment){
  state.suggestAttachment=false;
  $('configure-bone').value='auto';
  $('configure-bone').onchange();
 }
};
$('configure-bone').onchange=()=>{
 const state=configuration;
 if(!state?.canAttach||state.saving)return;
 state.suggestAttachment=false;
 const choice=$('configure-bone').value;
 const auto=choice==='auto';
 const name=auto?(state.group.userData.weighted||state.group.userData.prop?'':automaticAttachmentBone(room,current())):choice;
 state.attachment=room.createRigidAttachment(name,state.id);
 if(auto&&state.attachment)state.attachment.auto=true;
 room.applyClothingAttachment(state.id,state.attachment);
 updateAttachmentControls();
 recordConfiguration();
};
$('configure-limb').onchange=()=>{showConfigurationLimbHandle();updateConfigurationAxes();};
for(const [index,axis] of ['x','y','z'].entries())$('configure-'+axis).onchange=event=>{
 const state=configuration;
 if(!state||state.saving)return;
 const {mode,fit,id}=state,value=event.target.valueAsNumber;
 if(!Number.isFinite(value)){updateConfigurationAxes();return;}
 if(mode==='limbs'){
  const region=$('configure-limb').value;
  (state.offsets[region]||=[0,0,0])[index]=value;
  previewLimbOffsets(state);
  showConfigurationLimbHandle();
  recordConfiguration();
 }else if(fitKeys[mode]&&(mode!=='scale'||value>0)){
  fit[fitKeys[mode]][index]=value*(mode==='rotate'?Math.PI/180:1);
  room.applyTransform(id,fit);
  recordConfiguration();
 }
 updateConfigurationAxes();
};
$('configure-close').onclick=$('configure-cancel').onclick=()=>{if(!configuration?.saving&&!room.transform.dragging)closeConfiguration();};
$('configure-save').onclick=async()=>{
 const state=configuration,item=current();
 if(!state||state.saving||room.transform.dragging||item?.id!==state.id)return;
 stopSleevePicking();
 document.dispatchEvent(new Event('clothroom-history-checkpoint'));
 if(state.mode==='rig'){
  const wasPlaying=room.playing;
  const saveButton=$('configure-save');
  saveButton.disabled=true;
  saveButton.textContent='Rigging…';
  state.saving=true;configurationHistoryChanged();
  try{
   if(state.canAttach)room.applyClothingAttachment(item.id,null);
   const draft=state.limbFit&&hasConfigurationLimbEdits(state)?configurationLimbPositions(state):null;
   if(await configureRig.compile(item,true,draft)){
    const saved=current(),existing=room.items.get(item.id);
    const group=existing||await room.addItem({...saved,visible:true},project.assets);
    group.visible=true;
    initializeConfiguration(saved,group,!existing,'rig');
   }else if(state.canAttach)room.applyClothingAttachment(item.id,state.attachment);
  }finally{
   room.playing=wasPlaying;
   state.saving=false;
   saveButton.disabled=false;
   saveButton.textContent='Save';
   configurationHistoryChanged();
  }
 }else{
  item.fit=structuredClone(state.fit);
  if(state.canAttach){if(state.attachment)item.boneAttachment=state.attachment;else delete item.boneAttachment;}
  if(state.limbFit&&hasConfigurationLimbEdits(state))item.meshEdits=configurationLimbPositions(state);
  state.offsets={};
  state.alignments=[];
  state.sleeveEdits.clear();
  state.limbFit=null;
  state.history=[];state.cursor=-1;
  if(state.mode==='limbs')state.limbFit=prepareLimbFit(room,state.group);
  recordConfiguration();
  updateConfigurationAxes();
  changed();
  if(state.mode==='limbs')showConfigurationLimbHandle();
  renderAxes();
 }
};
document.addEventListener('clothroom-inspector',()=>{
 if(configuration&&!configuration.saving&&(project!==configuration.owner||selected!==configuration.id))closeConfiguration();
});
document.addEventListener('clothroom-tab',event=>{
 if(event.detail!=='item'&&configuration&&!configuration.saving)closeConfiguration();
});
function enablePlacement(mode){
 transformMode=mode;room.setMode(mode);
 $('gizmo-toggle').checked=true;room.select(selected,true);
 $$('[data-mode]').forEach(button=>button.classList.toggle('selected',button.dataset.mode===mode));
 renderAxes();
}
function installFitSave(){
 const button=document.createElement('button');
 button.type='button';button.className='primary fit-save';button.textContent='Save fit';
 button.title='Save the project with this clothing fit and close the fitting handles';
 room.element.append(button);
 const control=room.transform;
 let savingFit=false;
 const update=()=>{
  button.hidden=!control.object||!!configuration;
  button.disabled=savingFit||control.dragging;
 };
 control.addEventListener('object-changed',update);
 control.addEventListener('dragging-changed',update);
 button.onclick=async()=>{
  const owner=project,id=selected,at=revision;
  savingFit=true;update();
  try{
   if(!await save(true))return;
   if(!dirty&&project===owner&&selected===id&&revision===at){
    $('gizmo-toggle').checked=false;
    room.select(id,false);
   }
   toast('Project saved.');
  }catch(error){fail(error);}
  finally{savingFit=false;update();}
 };
 update();
}
$$('[data-mode]').forEach(button=>button.onclick=()=>enablePlacement(button.dataset.mode));
$('gizmo-toggle').onchange=()=>room.select(selected,$('gizmo-toggle').checked);
for(const [idx,axis]of['x','y','z'].entries())$('fit-'+axis).onchange=()=>{const i=current();if(!i)return;const value=Number($('fit-'+axis).value);if(!Number.isFinite(value))return;if(transformMode==='scale'&&value<=0){toast('Scale must be greater than zero.');renderAxes();return;}const key={translate:'position',rotate:'rotation',scale:'scale'}[transformMode];i.fit[key][idx]=value*(transformMode==='rotate'?Math.PI/180:1);room.applyTransform(i.id,i.fit);changed();};
$('reset-fit').onclick=()=>{const i=current();if(!i)return;i.fit={position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]};room.applyTransform(i.id,i.fit);renderAxes();changed();};
$('bind-rig').onchange=()=>{const i=current();if(!i)return;const enabled=$('bind-rig').checked,result=room.bindItem(i.id,enabled);i.bound=result.ok&&enabled;$('bind-rig').checked=i.bound;$('binding-info').textContent=result.message;toast(result.message);changed();};
$('duplicate-item').onclick=()=>task(async()=>{const i=current();if(!i)return;const copy=structuredClone(i);copy.id=crypto.randomUUID();copy.name+=' copy';copy.forceNew=true;await room.addItem(copy,project.assets);project.items.push(copy);select(copy.id);changed();});
async function copyOppositeGender(){
 const owner=project;
 const preparation=await task(async()=>{
 const original=current();
 if(importing||!original?.model||original.reserveDrawable||original.isPedBody||!['male','female'].includes(original.gender))return;
 const copy=structuredClone(original);
 copy.id=crypto.randomUUID();
 copy.gender=original.gender==='male'?'female':'male';
 copy.name+=' · '+(copy.gender==='male'?'Male':'Female');
 copy.genderConfirmed=true;
 copy.forceNew=true;
 copy.visible=false;
 copy.keepEquipped=false;
 const exact=structuredClone(copy);
 const staged=[];
 const source=['jbib','hand','accs','task','lowr','berd'].includes(original.component)&&original.nativeSource&&!original.clothSource
  ?findPreviewAsset(project.assets,original.nativeSource,original.sourceName,original.sourceResource,true):null;
 const textures=source?previewTextureVariations(source,project.assets):[];
 const {fit,model}=await api('opposite-gender-fit',{
  from:original.gender,to:copy.gender,component:original.component,fit:copy.fit,
  heads:{male:project.bodyParts?.male?.head,female:project.bodyParts?.female?.head},
  ...(source?{model:source.id,name:source.name,meshEdits:copy.meshEdits,textures:textures.map(({id,name})=>({id,name}))}:{})
 });
 if(fit)copy.fit=fit;
 if(model){
  const resourceName='edit:'+copy.id;
  staged.push({...model,resourceName});
  for(const {id,name,size} of textures)staged.push({id,name,size,resourceName});
  copy.model=model.id;
  copy.nativeSource=model.id;
  copy.sourceName=model.name;
  copy.sourceResource=resourceName;
  copy.isResourceItem=false;
  copy.meshEdits=null;
 }
 return {exact,reshaped:fit?copy:null,staged,original};
 },'Preparing the opposite-gender fit');
 if(!preparation||project!==owner)return;
 const {exact,reshaped,staged,original}=preparation;
 const choice=await compareGenderFit({api,gender:exact.gender,parts:project.bodyParts?.[exact.gender],exact,reshaped,assets:project.assets,staged});
 if(project!==owner||!['exact','reshaped'].includes(choice))return;
 const copy=choice==='exact'?exact:reshaped;
 if(!copy)return;
 if(choice==='reshaped')for(const record of staged)remember(record);
 for(const key of ['bodyProfile','bothCopyOf','genderSuggestion','assignmentRemembered','nativeUndo','thumbnail','thumbnailKey','thumbnailAppearance','thumbnailVersion','thumbnailError','exportRepairStatus'])delete copy[key];
 project.items.push(copy);
 if($('gender-filter').value===original.gender)$('gender-filter').value='all';
 inspectItem(copy.id);
 changed();
 toast(choice==='exact'?'Exact copy added.':'Reshaped copy added. You can tweak its fit.');
};

const clothingMenu=document.createElement('div');
clothingMenu.id='clothing-context-menu';
clothingMenu.setAttribute('role','menu');
clothingMenu.setAttribute('aria-label','Clothing actions');
clothingMenu.hidden=true;
document.body.append(clothingMenu);
let menuOpener;
function closeClothingMenu(restoreFocus=false){
 clothingMenu.hidden=true;
 if(restoreFocus&&menuOpener?.isConnected)menuOpener.focus();
 menuOpener=null;
}
function refreshClothingEdit(id){
 syncStock();
 room.pendingGround=true;
 room.frameDirty=true;
 inspectItem(id);
 renderList();
 $('scene-info').textContent=room.stats();
 changed();
 document.dispatchEvent(new Event('clothroom-history-checkpoint'));
}
async function splitClothing(item){
 const shoes=item.component==='lowr';
 await task(async()=>{
  const {items,assets,report}=await api('native-tool',{project,item:item.id,action:'split-garment'});
  const equipped=!!item.visible;
  if(equipped){
   const previewAssets=[...project.assets,...assets];
   try{
    for(const piece of items)await room.addItem({...piece,visible:false},previewAssets);
   }catch(error){
    for(const piece of items)room.removeItem(piece.id);
    throw error;
   }
  }
  closeConfiguration();
  document.dispatchEvent(new Event('clothroom-history-checkpoint'));
  assets.forEach(remember);
  for(const piece of items){
   piece.visible=equipped;
   piece.keepEquipped=equipped&&!!item.keepEquipped;
   if(equipped)room.items.get(piece.id).visible=true;
  }
  item.visible=false;
  item.keepEquipped=false;
  room.removeItem(item.id);
  project.items.splice(project.items.indexOf(item)+1,0,...items);
  refreshClothingEdit(items[0].id);
  if(shoes){
   const cuffMessage=report.cuffs?.fabricMatched?' Cuffs extended in matching fabric.':
    report.cuffs?.addedTriangles?' Cuffs extended to the ankles.':report.cuffIssue?' '+report.cuffIssue:'';
   toast('Pants and shoes added as separate pieces.'+cuffMessage);
  }else toast('Jacket and hands added as separate pieces. Wear them together for the full upper body.');
 },shoes?'Separating built-in shoes…':'Separating built-in hands…');
}
async function fixPantCuffs(item){
 await task(async()=>{
  const {item:updated,assets,report}=await api('native-tool',{project,item:item.id,action:'fix-pant-cuffs'});
  if(!report.changed){toast(report.cuffIssue||'The pants cuffs are already fitted.');return;}
  closeConfiguration();
  document.dispatchEvent(new Event('clothroom-history-checkpoint'));
  if(item.visible)await room.addItem(updated,[...project.assets,...assets]);
  else room.removeItem(item.id);
  assets.forEach(remember);
  project.items[project.items.indexOf(item)]=updated;
  refreshClothingEdit(updated.id);
  toast(report.cuffs?.fabricMatched?'Cuffs matched to the pants fabric.':'Pants cuffs extended to the ankles.');
 },'Fixing pants ankle gaps…');
}
function openClothingMenu(event,row){
 const item=project.items.find(piece=>piece.id===row.dataset.item);
 if(!item)return;
 event.preventDefault();
 const usable=!!item.model&&!item.reserveDrawable&&!item.isPedBody;
 const canPlace=usable&&(!item.nativeSource||!!componentLabels[item.component]);
 const canEditSplit=usable&&!!item.nativeSource&&!project.ped&&!project.customPed&&!item.clothSource;
 const canSplit=canEditSplit&&!item.splitFrom&&['lowr','jbib','uppr'].includes(item.component);
 const canFixCuffs=canEditSplit&&!!item.splitFrom&&item.component==='lowr'&&!item.integratedFootwear;
 const opposite=item.gender==='male'?'Female':item.gender==='female'?'Male':null;
 const inspect=action=>()=>{inspectItem(item.id);return action();};
 const actions=[
  [item.visible?'Unequip':'Equip',()=>toggleEquip(item.id),usable&&!busy],
  ['Configure',()=>openConfiguration(item),canPlace&&!busy&&!importing],
  ['Reset fit',inspect(()=>$('reset-fit').click()),canPlace&&!busy],
  [opposite?'Copy to '+opposite:'Copy to opposite gender',inspect(copyOppositeGender),usable&&!!opposite&&!busy&&!importing],
  ['Duplicate',inspect(()=>$('duplicate-item').click()),usable&&!busy&&!importing],
  ['Add Embedded Texture',()=>startClothingDesign(item,row),canPlace&&!!item.nativeSource&&!busy&&!importing],
  ['Model studio',inspect(()=>$('model-studio').click()),usable&&!!item.nativeSource&&!busy&&!importing],
  ...(canSplit?[[item.component==='lowr'?'Separate built-in shoes':'Separate built-in hands',()=>splitClothing(item),!busy&&!importing]]:[]),
  ...(canFixCuffs?[['Fix ankle gaps',()=>fixPantCuffs(item),!busy&&!importing]]:[]),
  ['Optimize model & LODs',inspect(()=>$('tool-optimize').click()),usable&&!!item.nativeSource&&!busy&&!importing],
  ...(asset(item.model)?.importedCharacter?[['Use as preview character',()=>task(()=>activateImportedCharacter(asset(item.model),item),'Loading preview character…'),usable&&!busy&&!importing]]:[]),
  ['Export model with textures',()=>exportItemFiles(item),usable&&!busy&&!importing],
  ['Remove',()=>removeItem(item.id),true],
 ];
 clothingMenu.replaceChildren(...actions.map(([label,action,enabled])=>{
  const button=document.createElement('button');
  button.type='button';button.textContent=label;button.disabled=!enabled;
  button.setAttribute('role','menuitem');
  button.onclick=()=>{closeClothingMenu(true);Promise.resolve(action()).catch(fail);};
  return button;
 }));
 menuOpener=row;
 clothingMenu.hidden=false;
 const rowBounds=row.getBoundingClientRect(),bounds=clothingMenu.getBoundingClientRect();
 const x=event.clientX||rowBounds.left,y=event.clientY||rowBounds.top;
 clothingMenu.style.left=Math.max(6,Math.min(x,innerWidth-bounds.width-6))+'px';
 clothingMenu.style.top=Math.max(6,Math.min(y,innerHeight-bounds.height-6))+'px';
 clothingMenu.querySelector('button:not(:disabled)')?.focus();
}
$('item-list').addEventListener('contextmenu',event=>{
 const row=event.target.closest('[data-item]');
 if(row)openClothingMenu(event,row);
});
$('item-list').addEventListener('keydown',event=>{
 if(event.key!=='ContextMenu'&&!(event.shiftKey&&event.key==='F10'))return;
 const row=event.target.closest('[data-item]');
 if(row)openClothingMenu(event,row);
});
clothingMenu.addEventListener('keydown',event=>{
 const options=[...clothingMenu.querySelectorAll('button:not(:disabled)')];
 if(event.key==='Escape'||event.key==='Tab'){
  if(event.key==='Escape')event.preventDefault();
  closeClothingMenu(true);return;
 }
 if(!options.length||!['ArrowUp','ArrowDown','Home','End'].includes(event.key))return;
 event.preventDefault();
 const index=options.indexOf(document.activeElement);
 const next=event.key==='Home'?0:event.key==='End'?options.length-1:
  (index+(event.key==='ArrowDown'?1:-1)+options.length)%options.length;
 options[next].focus();
});
document.addEventListener('pointerdown',event=>{if(!clothingMenu.contains(event.target))closeClothingMenu();},true);
window.addEventListener('resize',()=>closeClothingMenu());
$('item-list').addEventListener('scroll',()=>closeClothingMenu());

const drawableList=$('item-list'),drawableDragType='application/x-clothroom-drawable';
let drawableDrag=null;
function markDrawableDrop(target=null){
 if(!drawableDrag)return;
 if(drawableDrag.target?.row===target?.row&&drawableDrag.target?.side===target?.side)return;
 drawableDrag.target?.row.removeAttribute('data-drawable-drop');
 drawableDrag.target=target;
 if(target)target.row.dataset.drawableDrop=target.side;
}
function stopDrawableDrag(){
 if(!drawableDrag)return;
 markDrawableDrop();
 cancelAnimationFrame(drawableDrag.frame);
 drawableDrag.row.classList.remove('drawable-dragging');
 drawableDrag=null;
}
function drawableDropTarget(element,x,y){
 if(!drawableDrag||drawableDrag.project!==project||busy||importing)return null;
 const bounds=drawableList.getBoundingClientRect();
 if(x<bounds.left||x>=bounds.right||y<bounds.top||y>=bounds.bottom)return null;
 let row=element?.closest('#item-list [data-item]');
 if(!row){
  // Cards are absolutely positioned. A grid gutter has no card in the event path.
  let best=Infinity;
  for(const card of drawableList.querySelectorAll('[data-item][draggable=true]')){
   const rect=card.getBoundingClientRect();
   if(rect.bottom<=bounds.top||rect.top>=bounds.bottom)continue;
   const dx=Math.max(rect.left-x,0,x-rect.right),dy=Math.max(rect.top-y,0,y-rect.bottom);
   const distance=dx*dx+dy*dy;
   if(distance<best){row=card;best=distance;}
  }
 }
 if(!row?.draggable||row.dataset.item===drawableDrag.id)return null;
 const rect=row.getBoundingClientRect(),list=drawableList.closest('.library').dataset.view==='list';
 const before=list?y<(rect.top+rect.bottom)/2:x<(rect.left+rect.right)/2;
 return {row,side:before?'before':'after'};
}
function scrollDrawableDrag(){
 if(!drawableDrag)return;
 drawableDrag.frame=0;
 if(!drawableDrag.scroll)return;
 const top=drawableList.scrollTop;
 drawableList.scrollTop+=drawableDrag.scroll;
 if(top===drawableList.scrollTop)return;
 catalog.paint();
 markDrawableDrop(drawableDropTarget(document.elementFromPoint(drawableDrag.x,drawableDrag.y),drawableDrag.x,drawableDrag.y));
 drawableDrag.frame=requestAnimationFrame(scrollDrawableDrag);
}
drawableList.addEventListener('dragstart',event=>{
 const row=event.target.closest('[data-item]');
 if(!row?.draggable||busy||importing||event.target.closest('button,input')){
  event.preventDefault();
  return;
 }
 stopDrawableDrag();
 drawableDrag={id:row.dataset.item,row,project,target:null,frame:0,scroll:0};
 event.dataTransfer.effectAllowed='move';
 event.dataTransfer.setData(drawableDragType,drawableDrag.id);
 row.classList.add('drawable-dragging');
 row.addEventListener('dragend',stopDrawableDrag,{once:true});
});
drawableList.addEventListener('dragover',event=>{
 if(!drawableDrag||!event.dataTransfer.types.includes(drawableDragType))return;
 const target=drawableDropTarget(event.target,event.clientX,event.clientY);
 if(target)event.preventDefault();
 event.dataTransfer.dropEffect=target?'move':'none';
 markDrawableDrop(target);
 const rect=drawableList.getBoundingClientRect(),edge=Math.min(48,rect.height/4);
 drawableDrag.x=event.clientX;
 drawableDrag.y=event.clientY;
 drawableDrag.scroll=event.clientY<rect.top+edge?-12:event.clientY>rect.bottom-edge?12:0;
 if(drawableDrag.scroll&&!drawableDrag.frame)drawableDrag.frame=requestAnimationFrame(scrollDrawableDrag);
});
drawableList.addEventListener('dragleave',event=>{
 if(!drawableDrag||drawableList.contains(event.relatedTarget))return;
 drawableDrag.scroll=0;
 markDrawableDrop();
});
drawableList.addEventListener('drop',event=>{
 if(!drawableDrag||!event.dataTransfer.types.includes(drawableDragType))return;
 event.preventDefault();
 const id=drawableDrag.id,target=drawableDropTarget(event.target,event.clientX,event.clientY);
 stopDrawableDrag();
 if(target)moveLibraryCard(id,target.row.dataset.item,target.side);
});
window.addEventListener('dragend',stopDrawableDrag);

const pendingRemovals=new Set();
let removalProject;
function removeItems(ids){
 const remaining=project.items.filter(item=>!ids.has(item.id));
 if(remaining.length===project.items.length)return;
 for(const item of project.items)if(ids.has(item.id))room.removeItem(item.id);
 project.items=remaining;
 if(ids.has(selected))selected=remaining.find(i=>!i.reserveDrawable&&(!i.gender||i.gender===(project.gender||'male')))?.id||null;
 room.select(selected);
 renderList();
 renderInspector();
 changed();
}
function removeItem(id){
 if(!project.items.some(item=>item.id===id))return;
 if(!busy&&!importing?.rollback){removeItems(new Set([id]));return;}
 if(removalProject!==project)pendingRemovals.clear();
 if(!pendingRemovals.size)toast('Removal queued until the current operation finishes.');
 removalProject=project;
 pendingRemovals.add(id);
 if(preparingEquipId===id)equipController?.abort();
}
function flushRemovals(){
 if(!pendingRemovals.size||busy||importing?.rollback)return;
 const ids=new Set(pendingRemovals);
 pendingRemovals.clear();
 if(removalProject===project)removeItems(ids);
 removalProject=null;
}
document.addEventListener('clothroom-idle',flushRemovals);
document.addEventListener('clothroom-import-finished',flushRemovals);
$('delete-item').onclick=()=>removeItem(selected);

$('export-model').textContent='Export GTA clothing ZIP';
$('export-model').onclick=()=>exportItemFiles(current());
$('reset-camera').onclick=()=>room.frame();$('background-toggle').setAttribute('aria-label','Wardrobe room');
$('background-toggle').onclick=()=>{
 if(!room?.environment)return task(loadWardrobeRoom,'Loading wardrobe…',{interactive:true});
 dark=!dark;
 room.dark(dark);
 $('background-toggle').setAttribute('aria-pressed',String(!dark));
};
let motionRequest=0;
$$('[data-motion]').forEach(button=>button.onclick=()=>{
 const apply=async()=>{
  const request=++motionRequest,character=room.character;
  if(button.dataset.motion!=='arms')await ensureMotionClips();
  if(request!==motionRequest||room.character!==character)return;
  const result=room.setMotion(button.dataset.motion);
  $$('[data-motion]').forEach(control=>control.classList.toggle('selected',control===button));
  if(!room.isDemo){
   $('clip-select').value=result===false||result===true?'':String(result);
   if(result===false)toast('This character has no matching animation clip. Import a character containing that animation.');
  }
 };
 if(importing){apply().catch(fail);return;}
 return task(apply,'Loading animation…',{interactive:true});
});
$('play-pause').onclick=()=>{room.playing=!room.playing;updatePlaybackButton(room.playing);};
const speedButtons=$$('#speed-presets button');
for(const button of speedButtons)button.onclick=()=>{
 room.speed=Number(button.dataset.speed);
 for(const preset of speedButtons)preset.setAttribute('aria-pressed',String(preset===button));
};
$('import-ped').onclick=()=>choose('.glb,.gltf,.vrm,.bin,'+textureAccept,importCharacter);
$('reset-ped').onclick=()=>task(async()=>{project.ped=null;await rebuild();changed();});$('clip-select').onchange=()=>task(async()=>{const value=$('clip-select').value,wanted=value===''?null:room.clips[Number(value)];if(wanted)await ensureMotionClips();const index=wanted?room.clips.findIndex(c=>c.name===wanted.name&&c.userData?.dictionary===wanted.userData?.dictionary):'';room.playClip(index);$('clip-select').value=String(index);$$('[data-motion]').forEach(x=>x.classList.remove('selected'));});
$('body-visible').onchange=()=>room.bodyVisible($('body-visible').checked);$('wireframe').onchange=()=>room.wireframe($('wireframe').checked);$('skeleton-visible').onchange=()=>room.setSkeletonVisible($('skeleton-visible').checked);$('auto-rotate').onchange=()=>room.autoRotate=$('auto-rotate').checked;
$('project-name').oninput=()=>{project.name=$('project-name').value||'Untitled pack';changed();};$('save-project').onclick=()=>save(true).then(saved=>{if(saved)toast('Project saved.');}).catch(fail);
$('export-project').onclick=()=>{exportChecks();$('export-dialog').showModal();};$('download-project').onclick=()=>task(()=>exportProject());$('download-fivem').onclick=()=>task(()=>exportProject(true));
async function showProjects(){
 const [files,legacy]=await Promise.all([api('saved-project-files',{}),api('projects')]);
 const projects=[...files,...legacy.filter(p=>!p.id.endsWith('.backup'))].sort((a,b)=>b.updated-a.updated);
 $('project-list').innerHTML=projects.map(p=>`<button class="project-row" ${p.key?'data-project-file':'data-project'}="${esc(p.key||p.id)}" title="${esc(p.folder||p.name)}"><span><b>${esc(p.name)}</b>${p.folder?`<br><span class="helper">${esc(p.folder)}</span>`:''}</span><small>${new Date(p.updated*1000).toLocaleDateString()}</small></button>`).join('')||'<p class="helper">Choose a saved clothing project file. Use Import for archives.</p>';
 $('open-dialog').showModal();
}
async function showOpenedProject(restored,destination=null){
 projectDestination=destination?{id:restored.id,...destination}:null;
 project=restored;removePedClothing(project);dirty=false;savedProjects.add(project.id);saveStatus();await rebuild();
 workspaceHistory.resetHistory();
 $('open-dialog').close();toast('Project opened.');
}
$('open-project').onclick=()=>task(showProjects);
$('project-list').onclick=e=>{
 const row=e.target.closest('[data-project],[data-project-file]');
 if(!row)return;
 task(async()=>{
  if(!await confirmProjectChange())return;
  const key=row.dataset.projectFile;
  if(key){
   const opened=await api('open-saved-project-file',{key,withPath:true});
   await showOpenedProject(opened.project,{path:opened.path});
  }else await showOpenedProject(await api('projects/'+row.dataset.project));
  if(!key)localStorage.setItem('clothroom-last-project',project.id);
 });
};
$('new-project').onclick=()=>task(async()=>{if(!await confirmProjectChange())return;project=fresh();projectDestination=null;dirty=false;saveStatus();await rebuild();$('open-dialog').close();$('add-dialog').showModal();});
$('restore-project').onclick=()=>{
 const picker=chooseNativeProject();
 if(picker)return task(async()=>{
  const path=await picker;
  if(!path||!await confirmProjectChange())return;
  const opened=await api('open-local-project-file',{path});
  await showOpenedProject(opened.project,{path:opened.path});
 });
 if(window.showOpenFilePicker)return task(async()=>{
  let handle;
  try{[handle]=await window.showOpenFilePicker({types:[{description:'Clothing project',accept:{'application/json':['.clothroom']}}]});}
  catch(error){if(error.name==='AbortError')return;throw error;}
  if(!await confirmProjectChange())return;
  const file=await handle.getFile();
  await showOpenedProject(await api('open-project-file',JSON.parse(await file.text())),{handle});
 });
 return choose('.clothroom',async ([file])=>{
  if(!/\.clothroom$/i.test(file.name))throw Error('Choose a clothing project file.');
  if(!await confirmProjectChange())return;
  await showOpenedProject(await api('open-project-file',JSON.parse(await file.text())));
 },false);
};
const folderBridge=window.kesslurDesktop&&window.chrome?.webview;
function chooseImportFolders(){
 if(folderBridge){folderBridge.postMessage({type:'choose-import-folders'});return;}
 $('folder-input').value='';$('folder-input').click();
}
$('import-resource').onclick=$('import-model-folder').onclick=chooseImportFolders;
folderBridge?.addEventListener('message',event=>{
 const result=event.data;
 if(result?.type==='import-folders-selected'&&result.folders?.length){
  task(()=>runImport(()=>importLocalFolders(result.folders)),'Reading folders…',{interactive:true,startupImport:true});
 }
});
async function importLocalFolders(folders){
 importProgress('Scanning selected folders…',0);
 const result=await api('import-folders',{folders,operation:importing.operation});
 importing.failureEntries.push(...(result.warnings||[]));
 importProgress('Sorting imported clothing…',80);
 const before=new Set(project.items.map(item=>item.id));
 const assetIndex=importAssetIndex();
 for(const record of result.assets)upsertImported(record,assetIndex);
 const fileCount=result.assets.length;
 importing.uploaded+=fileCount;
 const count=await addImportedModels(result.assets,{sortingStart:80});
 const ids=project.items.filter(item=>!before.has(item.id)).map(item=>item.id);
 document.dispatchEvent(new CustomEvent('clothroom-imported',{detail:{ids,files:result.assets.length,duplicates:Math.max(0,count-ids.length)}}));
 if(fileCount)changed();
 if(!ids.length&&importing.failureEntries.length)return;
 if(!fileCount){toast('No supported files found in the selected folders.');return;}
 toast(ids.length?'Added '+ids.length+(ids.length===1?' clothing item.':' clothing items.'):'No new clothing items found in the selected folders.');
}
$('folder-input').onchange=()=>task(()=>importFolder([...$('folder-input').files]),'Reading folders…',{interactive:true,startupImport:true});
function showResourceFiles(){let dialog=$('resource-dialog');if(!dialog){dialog=document.createElement('dialog');dialog.id='resource-dialog';dialog.innerHTML='<button class="dialog-close">×</button><span class="eyebrow">NATIVE FIVEM FILES</span><h2>Your resource.</h2><p class="helper">Replace native files after editing them in GTA authoring tools. These files are preserved when exporting to FiveM.</p><div id="native-file-list"></div>';$('export-dialog').append(document.createTextNode(''));document.body.append(dialog);dialog.querySelector('button').onclick=()=>dialog.close();}const native=project.assets.filter(a=>a.resourcePath);$('native-file-list').innerHTML=native.map((a,i)=>`<button class="project-row" data-native="${i}"><span>${esc(a.resourceName? a.resourceName+'/'+a.resourcePath:a.resourcePath)}</span><small>Replace</small></button>`).join('');$('native-file-list').onclick=e=>{const b=e.target.closest('[data-native]');if(!b)return;const a=native[Number(b.dataset.native)];choose('',async files=>{const extension=a.name.split('.').pop().toLowerCase();if(files[0].name.split('.').pop().toLowerCase()!==extension)throw Error('Use another .'+extension+' file for this replacement.');const uploaded=await upload(files[0]);const replacement={...uploaded,name:a.name,resourcePath:a.resourcePath,resourceName:a.resourceName};const previous=structuredClone(project);try{upsertImported(replacement,importAssetIndex());await rebuild();}catch(error){project=previous;await rebuild().catch(console.warn);throw error;}changed();dialog.close();toast('Native file replaced. Export the resource to use it in FiveM.');},false);};if(!dialog.open)dialog.showModal();}
const nativeButton=document.createElement('button');nativeButton.textContent='Review / replace native files';nativeButton.className='wide';nativeButton.onclick=showResourceFiles;$('export-checks').after(nativeButton);
function clearDroppedTexturePreview(){
 if(!droppedTexturePreview)return;
 droppedTexturePreview.restore?.();
 droppedTexturePreview.element.remove();
 droppedTexturePreview=null;
}
async function showDroppedTexturePreview(item,textures){
 if(!project.items.includes(item))throw Error('The clothing piece for this drop is no longer available.');
 const element=document.createElement('div');
 element.className='dropped-texture-preview';
 element.innerHTML='<label>Temporary texture preview <select aria-label="Preview texture"></select></label><button type="button">Clear preview</button>';
 const picker=element.querySelector('select');
 picker.replaceChildren(...textures.map(texture=>new Option(texture.name)));
 const preview={element,restore:null};
 droppedTexturePreview=preview;
 async function show(index){
  const source=textures[index],local=source instanceof File,url=local?URL.createObjectURL(source):assetURL(source);
  preview.restore?.();
  preview.restore=null;
  try{
   const restore=await room.previewItemTexture(item.id,source.name,url);
   if(droppedTexturePreview!==preview){restore();return;}
   preview.restore=restore;
  }finally{if(local)URL.revokeObjectURL(url);}
 }
 element.querySelector('button').onclick=clearDroppedTexturePreview;
 picker.onchange=async()=>{
  picker.disabled=true;
  try{await show(picker.selectedIndex);}
  catch(error){if(droppedTexturePreview===preview){clearDroppedTexturePreview();fail(error);}}
  finally{picker.disabled=false;}
 };
 try{await show(0);if(droppedTexturePreview===preview)$('viewport').append(element);}
 catch(error){if(droppedTexturePreview===preview)clearDroppedTexturePreview();throw error;}
}
const viewport=document.querySelector('.workspace');
const dropOverlay=$('drop-overlay');
let dragCount=0;
const isFileDrag=event=>event.dataTransfer?.types.includes('Files');
function clearDrop(){
 dragCount=0;
 dropOverlay.classList.remove('visible');
}
for(const type of ['drop','dragend'])window.addEventListener(type,clearDrop,true);
window.addEventListener('blur',clearDrop);
window.addEventListener('keydown',event=>{
 if(event.key==='Escape'&&dragCount)clearDrop();
},true);
viewport.addEventListener('dragenter',e=>{
 if(!isFileDrag(e))return;
 e.preventDefault();
 dragCount++;
 dropOverlay.classList.toggle('visible',!e.target.closest('#texture-drop-zone'));
});
viewport.addEventListener('dragover',e=>{if(isFileDrag(e))e.preventDefault();});
viewport.addEventListener('dragleave',()=>{if(dragCount&&--dragCount===0)clearDrop();});
viewport.addEventListener('drop',e=>{
 if(!isFileDrag(e))return;
 e.preventDefault();
 const fallback=[...e.dataTransfer.files];
 if(e.target.closest('#item-panel')&&fallback.length&&fallback.every(isTextureImage)){
  toast('Drop textures on the Add textures area above the variation list.');
  return;
 }
 if(fallback.length&&fallback.every(file=>isTextureImage(file)&&!file.webkitRelativePath)){
  const textures=snapshotDroppedTextures(fallback);
  const item=current(),onModel=!!e.target.closest('.studio')&&!!item;
  task(async()=>{
   if(onModel)await studioStartup;
   const preview=onModel?files=>showDroppedTexturePreview(item,files):null;
   return readTextureDrop(fallback,textures,{choose,upload,api},preview||importFolder,preview);
  },'Reading dropped textures…',{interactive:true,startupImport:!onModel});
  return;
 }
 const entries=[...e.dataTransfer.items].map(i=>i.webkitGetAsEntry?.()).filter(Boolean);task(async()=>{const files=[];async function visit(entry,path=''){if(entry.isFile){const f=await new Promise((resolve,reject)=>entry.file(resolve,reject));f.sourcePath=path+f.name;files.push(f);}else if(entry.isDirectory){const reader=entry.createReader();while(true){const batch=await new Promise((resolve,reject)=>reader.readEntries(resolve,reject));if(!batch.length)break;for(const child of batch)await visit(child,path+entry.name+'/');}}}for(const entry of entries)await visit(entry);await importFolder(entries.length?files:fallback);},'Reading dropped files…',{interactive:true,startupImport:true});});
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
window.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key==='s'){e.preventDefault();save(true).catch(fail);}});

// The paint editor works on a local canvas. Applied PNGs become ordinary project assets.
const canvas=$('paint-canvas'),ctx=canvas.getContext('2d',{willReadFrequently:true});let undo=[],drawing=false,paintItem=null;
function pushUndo(){undo.push(ctx.getImageData(0,0,canvas.width,canvas.height));if(undo.length>12)undo.shift();}
function point(e){const r=canvas.getBoundingClientRect(),scale=Math.min(r.width/canvas.width,r.height/canvas.height),left=r.left+(r.width-canvas.width*scale)/2,top=r.top+(r.height-canvas.height*scale)/2;return{x:(e.clientX-left)/scale,y:(e.clientY-top)/scale};}
$('paint-texture').onclick=()=>task(async()=>{const item=current();if(!item)return;paintItem=item.id;undo=[];canvas.width=canvas.height=1024;ctx.fillStyle=item.colour;ctx.fillRect(0,0,1024,1024);const a=asset(item.texture);if(a){if(a.name.toLowerCase().endsWith('.dds'))throw Error('DDS can be previewed, but paint editing needs a PNG, JPEG or WebP replacement.');const image=new Image();image.src=assetURL(a);await image.decode();canvas.width=Math.min(image.naturalWidth,4096);canvas.height=Math.min(image.naturalHeight,4096);ctx.drawImage(image,0,0,canvas.width,canvas.height);}else{const original=clothingImage();if(original){canvas.width=Math.min(original.naturalWidth||original.width,4096);canvas.height=Math.min(original.naturalHeight||original.height,4096);ctx.drawImage(original,0,0,canvas.width,canvas.height);}}$('paint-dialog').showModal();});
canvas.addEventListener('pointerdown',e=>{pushUndo();drawing=true;canvas.setPointerCapture(e.pointerId);const p=point(e);ctx.beginPath();ctx.moveTo(p.x,p.y);ctx.lineTo(p.x+.01,p.y+.01);ctx.strokeStyle=$('brush-colour').value;ctx.lineWidth=Number($('brush-size').value);ctx.lineCap='round';ctx.lineJoin='round';ctx.stroke();});canvas.addEventListener('pointermove',e=>{if(!drawing)return;const p=point(e);ctx.lineTo(p.x,p.y);ctx.stroke();});canvas.addEventListener('pointerup',()=>drawing=false);canvas.addEventListener('pointercancel',()=>drawing=false);
$('paint-undo').onclick=()=>{const state=undo.pop();if(state)ctx.putImageData(state,0,0);};$('paint-fill').onclick=()=>{pushUndo();ctx.fillStyle=$('brush-colour').value;ctx.fillRect(0,0,canvas.width,canvas.height);};
$('paint-logo').onclick=()=>choose('.png,.jpg,.jpeg,.webp',async files=>{const image=await createImageBitmap(files[0]);pushUndo();const scale=Math.min(canvas.width*.4/image.width,canvas.height*.4/image.height);ctx.drawImage(image,(canvas.width-image.width*scale)/2,(canvas.height-image.height*scale)/2,image.width*scale,image.height*scale);image.close();},false);
$('paint-text').onclick=()=>{const value=prompt('What would you like the lettering to say?');if(!value)return;pushUndo();ctx.fillStyle=$('brush-colour').value;ctx.font=`bold ${Math.round(canvas.width*.065)}px sans-serif`;ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(value,canvas.width/2,canvas.height/2,canvas.width*.9);};
$('paint-download').onclick=()=>canvas.toBlob(blob=>download(blob,'clothroom-texture.png'),'image/png');$('paint-apply').onclick=()=>task(async()=>{const item=project.items.find(i=>i.id===paintItem);if(!item)throw Error('This clothing item no longer exists.');const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png')),a=remember(await upload(new File([blob],item.name+'-painted.png',{type:'image/png'})));await room.setTexture(item.id,a);item.texture=a.id;item.colour='#ffffff';room.setMaterial(item.id,item);renderInspector();changed();$('paint-dialog').close();toast('Painted texture saved locally and applied.');});

async function ensureMotionClips(){if(!room.isNative||!room.clips.some(c=>c.userData?.deferred))return;const character=room.character,clips=await api('character-animations/'+(project.gender||'male'),undefined,false,{signal:null,progress:false});if(room.character!==character)return;room.clips=room.nativeClips(clips);characterUI();}
async function loadWardrobeRoom(){
 const position=room.camera.position.clone(),target=room.controls.target.clone();
 try{
  const environment=await api('dressing-room',undefined,false,{signal:null});
  await measure('room.build',async()=>room.loadRoom(await previewResponse(await fetch('/api/preview-assets/'+environment.id,{headers:{Accept:packetType}}))));
  dark=false;
  room.dark(false);
  room.resize();
  // OrbitControls can introduce tiny rounding changes between startup frames.
  const unchanged=(current,initial)=>current.distanceToSquared(initial)<1e-8;
  if(unchanged(room.camera.position,position)&&unchanged(room.controls.target,target))room.frame();
  $('background-toggle').setAttribute('aria-pressed','true');
 }catch(error){
  dark=true;
  room.dark(true);
  throw Error('Room unavailable: '+error.message);
 }
}
async function init(){
 const startupDone=startTiming('startup'),workspaceDone=startTiming('startup.workspace-ready');
 try{
  loadingStage('lighting');
  const params=new URLSearchParams(location.search);
  const last=params.get('project')||localStorage.getItem('clothroom-last-project');
  const savedProject=params.has('open-project-file')?api('startup-project?with-path=1'):last?api('projects/'+encodeURIComponent(last)).catch(()=>null):null;
  const defaults=api(savedProject?'appearance-defaults':'appearance-defaults?prepare=1',undefined,false,{signal:null}).catch(()=>null);
  const session=await api('session');
  token=session.token;
  if($('help-dialog').hasAttribute('data-first-launch'))
   void api('first-launch-welcome',{}).catch(error=>console.warn('Could not save first launch state:',error));
  document.querySelector('.brand-icon').title='v'+session.version;
  $('storage-path').textContent=session.storage;
  const setupDone=startTiming('studio.setup');
  room=new DressingRoom($('viewport'),fit=>{const item=current();if(configuration?.id===item?.id&&configuration){configuration.fit=fit;updateConfigurationAxes();}else if(item){item.fit=fit;renderAxes();changed();}},{deferEnvironment:true});
  installFitSave();
  room.transform.addEventListener('dragging-changed',event=>{
   if(configuration){if(event.value)configurationHistoryChanged();else recordConfiguration();}
  });
  room.transform.addEventListener('mouseDown',()=>{if(!configuration)document.dispatchEvent(new Event('clothroom-history-checkpoint'));});
  setupDone();
  room.loading=true;
  room.dark(true);
  loadingStage('lighting','ready');
  loadingStage('clothing');
  room.nativePreview=(a,item,records,options={})=>{
   const manifest=records||project.assets;
   const active=item?.nativeSource?activeTextureVariation(item,nativeVariations(item,manifest)):null;
   const variation=active?.id||(item?.nativeSource?null:item?.nativeTextureSource)||null;
   const companions=previewCompanions(a,{nativeTextureSource:variation},manifest)
    .filter(record=>!item?.disabledVariations?.includes(record.id)&&(!active||!/\.ytd$/i.test(record.name)));
   if(active)companions.push(active);
   return api('native-preview',{
    id:a.id,name:a.name,component:item?.component,resource:a.resourceName||null,gender:item?.gender||project.gender||'male',
    assets:companions,variation,
    lod:item?.thumbnailRequested?'High':item?.previewLod||'High',thumbnail:!!item?.thumbnailRequested,
    cloth:item?.clothSource||null,ped:project.ped||null,asPed:!item&&a.id===project.ped,materialsOnly:!!options.materialsOnly,cacheOnly:!!options.cacheOnly
   },false,studioStarting?{...options,signal:null,progress:false}:options);
  };
  if(savedProject){const saved=await savedProject;if(saved){project=saved.project??saved;removePedClothing(project);projectDestination=saved.path?{id:project.id,path:saved.path}:null;savedProjects.add(project.id);}}
  renderList(true);
  saveStatus();
  workspaceDone();
  projectReady.resolve(true);
  loadingStage('clothing','ready');
  loadingStage('character');
  appearanceDefaults||=await defaults;
  await rebuild();
  if(room.isNative)room.frame();
  await measure('lighting.compile',()=>room.renderer.compileAsync(room.scene,room.camera));
  await measure('scene.first-frame',()=>room.renderer.render(room.scene,room.camera));
  room.frameDirty=true;
  room.lastYaw=room.world.rotation.y;
  room.loading=false;
  loadingStage('character','ready');
  startupDone();
  $('startup-loading').hidden=true;
  window.clothroom={get project(){return project;},room,save,isSaving:()=>!!saving,hasUnsavedChanges:()=>dirty};
  document.dispatchEvent(new Event('clothroom-ready'));
  finishWelcomeStartup();
  // Let the active character appear before preparing the other body.
  requestAnimationFrame(()=>setTimeout(()=>preloadInactivePeds().catch(()=>{}),0));
 }catch(error){
  startupDone('error');
  workspaceDone('error');
  fail(error);
  $('scene-info').textContent='Could not start the studio. '+error.message;
  $('startup-loading').textContent='Could not load the studio. '+error.message;
  finishWelcomeStartup(error);
 }
}
setupWindowControls();studioStartup=init().finally(()=>{studioStarting=false;projectReady.resolve(false);});

// Simple local mesh brushes; each stroke is persisted in the project and GLB exports.
const sculptSection=document.createElement('div');sculptSection.innerHTML='<div class="divider"></div><h3>Reshape the model</h3><p class="helper">Pause the character and brush the clothing. Small changes work best; the original imported file stays intact.</p><label class="check"><input type="checkbox" id="sculpt-enabled"> Enable shape brush</label><select id="sculpt-mode" class="wide"><option value="pull">Pull outward</option><option value="push">Push inward</option><option value="smooth">Relax surface</option><option value="pinch">Pinch towards brush centre</option></select><label class="slider-field">Brush size<input id="sculpt-radius" type="range" min="0.02" max="0.4" value="0.12" step="0.01"></label><label class="slider-field">Strength<input id="sculpt-strength" type="range" min="0.001" max="0.03" value="0.006" step="0.001"></label><button class="wide" id="sculpt-undo">Undo last shape stroke</button>';$('export-model').before(sculptSection);let sculptUndo=null;
$('sculpt-enabled').onchange=()=>{const enabled=$('sculpt-enabled').checked;room.select(selected,false);$('gizmo-toggle').checked=false;room.enableSculpt(enabled,()=>({mode:$('sculpt-mode').value,radius:Number($('sculpt-radius').value),strength:Number($('sculpt-strength').value)}),(positions,before)=>{const item=current();if(!item)return;sculptUndo={id:item.id,positions:before};item.meshEdits=positions;changed();});if(enabled){room.playing=false;updatePlaybackButton(false);toast('Shape brush enabled. Drag over the clothing to reshape it.');}};
$('sculpt-undo').onclick=()=>{if(!sculptUndo)return;const item=project.items.find(i=>i.id===sculptUndo.id);if(!item)return;item.meshEdits=sculptUndo.positions;room.applyMeshEdits(item.id,item.meshEdits);sculptUndo=null;changed();};

const genderChoice=document.createElement('div');genderChoice.className='library-ped-switch';genderChoice.setAttribute('role','group');genderChoice.setAttribute('aria-label','Default character');
genderChoice.innerHTML='<button type="button" data-gender="male" class="selected" title="Default male" aria-label="Default male" aria-pressed="true"><span aria-hidden="true">♂</span></button><button type="button" data-gender="female" title="Default female" aria-label="Default female" aria-pressed="false"><span aria-hidden="true">♀</span></button>';
$('character-name').closest('.character-card').after(genderChoice);
const selectionByCharacter=new WeakMap();
$$('[data-gender]').forEach(button=>button.onclick=()=>{
 const gender=button.dataset.gender;
 const swap=async()=>{
  if(!project.ped&&project.gender===gender&&room.defaultPedGender===gender)return;
  appearanceDefaults||=await api('appearance-defaults');
  const parts=defaultPedParts(gender),defaults=appearanceDefaults[gender];
  let prepared,changedParts=false;
  while(!prepared){
   try{prepared=await prepareDefaultPed(gender,parts);}
   catch(error){
    const component=/^That (.+) variant is not available$/.exec(error.message)?.[1];
    if(!component||!(component in parts))throw error;
    const replacement=defaults[component];
    if(parts[component]===replacement)throw error;
    if(replacement===undefined)delete parts[component];else parts[component]=replacement;
    changedParts=true;
   }
  }
  if(changedParts){
   (project.bodyParts||={})[gender]=parts;
   toast('Unavailable body variants were replaced with defaults.');
  }
  const outgoingGender=project.gender||'male';
  const selections=selectionByCharacter.get(project)||{};
  selections[outgoingGender]=selected;
  selectionByCharacter.set(project,selections);
  const compatible=item=>item&&(!item.gender||item.gender===gender);
  const remembered=project.items.find(item=>item.id===selections[gender]);
  const outgoing=current();
  const restored=compatible(remembered)?remembered.id:compatible(outgoing)?outgoing.id:null;
  project.gender=gender;project.ped=null;
  await rebuild(prepared,restored);
  changed();
 };
 const state=importing;
 if(state&&!state.finishing&&!state.controller.signal.aborted){
  state.pedSwitch=(state.pedSwitch||Promise.resolve()).then(()=>studioStartup).then(swap).catch(fail);
  return;
 }
 return task(async()=>{await swap();},'Switching character…',{interactive:true});
});
function importAssetKey(asset){
 return asset.resourcePath
  ?JSON.stringify([asset.resourceName,asset.resourcePath])
  :JSON.stringify([asset.resourceName||null,asset.id,asset.name]);
}
function importAssetIndex(){
 const positions=new Map();
 project.assets.forEach((asset,index)=>{
  const key=importAssetKey(asset);
  if(!positions.has(key))positions.set(key,index);
 });
 return positions;
}
function upsertImported(a,positions){
 const key=importAssetKey(a),index=positions.get(key);
 if(index===undefined){
  positions.set(key,project.assets.length);
  project.assets.push(a);
  return;
 }
 if(!a.resourcePath){
  if(a.importedCharacter)project.assets[index].importedCharacter=true;
  return;
 }
 replaceNativeAsset(project,index,a);
}
async function addImportedModels(records,{sortingStart=80*((importing?.completedBytes||0)/(importing?.totalBytes||1)),sortingEnd=sortingStart+15}={}){
 const assignDone=startTiming('import.catalog');
 const remembered=await api('import-decisions').catch(()=>({}));
 const unreal=records.filter(record=>isUnrealFile(record.name)||isIoStoreCompanion(record,records));
 if(unreal.length){
  for(const record of unreal)records.splice(records.indexOf(record),1);
  try{
   const {assets}=await api('unreal-files',{assets:unreal,operation:importing?.operation});
   for(const asset of assets)remember(asset);
   records.push(...assets);
  }catch(error){
   if(error.name==='AbortError'||error.code==='storage-full'||!importing)throw error;
   const source=unreal.find(record=>/\.(?:uasset|utoc)$/i.test(record.name))||unreal[0];
   importing.failureEntries.push({name:source.sourcePath||source.name,reason:error.message});
  }
 }
 const bundles=records.filter(record=>/\.bundle$/i.test(record.name));
 const conversionEnd=bundles.length?sortingStart+.65*(sortingEnd-sortingStart):sortingStart;
 const conversionProgress=index=>sortingStart+(conversionEnd-sortingStart)*index/bundles.length;
 const importSignal=importing?.controller.signal;
 for(const [index,source] of bundles.entries()){
  importSignal?.throwIfAborted();
  importProgress(`Converting Unity bundle ${index+1} of ${bundles.length} · ${source.name}`,conversionProgress(index));
  try{
   const {assets,warnings}=await api('unity-bundle-import',{source,operation:importing?.operation},false,{signal:importSignal});
   importSignal?.throwIfAborted();
   for(const asset of assets)remember(asset);
   records.splice(records.indexOf(source),1,...assets);
   if(importing)importing.skipped.push(...warnings);
  }catch(error){
   if(error.name==='AbortError'||error.code==='storage-full'||!importing)throw error;
   records.splice(records.indexOf(source),1);
   importing.failureEntries.push({name:source.sourcePath||source.name,reason:error.message});
  }
 }
 if(bundles.length)importProgress('Sorting imported clothing…',conversionEnd);
 let blenderUnavailable;
 for(const source of [...records].filter(a=>isBlenderModel(a.name))){
  try{
   if(blenderUnavailable)throw blenderUnavailable;
   const converted=await api('blender-import',{model:source,assets:records});
   remember(converted);records.splice(records.indexOf(source),1,converted);
  }catch(error){
   if(error.name==='AbortError'||error.code==='storage-full'||!importing)throw error;
   if(error.code==='blender-unavailable')blenderUnavailable=error;
   records.splice(records.indexOf(source),1);
   importing.skipped.push({name:source.sourcePath||source.name,reason:error.message});
  }
 }
 for(const [index,source] of records.entries()){
  if(!needsTextureConversion(source.name))continue;
  try{
   const texture=await normalizeImportedTexture(source);
   records[index]=remember(texture);
  }catch(error){
   if(error.name==='AbortError'||error.code==='storage-full'||!importing)throw error;
   importing.failureEntries.push({name:source.sourcePath||source.name,reason:error.message});
  }
 }
 const isPed=nativePedMatcher(project.assets);
 const pedFiles=records.filter(isPed);
 if(importing)for(const record of pedFiles){
  importing.skipped.push({kind:'ped',name:record.sourcePath||record.name,reason:'Native character file. Import it from Character → Advanced tools → Custom character project.'});
 }
 const excluded=new Set(pedFiles);
 const existing=new Set(project.items.map(item=>JSON.stringify([item.model,item.sourceName,item.sourceResource||null])));
 const singlePlayerCloth=new Map(records.filter(a=>a.resourceName?.startsWith('single-player:')&&/\.yld$/i.test(a.name))
  .map(a=>[a.resourceName+'/'+a.name.toLowerCase(),a.id]));
 const models=records.filter(a=>!excluded.has(a)&&isModelFile(a.name)&&!/\.(yft|bundle)$/i.test(a.name)&&!isBlenderModel(a.name)).sort((a,b)=>compareNames(a.resourceName||'',b.resourceName||'')||compareNames(a.name,b.name));
 const reserved=await auditDrawableSlots(models.filter(model=>/\.ydd$/i.test(model.name)).map(model=>model.id),importSignal);
 const firstCount=project.items.length,initialSelection=selected;
 let published=firstCount,firstPublished=false,sliceStarted=performance.now();
 const publish=()=>{
  sortClothing();renderList(true);published=project.items.length;
  if(!firstPublished){firstPublished=true;assignDone();}
 };
 for(const [modelIndex,model] of models.entries()){
  importing?.controller.signal.throwIfAborted();
  const key=JSON.stringify([model.id,model.name,model.resourceName||null]);
  if(!existing.has(key)){
   existing.add(key);
   const item=newItem();item.model=model.id;item.name=model.name.replace(/\.[^.]+$/,'');item.sourceName=model.name;item.sourceResource=model.resourceName||null;
   if(/\.pskx?$/i.test(model.name))item.pskForward=true;
   modelInfo(item,model);
   if(model.gta6){
    item.sourceGame='gta6';
    item.name=model.name.replace(/\.glb$/i,'');
    item.gender=model.gta6Gender||null;
    item.genderConfirmed=!!item.gender;
    item.component=null;
    item.sourceDrawable=null;
    item.slot=model.importedCharacter?'character':'accessories';
    if(/^(?:shirt|tshirt|tanktop|jacket|coat|hoodie|sweater|vest|blouse)/i.test(item.name)){item.slot='tops';item.component='jbib';}
    else if(/^(?:pants|shorts|skirt)/i.test(item.name)){item.slot='legs';item.component='lowr';}
    else if(/^(?:shoes|boots|sandals)/i.test(item.name)){item.slot='feet';item.component='feet';}
    else if(/^(?:hat|cap|helmet|beanie)/i.test(item.name)){item.slot='accessories';item.component='p_head';}
   }
   if(model.name.toLowerCase().endsWith('.ydd')){
    item.nativeSource=model.id;item.bound=true;
    const cloth=singlePlayerCloth.get(model.resourceName+'/'+model.name.toLowerCase().replace(/\.ydd$/,'.yld'));
    if(cloth)item.clothSource=cloth;
    const component=model.name.split('^').pop().split('_')[0].toLowerCase();
    item.slot={jbib:'tops',uppr:'tops',lowr:'legs',feet:'feet'}[component]||'accessories';
   }
   const decision=remembered[model.id];
   if(decision){
    if(!item.component&&decision.component){item.component=decision.component;item.slot={jbib:'tops',uppr:'tops',lowr:'legs',feet:'feet'}[item.component]||'accessories';}
    if(!item.gender&&decision.gender){item.gender=decision.gender==='both'?'male':decision.gender;item.genderConfirmed=true;item.assignmentRemembered=true;}
   }
   if(item.nativeSource&&!componentLabels[item.component]){
    item.component=null;
    try{
     const {component}=await api('import-category',{id:model.id,gender:item.gender||project.gender});
     if(componentLabels[component]){
      item.component=component;item.slot={jbib:'tops',uppr:'tops',lowr:'legs',feet:'feet'}[component]||'accessories';
     }
    }catch(error){if(error.name==='AbortError')throw error;}
   }
   item.visible=false;
   if(reserved.has(item.nativeSource))reserveNativePlaceholder(item);
   project.items.push(item);
   if(decision?.gender==='both'&&item.assignmentRemembered){const copy=structuredClone(item);copy.id=crypto.randomUUID();copy.gender='female';copy.bothCopyOf=item.id;copy.forceNew=true;item.forceNew=true;project.items.push(copy);}
  }
  const previewReady=importing&&project.items.length-published>=(firstPublished?256:24);
  if(previewReady)publish();
  if(previewReady||performance.now()-sliceStarted>=8){
   importProgress(`Sorting model ${modelIndex+1} of ${models.length} · ${model.name}`,conversionEnd+(sortingEnd-conversionEnd)*(modelIndex+1)/models.length);
   await new Promise(resolve=>setTimeout(resolve,0));sliceStarted=performance.now();
  }
 }
 importing?.controller.signal.throwIfAborted();
 const importState=importing;
 await seedTextureSlots(project.items.slice(firstCount),importState?{
  signal:importState.controller.signal,
  progress:state=>{
   if(importing===importState&&!importState.controller.signal.aborted)
    importProgress(state.label,sortingEnd);
  }
 }:{});
 importState?.controller.signal.throwIfAborted();
 if(selected===initialSelection)selected=project.items.findLast(item=>!item.reserveDrawable)?.id||null;
 renderList();renderInspector();assignDone();
 return models.length;
}
async function importArchive(files){return runImport(()=>importArchiveFile(files));}
async function importArchiveFile(files){
 planImport(files);
 const file=files[0],state=importing;
 const from=95*state.completedBytes/state.totalBytes;
 const to=95*(state.completedBytes+file.size+65536)/state.totalBytes;
 const at=fraction=>from+(to-from)*fraction;
 const archive=await upload(file,{progress:(bytes,finished)=>importProgress(
  'Copying '+file.name+' locally',at(.25*(finished?1:bytes/Math.max(1,file.size))))});
 importProgress('Opening '+file.name,at(.25));
 const result=await api('import-archive',{id:archive.id,name:file.name,operation:state.operation},false,{
  progress:({label,done,total})=>{
   if(importing===state&&!state.controller.signal.aborted)importProgress(label,at(.25+.65*done/Math.max(1,total)));
  }
 });
 importProgress('Adding clothing to the library',at(.90));
 if(result.warnings?.length){state.failureEntries.push(...result.warnings);state.retryFiles.push(file);}
 if(result.project){
  importing.finishing=true;
  try{if(!await confirmProjectChange())return;}finally{importing.finishing=false;}
  importing.controller.signal.throwIfAborted();
  await studioStartup;
  project=result.project;removePedClothing(project);dirty=false;savedProjects.add(project.id);await rebuild();saveStatus();
  toast('Portable project imported.');return;
 }
 const assetIndex=importAssetIndex();for(const record of result.assets)upsertImported(record,assetIndex);const before=new Set(project.items.map(i=>i.id));const count=await addImportedModels(result.assets,{sortingStart:at(.90),sortingEnd:to});importProgress('Clothing added to the library',to);document.dispatchEvent(new CustomEvent('clothroom-imported',{detail:{ids:project.items.filter(i=>!before.has(i.id)).map(i=>i.id),files:result.assets.length,duplicates:Math.max(0,count-project.items.filter(i=>!before.has(i.id)).length)}}));changed();$('add-dialog').close();toast(`Opened ${files[0].name}: ${result.assets.length} files, ${count} models, ${result.resources} FiveM resources.`);}

const archiveButton=document.createElement('button');archiveButton.id='import-archive';archiveButton.className='wide primary';archiveButton.textContent='Import archive';archiveButton.onclick=()=>choose(acceptFiles(archiveExtensions),importFolder,true,{interactive:true,startupImport:true});$('import-model').before(archiveButton);
const importFormats=document.createElement('details');importFormats.className='settings-group';importFormats.id='supported-import-files';
importFormats.innerHTML=`<summary>Supported file types</summary><p class="helper">
 <strong>Models</strong> · YDD, FBX, PSK, PSKX, BLEND, DAE, STL, PLY, GLB, glTF, OBJ, Unity .bundle, USD, USDA, USDC, USDZ, ABC, VRM, 3MF<br>
 <strong>Textures and companions</strong> · PNG, JPG, JPEG, WebP, DDS, TGA, TIF, TIFF, EXR, KTX2, YTD, MTL, BIN<br>
 <strong>Unreal packages and companions</strong> · ${unrealExtensions.map(ext=>'.'+ext).join(', ')}<br>
 <strong>Archives</strong> · ${archiveExtensions.map(ext=>ext.toUpperCase()).join(', ')}<br>
 <strong>Pack files</strong> · YFT, YLD, YMT, META, LUA, FXAP, CFG, DAT, XML, JSON, TXT, MD, JS, CSS, HTML, SVG, OGG, WAV<br>
 BLEND, USD and Alembic require a local Blender installation.<br>
 <strong>GTA VI</strong> · Use Import folder for a SixNG pedestrian export with its Catalog, models and shared DDS textures.</p>`;
$('import-model-folder').after(importFormats);
$('add-dialog').addEventListener('close',()=>{importFormats.open=false;});

function exportClothingFiles(items,outfit=false){return task(async()=>{
 if(!items.length)return;
 const unconverted=items.find(item=>!item.nativeSource);
 if(unconverted)throw Error('Convert '+unconverted.name+' to GTA clothing before exporting.');
 const scopes=items.map(item=>inspectionProject(project,item,{forTool:true}));
 const scoped={...scopes[0],items:scopes.flatMap(scope=>scope.items),assets:[...new Set(scopes.flatMap(scope=>scope.assets))]};
 const selection=outfit?{items:items.map(item=>item.id)}:{item:items[0].id};
 const ordered=items.filter(item=>Number.isInteger(item.order)||Number.isInteger(item.importedDrawableOrder));
 const slots=ordered.some(item=>!exportSlots[item.id])?await fetchExportSlots(project):exportSlots;
 const drawableNumbers={};
 for(const item of ordered){
  const slot=slots[item.id];
  if((slot?.continuous&&Number.isInteger(item.order))||(slot?.imported&&Number.isInteger(item.importedDrawableOrder))){
   drawableNumbers[item.id]=slot.drawable;
  }
 }
 const blob=await api('native-export',{project:scoped,drawableNumbers,...selection},true);
 download(blob,outfit?project.name+' - outfit.zip':items[0].name+'-GTA-files.zip');
 toast(outfit?'Equipped outfit exported as ZIP.':'GTA clothing exported as ZIP.');
 },outfit?'Exporting equipped outfit…':'Exporting GTA clothing…');}
function exportItemFiles(item){if(item)return exportClothingFiles([item]);}


const variationField=document.createElement('label');variationField.className='field';variationField.innerHTML='Texture variation<select id="texture-variation" aria-label="Texture variation"></select>';$('texture-preview').before(variationField);
function nativeVariations(item,records=project.assets){
 if(isNativePlaceholder(item))return [];
 const source=findPreviewAsset(records,item?.nativeSource,item?.sourceName,item?.sourceResource,true);
 if(!source)return [];
 const variations=previewTextureVariations(source,records).filter(asset=>!item.disabledVariations?.includes(asset.id));
 if(!item.textureSlotOrder?.length)return variations;
 const ranks=new Map(item.textureSlotOrder.map((name,index)=>[name,index]));
 return variations.sort((a,b)=>(ranks.get(a.name)??ranks.size)-(ranks.get(b.name)??ranks.size));
}
function activeTextureVariation(item,variations){
 const indexed=variations[item?.nativeTextureSlot];
 return indexed&&indexed.id===item?.nativeTextureSource
  ?indexed:variations.find(record=>record.id===item?.nativeTextureSource)||variations[0];
}
function renderVariations(){
 const item=current(),variations=nativeVariations(item);
 variationField.hidden=!variations.length;
 if(!variations.length)return;
 const picker=$('texture-variation');
 const options=variations.map((a,i)=>{const option=new Option('Variation '+(i+1),a.id);option.title=a.name;return option;});
 picker.replaceChildren(...options);
 picker.selectedIndex=variations.indexOf(activeTextureVariation(item,variations));
}
const texturePicker=$('texture-variation');
document.addEventListener('clothroom-busy',()=>{texturePicker.disabled=true;});
document.addEventListener('clothroom-idle',()=>{texturePicker.disabled=false;});
texturePicker.onchange=()=>{
 const item=current(),index=texturePicker.selectedIndex,name=texturePicker.selectedOptions[0]?.title;
 if(busy){renderVariations();return;}
 return task(async()=>{
  if(!item||current()!==item)return;
  const variations=nativeVariations(item),variation=variations[index];
  if(!variation||variation.name!==name)return;
  const old=activeTextureVariation(item,variations);
  if(old){
   const hasAppearance=item.texture||(item.colour||'#ffffff').toLowerCase()!=='#ffffff'||item.textureVariations?.[old.id];
   if(hasAppearance)(item.textureVariations||={})[old.name]={texture:item.texture,colour:item.colour};
   else if(item.textureVariations?.[old.name])delete item.textureVariations[old.name];
  }
  item.nativeTextureSlot=index;
  item.nativeTextureSource=variation.id;
  const previous=item.textureVariations?.[variation.name]??item.textureVariations?.[variation.id];
  item.texture=previous?.texture||null;
  item.colour=previous?.colour||'#ffffff';
  renderInspector();
  changed();
  const group=room.items.get(item.id);
  if(group?.visible&&item.visible)await room.updateTextureVariation(item,project.assets);
  else if(group)room.removeItem(item.id);
 },'Loading texture variation…');
};

async function importFolder(files){return runImport(()=>importFolderFiles(files));}
const importPath=file=>(file.sourcePath||file.webkitRelativePath||file.name).replaceAll('\\','/');
async function importDroppedGameFolders(files){
 const groups=new Map();
 for(const file of files){
  if(!/\.(?:pak|utoc|ucas)$/i.test(file.name))continue;
  const path=importPath(file);
  const nested=path.match(/^(.*\/)?Content\/Paks\/[^/]+$/i);
  const paks=path.match(/^(.*\/)?Paks\/[^/]+$/i);
  const scope=nested?(nested[1]||'')+'Content/':paks?(paks[1]||'')+'Paks/':path.includes('/')?null:'';
  if(scope===null)continue;
  const key=scope.toLowerCase();
  if(!groups.has(key))groups.set(key,{root:nested?.[1]?.toLowerCase(),packages:[]});
  groups.get(key).packages.push(file);
 }
 const used=new Set(),folders=new Set();
 for(const [scope,{root,packages}] of groups){
  const base=packages.filter(file=>/^pakchunk\d+(?:_s\d+)?-(?:windows(?:client|noeditor|server)?|win64|linux(?:client|noeditor|server)?)\.(?:pak|utoc|ucas)$/i.test(file.name));
  const hasGlobal=packages.some(file=>/^global\.utoc$/i.test(file.name));
  const includesExecutable=scope.endsWith('content/')&&files.some(file=>{
   const path=importPath(file).toLowerCase();
   return path.startsWith((root||'')+'binaries/win64/')&&path.endsWith('-win64-shipping.exe');
  });
  if(base.length<2&&!(scope&&hasGlobal&&base.length)&&!(includesExecutable&&packages.length>=2))continue;
  const selection=(base.length>=2?base:packages).slice(0,512);
  const paths=await nativePackagePaths(selection.slice(0,4));
  const {folder}=await api('resolve-game-selection',{paths,files:selection.map(({name,size})=>({name,size}))});
  if(folder)folders.add(folder);
  else importing.failureEntries.push({name:'Unreal game packages',reason:'Use Import folder and select the installed game folder to open its packages together.'});
  for(const file of files){
   const path=importPath(file).toLowerCase();
   if(packages.includes(file)||(scope&&(path.startsWith(scope)||(root&&path.startsWith(root))||
      (scope==='content/'&&/^(?:binaries|engine)\//.test(path)))))used.add(file);
  }
 }
 if(folders.size)await importLocalFolders([...folders]);
 return used;
}

async function importFolderFiles(files){if(files.length===1&&current()&&!((files[0].sourcePath||files[0].webkitRelativePath||'').includes('/'))&&isTextureImage(files[0])){await studioStartup;return textureFiles(files);}
 const used=await importDroppedGameFolders(files);
 if(used.size){
  files=files.filter(file=>!used.has(file));
  if(!files.length)return;
 }
 const archives=files.filter(file=>isArchiveFile(file.name)&&!isIoStoreCompanion(file,files));
 const candidates=files.filter(file=>(isLibraryFile(file.name)||isIoStoreCompanion(file,files))&&
  !(file.sourcePath||file.webkitRelativePath||file.name).split(/[\\/]/).some(part=>['.git','node_modules','.env'].includes(part)));
 if(importing)importing.skipped.push(...files.filter(file=>!candidates.includes(file)&&!archives.includes(file)).map(file=>({name:file.name,reason:'Unsupported file or excluded project folder'})));
 planImport([...candidates,...archives]);
 const roots=candidates.concat(project.assets.filter(a=>a.resourcePath&&/^(fxmanifest|__resource)\.lua$/i.test(a.name)&&a.sourcePath).map(a=>({name:a.name,sourcePath:a.sourcePath}))).filter(f=>/^(fxmanifest|__resource)\.lua$/i.test(f.name)).map(f=>(f.sourcePath||f.webkitRelativePath||f.name).replaceAll('\\','/').split('/').slice(0,-1).join('/')).sort((a,b)=>b.length-a.length);
 const records=[],assetIndex=importAssetIndex();for(const file of candidates){let a;try{a=await upload(file,{convertTexture:false});}catch(error){if(error.name==='AbortError')throw error;continue;}const path=a.sourcePath.replaceAll('\\','/'),root=roots.find(r=>!r||path.startsWith(r+'/'));if(root!==undefined){a.resourcePath=root?path.slice(root.length+1):path;a.resourceName=root.split('/').pop()||'imported_resource';}else if(path.includes('/')){a.resourceName=looseScope(path);}upsertImported(a,assetIndex);records.push(a);}
 const before=new Set(project.items.map(i=>i.id));const sortingEnd=95*importing.completedBytes/importing.totalBytes;const count=await addImportedModels(records,{sortingEnd});document.dispatchEvent(new CustomEvent('clothroom-imported',{detail:{ids:project.items.filter(i=>!before.has(i.id)).map(i=>i.id),files:records.length,duplicates:Math.max(0,count-project.items.filter(i=>!before.has(i.id)).length)}}));for(const archive of archives){const completed=structuredClone(project);try{await importArchive([archive]);}catch(error){if(error.name==='AbortError')throw error;await studioStartup;await importing.previewTask;restoreImportSnapshot(completed);await rebuild(null,selected,{preservePreview:true});if(!importing.failureEntries.some(entry=>entry.name===archive.name))importing.failureEntries.push({name:archive.name,reason:error.message});importing.retryFiles.push(archive);}}
 if(records.length){changed();$('add-dialog').close();toast(`${records.length} files sorted into your library · ${count} models. Texture variations and existing resource paths retained.`);}else if(!archives.length)throw Error('No supported clothing files were found in this folder.');
}

const checkButton=document.createElement('button');checkButton.id='check-pack';checkButton.textContent='Check pack & load order';$('import-resource').before(checkButton);
const checksDialog=document.createElement('dialog');checksDialog.id='checks-dialog';checksDialog.innerHTML='<button class="dialog-close">×</button><span class="eyebrow">PACK HEALTH</span><h2>Ready for your server?</h2><div id="checks-results"></div>';document.body.append(checksDialog);checksDialog.querySelector('button').onclick=()=>checksDialog.close();
function wardrobeBudgetText(budget){
 const summary=Object.entries(budget.imported).map(([gender,counts])=>gender+' '+counts.collections+' collections + '+counts.creatureMetadata+' creature metadata').join(' · ');
 const estimate=budget.estimatedSlotsPerGender?' Build 3258 has an estimated '+budget.estimatedSlotsPerGender+' spare slots per gender across the server.':'';
 return 'Imported freemode YMT files · '+summary+'.'+estimate+' The export’s pack report lists the actual files generated by the build.';
}
async function checkPack(){const report=await api('pack-checks',project);$('checks-results').innerHTML=`<p>${report.files} files · ${(report.bytes/1024**2).toFixed(1)} MB · ${report.drawables.length} clothing items</p><h3>Categories</h3><p>${Object.entries(report.categories).map(([name,count])=>esc(name)+': '+count).join(' · ')||'No native clothing yet.'}</p><h3>Clothing metadata budget</h3><p>${esc(wardrobeBudgetText(report.wardrobeBudget))}</p><h3>Needs attention</h3><ul>${[...report.errors,...report.warnings].map(message=>'<li>'+esc(message)+'</li>').join('')||'<li>No issues found by these checks.</li>'}</ul><h3>Clothing sharing the same model</h3><p>${report.duplicateClothing.length} groups, including unassigned items.</p>${report.duplicateClothing.slice(0,20).map(group=>'<p class="helper">'+group.map(item=>esc(item.name)+' ('+(item.gender==='male'?'Male':item.gender==='female'?'Female':'Unassigned')+')').join('<br>')+'</p>').join('')}<h3>Duplicate files</h3><p>${report.duplicates.length} shared-content groups. Shared files stay intact across resources.</p>${report.duplicates.slice(0,20).map(group=>'<p class="helper">'+group.paths.map(esc).join('<br>')+'</p>').join('')}<h3>Resource load order</h3><ol>${report.resources.map(name=>'<li>'+esc(name)+'</li>').join('')||'<li>Loose clothing will be assigned a new collection automatically.</li>'}</ol><p class="helper">Original resource indices and metadata are retained. New collections are numbered by gender, component and source number. Explicit manifest dependencies are loaded first. External dependencies must be installed separately.</p>`;checksDialog.showModal();return report;}
checkButton.onclick=()=>task(checkPack);
const outfitTools=document.createElement('details');outfitTools.id='settings-outfits';outfitTools.className='settings-group';outfitTools.innerHTML='<summary>Saved outfits</summary><div class="settings-content"><select id="outfit-select" class="wide" aria-label="Saved outfits"></select><div class="button-row"><button id="save-outfit">Save outfit</button><button id="wear-outfit">Wear outfit</button></div><button id="outfit-photo" class="wide">Save preview picture</button></div>';$('character-panel').append(outfitTools);
function renderOutfits(){const select=$('outfit-select');if(!select)return;select.replaceChildren(...(project.outfits||[]).map(o=>new Option(o.name,o.id)));}
$('save-outfit').onclick=()=>{
 const items=project.items.filter(item=>item.visible&&(!item.gender||item.gender===project.gender)).map(item=>{
  const variation=activeTextureVariation(item,nativeVariations(item));
  return {id:item.id,variation:variation?.id||null,variationName:variation?.name,texture:item.texture,colour:item.colour,keepEquipped:!!item.keepEquipped};
 });
 const outfit={id:crypto.randomUUID(),name:'Outfit '+((project.outfits?.length||0)+1),gender:project.gender,ped:project.ped,parts:structuredClone(project.bodyParts?.[project.gender]||{}),items};
 (project.outfits||=[]).push(outfit);
 renderOutfits();$('outfit-select').value=outfit.id;changed();toast('Outfit saved locally.');
};
$('wear-outfit').onclick=()=>task(async()=>{
 const outfit=project.outfits?.find(entry=>entry.id===$('outfit-select').value);
 if(!outfit)throw Error('Save an outfit first.');
 project.gender=outfit.gender;project.ped=outfit.ped;
 if(outfit.parts)(project.bodyParts||={})[project.gender]=structuredClone(outfit.parts);
 const entries=new Map(outfit.items.map(entry=>[entry.id,entry]));
 for(const item of project.items){
  const entry=entries.get(item.id);
  item.visible=!!entry;
  if(!entry||typeof entry.keepEquipped==='boolean')item.keepEquipped=!!entry?.keepEquipped;
  if(!entry)continue;
  item.texture=entry.texture||null;item.colour=entry.colour||'#ffffff';
  const variations=nativeVariations(item);
  const named=variations.find(asset=>asset.name===entry.variationName);
  const choice=named||variations.find(asset=>asset.id===entry.variation)||variations[0];
  item.nativeTextureSource=choice?.id||null;
  item.nativeTextureSlot=choice?variations.indexOf(choice):null;
 }
 await rebuild();changed();toast('Saved outfit applied.');
});
$('outfit-photo').onclick=()=>{room.renderer.render(room.scene,room.camera);room.renderer.domElement.toBlob(blob=>download(blob,project.name+'-preview.png'));};

const components=['head','berd','hair','uppr','lowr','hand','feet','teef','accs','task','decl','jbib'];
const componentLabels=Object.fromEntries(components.map((c,i)=>[c,['Head','Mask','Hair','Torso / arms','Pants','Bag','Shoes','Neck accessory','Undershirt','Vest','Decal','Top / jacket'][i]]));
for(const component of components)$('slot-filter').add(new Option(componentLabels[component],'component:'+component));
Object.assign(componentLabels,{p_head:'Hat',p_eyes:'Glasses',p_ears:'Earrings',p_lwrist:'Watch',p_rwrist:'Bracelet'});for(const component of ['p_head','p_eyes','p_ears','p_lwrist','p_rwrist'])$('slot-filter').add(new Option(componentLabels[component],'component:'+component));
function clothingOrigin(item){
 const source=item.sourceResource||'';
 const name=item.sourceName||item.name;
 if(!source.startsWith('edit:')||!item.nativeTarget)return {resource:source,name};
 const target=item.targetResource||'';
 return {resource:target.startsWith('edit:')?'':target,name:item.targetName||name};
}
function sortClothing(){
 project.items.sort((a,b)=>{
  const first=clothingOrigin(a),second=clothingOrigin(b);
  return (a.gender||'').localeCompare(b.gender||'')||components.indexOf(a.component)-components.indexOf(b.component)
   ||(a.order||0)-(b.order||0)||compareNames(first.resource,second.resource)||compareNames(first.name,second.name);
 });
 sortImportedDrawableGroups();
}
function sortImportedDrawableGroups(){
 const groups=new Map();
 project.items.forEach((item,index)=>{
  const slot=exportSlots[item.id];
  if(!slot?.imported)return;
  if(!groups.has(slot.group))groups.set(slot.group,[]);
  groups.get(slot.group).push({item,index,position:slot.position});
 });
 let moved=false;
 for(const entries of groups.values()){
  const ordered=[...entries].sort((a,b)=>a.position-b.position);
  entries.forEach(({item,index},at)=>{
   project.items[index]=ordered[at].item;
   if(item!==ordered[at].item)moved=true;
  });
 }
 return moved;
}
const orderTools=document.createElement('div');orderTools.innerHTML='<div class="divider"></div><h3>New collection order</h3><p class="helper">Move an item before or after others of the same type. Existing resource numbers stay fixed.</p><div class="button-row"><button id="order-earlier">Move earlier</button><button id="order-later">Move later</button></div>';$('export-model').after(orderTools);
function moveClothing(delta){const item=current();if(!item)return;if(item.isResourceItem&&!item.forceNew){toast('This belongs to an existing resource. Duplicate it to add a copy to a new collection.');return;}sortClothing();const siblings=project.items.filter(i=>i.gender===item.gender&&i.component===item.component&&(!i.isResourceItem||i.forceNew)),index=siblings.indexOf(item),target=index+delta;if(target<0||target>=siblings.length)return;[siblings[index],siblings[target]]=[siblings[target],siblings[index]];siblings.forEach((i,n)=>i.order=n);updateOrderedPeers(siblings);sortClothing();renderList();changed();}
$('order-earlier').onclick=()=>moveClothing(-1);$('order-later').onclick=()=>moveClothing(1);
const reserveSlot=document.createElement('button');
reserveSlot.type='button';
reserveSlot.className='wide';
orderTools.append(reserveSlot);
document.addEventListener('clothroom-inspector',()=>{
 const item=current();
 reserveSlot.hidden=!item?.nativeSource||item.isPedBody||isNativePlaceholder(item);
 reserveSlot.disabled=project.buildSettings?.mode==='replace-original';
 reserveSlot.textContent=item?.reserveDrawable?'Restore drawable':'Reserve drawable slot';
});
reserveSlot.onclick=()=>{
 const item=current();
 if(busy||!item?.nativeSource)return;
 document.dispatchEvent(new Event('clothroom-history-checkpoint'));
 item.reserveDrawable=!item.reserveDrawable;
 if(item.reserveDrawable){
  item.visible=false;
  item.keepEquipped=false;
  room.removeItem(item.id);
  selected=null;
  room.select(null,false);
  syncStock();
 }
 changed();
 renderList();
 renderInspector();
 document.dispatchEvent(new Event('clothroom-history-checkpoint'));
};


function looseScope(path){const parts=path.replaceAll('\\','/').split('/').slice(0,-1);while(parts.length&&/^(models?|textures?|stream|ydd|ytd)$/i.test(parts.at(-1)))parts.pop();return 'loose:'+(parts.join('/')||'files');}

setupWorkProgress();setupAmericanEnglish();
setupFeatures({$,getProject:()=>project,getRoom:()=>room,getBusy:()=>busy,api,assetURL,remember,changed,task,rebuild,current,toast,renderList,renderInspector,select,inspectItem,nativeVariations,catalog});

function syncStock(){
 const gender=project.gender||'male';
 const onCharacter=item=>!item.gender||item.gender===gender;
 const custom=project.items.filter(item=>item.visible&&onCharacter(item));
 if(configuration?.owner===project&&configuration.group.visible&&room.items.get(configuration.id)===configuration.group){
  const draft=project.items.find(item=>item.id===configuration.id);
  if(draft?.nativeSource&&!draft.visible&&onCharacter(draft))custom.push({...draft,visible:true});
 }
 const stocks=Object.values(project.stockOutfits?.[gender]||{});
 for(const item of stocks){
  const visible=!custom.some(piece=>piece.component===item.component);
  const group=room.items.get(item.id);
  if(group)group.visible=visible;
  item.visible=visible;
 }
 room.syncBaseOutfit([...custom,...stocks]);
}
const missingVariationColors=new WeakMap();
function problemVariations(item){
 const missing=missingVariationColors.get(project);
 return missing?.size?nativeVariations(item).filter(asset=>missing.has(asset.id)):[];
}
function markVariationMissingColor(asset){
 let missing=missingVariationColors.get(project);
 if(!missing){missing=new Set();missingVariationColors.set(project,missing);}
 if(missing.has(asset.id))return;
 missing.add(asset.id);
 document.dispatchEvent(new Event('clothroom-issues'));
}
function itemIssues(item){
 return clothingIssues(item,project,componentLabels,nativeVariations,problemVariations);
}
function hasImportIssueScope(){
 return issueImportScope?.project===project&&$('slot-filter').value==='issues';
}
function showClothingIssues(ids){
 issueImportScope=ids?.length?{project,ids:new Set(ids)}:null;
 $('search').value='';
 $('gender-filter').value='all';
 $('slot-filter').value='issues';
 renderList(true);
 $('slot-filter').focus();
}
function clearImportIssueScope(){
 issueImportScope=null;
 renderList(true);
 $('slot-filter').focus();
}
function markMissingColor(item,active){
 if(active&&!item?.texture){markVariationMissingColor(active);return;}
 if(!item?.nativeSource||item.missingColorTexture===item.nativeSource||nativeVariations(item).length||item.texture)return;
 item.missingColorTexture=item.nativeSource;
 document.dispatchEvent(new Event('clothroom-issues'));
}
let issueFilterTimer;
document.addEventListener('clothroom-issues',()=>{
 if($('slot-filter').value!=='issues'||issueFilterTimer)return;
 issueFilterTimer=setTimeout(()=>{
  issueFilterTimer=null;
  if($('slot-filter').value==='issues')renderList(true);
 },150);
});
const advancedContext={$,tab,catalog,normalizeImportedTexture,inspectItem,importFolder,itemIssues,problemVariations,showClothingIssues,hasImportIssueScope,clearImportIssueScope,markVariationMissingColor,exportClothingFiles,
 replaceProblemVariation:(item,asset=problemVariations(item)[0])=>{if(asset)replaceVariation(item.id,asset);},getBusy:()=>busy,getProject:()=>project,setProject:value=>{project=value;},getRoom:()=>room,api,task,newItem,modelInfo,remember,changed,rebuild,current,toast,renderList,renderInspector,select,choose,upload,download,save,wear,unequip,unequipAll,addImportedModels,nativeVariations,seedSelectedTextureSlot,showManualTextureSlot:item=>!canSeedTextureSlot(item)||automaticSlots.get(item)==='finished'};
const {removeVariation,replaceVariation}=setupAdvanced(advancedContext);setupMaterials(advancedContext);const workspaceHistory=setupWorkspace({...advancedContext,configurationHistory});setupTextureStudio(advancedContext);setupModelStudio(advancedContext);setupMetadata(advancedContext);setupOutfits(advancedContext);setupWorkflows({...advancedContext,importFolder,toggleEquip,configureRig,chooseGloveBodyStyle});setupClothPhysics(advancedContext);tattooCard=setupTattoos(advancedContext);setupPedProjects(advancedContext);setupFacialOverlays(advancedContext);

const getTextureSwatch=setupWorkflowImprovements({...advancedContext,removeVariation,replaceVariation,renderVariations,renderTexture,exportProject,exportChecks});
setupCatalogLayout(advancedContext);setupMotionCards(advancedContext);setupAnimationLibrary(advancedContext);setupPolish(advancedContext);setupExperience({...advancedContext,importFolder});

setupFirstRun({...advancedContext,importFolder,toggleEquip});
const startClothingDesign=setupClothingDesign({...advancedContext,toggleEquip});
const hasModelTextureSelection=setupModelTextures({...advancedContext,repositionDesign:startClothingDesign.reposition});
setupItemIssues(advancedContext);
$('item-drawable').onchange=event=>setDrawableNumber(event.currentTarget.valueAsNumber);
$('drawable-earlier').onclick=()=>setDrawableNumber(neighboringDrawable(exportSlots[current()?.id],-1));
$('drawable-later').onclick=()=>setDrawableNumber(neighboringDrawable(exportSlots[current()?.id],1));

setupReliability(advancedContext);
layoutAdvancedImportActions($);

setupCategoryCounts(advancedContext);
setupInterfaceZoom();
