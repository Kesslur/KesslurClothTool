import {setupImportIssues} from './clothing_issues.js';
import {nativePedMatcher} from './native_ped_import.js';
import {linkComparisonCameras} from './comparison_camera.js';
import {progressUI} from './work_progress.js';
import * as T from 'three';
import {DressingRoom} from './scene.js';
export function setupImportReview(c,labels){
 const {$,getProject,setProject,getRoom,api,task,nativeVariations,changed,rebuild,renderList,toast}=c;
 const review=document.createElement('dialog');review.id='import-review';review.className='studio-dialog';review.innerHTML='<button class="dialog-close" aria-label="Close import review">×</button><span class="eyebrow">IMPORT REVIEW</span><h2>Import complete</h2><p id="import-summary"></p><div id="import-attention"><div id="review-item-header"><b id="review-item-name"></b><span id="review-counter"></span></div><p id="review-suggestion" class="helper"></p><div class="review-comparison"><section><h3>Male fit</h3><div class="review-viewport" id="review-male"><div class="review-loading" id="review-loading-male" role="status"><span class="startup-spinner"></span><strong>Loading male preview…</strong></div></div></section><section><h3>Female fit</h3><div class="review-viewport" id="review-female"><div class="review-loading" id="review-loading-female" role="status"><span class="startup-spinner"></span><strong>Loading female preview…</strong></div></div></section></div><div class="review-choice-row"><button id="review-choose-male">Use Male</button><button id="review-choose-both">Use Both</button><button id="review-choose-female">Use Female</button></div><p id="review-preview-status" role="status"></p><label class="field">Clothing category<select id="review-category"></select></label><div class="button-row"><button id="review-prev">Previous item</button><button id="review-next">Next item</button></div></div><div class="button-row review-footer"><button id="import-undo">Undo this import</button><button id="import-add-all">Just Add All</button><button id="import-review-done" class="primary">Done</button></div>';const scroll=document.createElement('div');
 scroll.className='import-review-scroll';
 for(const child of [...review.children])if(!child.matches('.dialog-close,.review-footer'))scroll.append(child);
 review.querySelector('.review-footer').before(scroll);
 document.body.append(review);
 let pending=[],fileCount=0,duplicates=0,before=null,issues=[],index=0,ticket=0,views=null,viewPromise=null,report=null,queue=Promise.resolve();
 function loading(value){for(const gender of ['male','female']){const overlay=$('review-loading-'+gender);overlay.hidden=!value;if(value)progressUI(overlay,'Loading '+gender+' preview',0,2);}for(const key of ['male','both','female'])$('review-choose-'+key).disabled=value;}
 const close=()=>review.close();review.querySelector('.dialog-close').onclick=close;$('import-review-done').onclick=close;
 document.addEventListener('clothroom-import-start',event=>{report=null;pending=[];fileCount=0;duplicates=0;before=event.detail;});
 document.addEventListener('clothroom-imported',event=>{pending.push(...event.detail.ids);fileCount+=event.detail.files;duplicates+=event.detail.duplicates||0;});
 function importedItems(){
  const ids=new Set(pending);
  return getProject().items.filter(item=>ids.has(item.id));
 }
 const needsFitReview=item=>item.sourceGame!=='gta6'&&(!item.gender||!labels[item.component]);
 function summary(){const items=importedItems();review.querySelector('h2').textContent=items.length?'Import complete':duplicates?'No new clothing added.':'No clothing models imported.';$('import-add-all').disabled=!items.some(needsFitReview);$('import-add-all').title=$('import-add-all').disabled?'No pieces need GTA V fit review.':'';const male=items.filter(i=>i.gender==='male').length,female=items.filter(i=>i.gender==='female').length;$('import-summary').textContent=`${items.length} new pieces · ${male} male · ${female} female · ${items.length-male-female} unassigned · ${duplicates} duplicates skipped · ${fileCount} files.`;}
 function disposeViews(pair){
  for(const view of Object.values(pair||{})){
   view.renderer.setAnimationLoop(null);
   view.renderer.domElement.remove();
   view.observer.disconnect();
   view.controls.dispose();
   view.dispose(view.scene);
   view.reflections?.dispose();
   view.studioBackdrop?.dispose();
   view.renderer.dispose();
  }
 }
 async function getViews(){if(views)return views;if(viewPromise)return viewPromise;viewPromise=(async()=>{const defaults=await api('appearance-defaults'),result={};try{for(const gender of ['male','female']){const view=new DressingRoom($('review-'+gender),()=>{},{deferEnvironment:true});view.renderer.setAnimationLoop(null);result[gender]=view;view.nativePreview=(a,item,records)=>api('native-preview',{id:a.id,component:item?.component,name:a.name,resource:a.resourceName||null,gender,assets:records.filter(x=>(x.resourceName||null)===(a.resourceName||null)),variation:item?.nativeTextureSource||null,lod:'High',cloth:item?.clothSource||null});const body=await api('body-character',{gender,parts:defaults[gender]});await view.loadCharacter(body,[body]);view.setBodyPose({});view.dark(true);view.renderer.setAnimationLoop(()=>{if(review.open)view.tick();});}linkComparisonCameras(Object.values(result),()=>review.open);views=result;return result;}catch(error){disposeViews(result);throw error;}})();try{return await viewPromise;}finally{viewPromise=null;}}
 async function render(item,at){$('review-preview-status').textContent='Loading both body comparisons…';try{const pair=await getViews();if(at!==ticket)return;for(const gender of ['male','female'])progressUI($('review-loading-'+gender),'Body ready; loading clothing',1,2);await Promise.all(['male','female'].map(async gender=>{const view=pair[gender];for(const id of [...view.items.keys()])view.removeItem(id);const candidate={...item,gender,visible:true,bound:!!item.nativeSource};await view.addItem(candidate,getProject().assets);if(at!==ticket)return;view.syncBaseOutfit([candidate]);view.groundCharacter();const box=view.itemBounds(candidate.id),center=box.getCenter(new T.Vector3()),size=box.getSize(new T.Vector3()),distance=Math.max(.65,Math.max(size.x,size.y)*2.2);view.controls.target.set(0,center.y,0);view.camera.position.set(0,center.y+.05,-distance);view.controls.update();view.frameDirty=true;view.renderer.render(view.scene,view.camera);}));if(at===ticket){loading(false);}if(at===ticket)$('review-preview-status').textContent=item.nativeSource&&!labels[item.component]?'Choose the GTA category to preview the correct attachment.':'Drag either preview to inspect the fit.';}catch(error){if(at===ticket){for(const gender of ['male','female'])progressUI($('review-loading-'+gender),'Preview unavailable',0,1);for(const key of ['male','both','female'])$('review-choose-'+key).disabled=false;$('review-preview-status').textContent='Could not render this piece: '+error.message;}}}
 function show(){summary();refreshDiagnostics();const item=issues[index];$('import-attention').hidden=!item;if(!item)return;const at=++ticket;loading(true);$('review-preview-status').textContent='Loading both body comparisons…';$('review-item-name').textContent=item.name;$('review-counter').textContent=`Item ${index+1} of ${issues.length}`;$('review-category').replaceChildren(new Option('Choose category',''),...Object.entries(labels).map(([value,label])=>new Option(label,value)));$('review-category').value=item.component||'';$('review-prev').disabled=index===0;$('review-next').disabled=index===issues.length-1;$('review-suggestion').textContent=item.gender?'Selected: '+item.gender:'Choose the better fit, or use Just Add All for automatic gender suggestions.';queue=queue.catch(()=>{}).then(()=>at===ticket?render(item,at):null);if(!item.gender)api('import-gender',{item,fallback:getProject().gender||'male'}).then(result=>{if(at===ticket)$('review-suggestion').textContent='Suggested: '+result.gender+' ('+result.confidence+' confidence). '+result.reason;}).catch(()=>{});}
 function choose(gender){const item=issues[index];if(!item)return;api('import-decisions',{id:item.nativeSource||item.model,gender,component:item.component||null}).catch(error=>toast('Could not remember this choice: '+error.message));const project=getProject(),copies=project.items.filter(i=>i.bothCopyOf===item.id);if(gender==='both'){item.gender='male';item.genderConfirmed=true;item.forceNew=true;let copy=copies.find(i=>i.gender==='female');if(!copy){copy=structuredClone(item);copy.id=crypto.randomUUID();copy.gender='female';copy.bothCopyOf=item.id;copy.keepEquipped=false;copy.visible=false;delete copy.thumbnail;delete copy.thumbnailKey;delete copy.thumbnailError;project.items.push(copy);pending.push(copy.id);}copy.genderConfirmed=true;}else{item.gender=gender;item.genderConfirmed=true;project.items=project.items.filter(i=>i.bothCopyOf!==item.id);pending=pending.filter(id=>!copies.some(i=>i.id===id));}changed();renderList();if(index<issues.length-1){index++;show();}else{summary();review.close();toast('Review complete. Your clothing is ready.');}}
 for(const gender of ['male','both','female'])$('review-choose-'+gender).onclick=()=>choose(gender);
 $('review-prev').onclick=()=>{index=Math.max(0,index-1);show();};$('review-next').onclick=()=>{index=Math.min(issues.length-1,index+1);show();};$('review-category').onchange=()=>{const item=issues[index];item.component=$('review-category').value||null;item.componentOverride=!!item.component;item.slot={jbib:'tops',uppr:'tops',lowr:'legs',feet:'feet'}[item.component]||'accessories';api('import-decisions',{id:item.nativeSource||item.model,gender:item.genderConfirmed?item.gender:null,component:item.component||null}).catch(error=>toast(error.message));changed();renderList();show();};
 $('import-add-all').onclick=async()=>{
  const button=$('import-add-all');
  button.disabled=true;
  ticket++;
  try{
   const items=importedItems().filter(item=>item.sourceGame!=='gta6');
   const unassigned=items.filter(item=>!item.gender);
   const fallback=getProject().gender||'male';
   for(const [at,item]of unassigned.entries()){
    $('review-preview-status').textContent=`Assigning clothing ${at+1} of ${unassigned.length}…`;
    let result;
    try{result=await api('import-gender',{item,fallback});}
    catch{result={gender:fallback,confidence:'low'};}
    item.gender=result.gender;
    item.genderConfirmed=false;
    item.genderSuggestion=result;
   }
   for(const item of items)if(!item.nativeSource&&!labels[item.component])item.component={tops:'jbib',legs:'lowr',feet:'feet'}[item.slot]||'accs';
   changed();renderList();review.close();const needsCategory=items.filter(item=>item.nativeSource&&!labels[item.component]).length;
   toast(needsCategory?needsCategory+' imported pieces still need a GTA category.':'All pieces added with the best available gender suggestion.');
  }finally{summary();}
 };
 const characterLink=document.createElement('button');
 characterLink.type='button';
 characterLink.textContent='Open imported characters';
 characterLink.hidden=true;
 $('import-summary').after(characterLink);
 characterLink.onclick=()=>{
  review.close();
  c.tab('character');
  const settings=$('ped-project-settings');
  for(let parent=settings;parent;parent=parent.parentElement)if(parent.tagName==='DETAILS')parent.open=true;
  settings.scrollIntoView({block:'nearest'});
 };
 const diagnostics=document.createElement('section');
 diagnostics.className='import-issues';
 diagnostics.hidden=true;
 scroll.append(diagnostics);
 const drawDiagnostics=setupImportIssues(c,diagnostics,close);
 function refreshDiagnostics(){if(review.open)drawDiagnostics(importedItems(),report);}
 for(const event of ['clothroom-issues','clothroom-changed'])document.addEventListener(event,refreshDiagnostics);
 document.addEventListener('clothroom-import-report',event=>{
  report=event.detail;
  if(!report.success||!fileCount&&!report.skipped.length&&!report.failures.length)return;
  const items=importedItems();
  issues=items.filter(needsFitReview);
  index=0;
  for(const section of diagnostics.querySelectorAll('details[open]'))section.open=false;
  review.showModal();
  show();
  scroll.scrollTop=0;
  const assets=getProject().assets;
  const oldAssets=new Set((before?.assets||[]).map(asset=>asset.id));
  const isPed=nativePedMatcher(assets);
  characterLink.hidden=!assets.some(asset=>!oldAssets.has(asset.id)&&isPed(asset));
  if(!items.length&&!characterLink.hidden)review.querySelector('h2').textContent='Character files imported.';
 });
 $('import-undo').onclick=()=>task(async()=>{if(!before)return;setProject(structuredClone(before));await rebuild();changed();review.close();toast('Import undone. Original files remain untouched.');});
 review.addEventListener('close',()=>{ticket++;const pending=queue;pending.finally(()=>{if(review.open)return;disposeViews(views);views=null;});});
}
