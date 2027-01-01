import {findPreviewAsset,previewCompanions} from './preview_companions.js';
import {hashThumbnailAppearance,thumbnailAppearance,thumbnailItem,THUMBNAIL_VERSION} from './thumbnail_key.js';
import {progressUI} from './work_progress.js';
import {saveThumbnail,withThumbnailDeadline,thumbnailRetryMarkup} from './thumbnail.js';
// GTA V Legacy barberHairColors order, sampled at column 48 of mp_hair_tint.
const hairColours=[
 '#1c1f21','#272a2c','#312e2c','#35261c','#4b321f','#5c3b24','#6d4c35','#6b503b',
 '#765c45','#7f684e','#99815d','#a79369','#af9c70','#bba063','#d6b97b','#dac38e',
 '#9f7f59','#845039','#682b1f','#61120c','#640f0a','#7c140f','#a02e19','#b64b28',
 '#a2502f','#aa4e2b','#626262','#808080','#aaaaaa','#c5c5c5','#463955','#5a3f6b',
 '#763c76','#eb4b93','#f299bc','#04959e','#025f86','#023974','#3fa16a','#217c61',
 '#185c55','#dcb857','#1f1814','#291f19','#2e221b','#37291e','#2e2218','#231b15',
];

export function setupFeatures({$,getProject,getRoom,getBusy,api,assetURL,remember,changed,task,rebuild,current,toast,renderList,renderInspector,select,inspectItem,nativeVariations,catalog}){
 const gender=document.createElement('select');gender.id='gender-filter';gender.className='wide';gender.setAttribute('aria-label','Filter clothing by gender');gender.innerHTML='<option value="all" data-label="Male &amp; female">Male &amp; female (0)</option><option value="male" data-label="Male">Male (0)</option><option value="female" data-label="Female">Female (0)</option><option value="custom" data-label="Unassigned / custom">Unassigned / custom (0)</option>';$('search').after(gender);gender.onchange=renderList;
 const itemGender=document.createElement('label');itemGender.className='field';itemGender.innerHTML='Fits character<select id="item-gender"><option value="male">Male</option><option value="female">Female</option><option value="custom">Unassigned / custom</option></select>';$('item-name').closest('label').after(itemGender);
 $('item-gender').onchange=()=>task(async()=>{const item=current();if(!item)return;item.gender=$('item-gender').value==='custom'?null:$('item-gender').value;if(item.gender&&!getProject().ped)getProject().gender=item.gender;await rebuild();select(item.id);changed();});

 const primary=[['uppr','Arms & torso'],['lowr','Legs'],['feet','Feet'],['head','Face'],['hair','Hair']],extra=[['jbib','Tops & jackets'],['berd','Masks'],['hand','Bags'],['teef','Neck accessories'],['accs','Undershirts'],['task','Vests & equipment'],['decl','Decals'],['p_head','Hats'],['p_eyes','Glasses'],['p_ears','Earrings'],['p_lwrist','Watches'],['p_rwrist','Bracelets']],components=[...primary,...extra].map(([key])=>key);
 const body=document.createElement('div');body.id='body-controls';body.innerHTML='<div class="divider"></div><h3>Body & clothing fit</h3><p class="helper" id="body-help">Body settings are saved separately for male and female.</p>'+primary.map(([c,label])=>`<label class="field">${label}<select id="body-${c}" aria-label="${label} variant"><option>Loading variants…</option></select></label>`).join('')+'<div id="hair-colour"><div id="hair-colour-status" aria-live="polite">Hair colour</div><div id="hair-swatches" role="group" aria-label="GTA hair colours"></div></div><label class="check"><input type="checkbox" id="body-hide-top"> Hide the default base top</label>'+extra.map(([c,label])=>`<label class="field">${label}<select id="body-${c}" aria-label="${label} variant"><option>Loading variants…</option></select></label>`).join('')+'<h3>Fit-check pose</h3><p class="helper">Arms rest 45° down by default. Positive angles lower the arms; adjust either side or bend the elbows to inspect seams. Movement buttons still play the original clips.</p>'+[['leftArm','Left arm',-80,80],['rightArm','Right arm',-80,80],['elbows','Elbow bend',0,120]].map(([key,label,min,max])=>`<label class="slider-field">${label}<input id="pose-${key}" type="range" min="${min}" max="${max}" value="0" step="1"><output id="pose-${key}-value">0°</output></label>`).join('')+'<button class="wide" id="body-reset">Reset this body & pose</button><div id="preview-lighting" class="segmented" role="group" aria-label="Preview lighting"><button type="button" data-lighting="warm" title="Warm wardrobe" class="selected" aria-pressed="true">Warm</button><button type="button" data-lighting="neutral" title="Neutral clothing inspection" aria-pressed="false">Neutral</button><button type="button" data-lighting="daylight" title="GTA Legacy · clear morning (10 AM)" aria-pressed="false">Daylight</button></div>';
 document.querySelector('.library-ped-switch').after(body);
 const catalogs=new Map(),catalogOptions=new Map();let bodyRequest=0,ready=false,shownCatalog=null;
 async function renderBody(){
  const project=getProject(),character=project.gender||'male',request=++bodyRequest,parts=project.bodyParts?.[character]||{},custom=!!project.ped;
  for(const button of document.querySelectorAll('[data-gender]')){
   const active=button.dataset.gender===character&&!custom;
   button.classList.toggle('selected',active);
   button.setAttribute('aria-pressed',String(active));
  }
  syncHairSwatches();syncPreviewLighting();$('body-hide-top').checked=parts.jbib===-1;
  for(const key of ['leftArm','rightArm','elbows']){const value=project.bodyPose?.[character]?.[key]??(key==='elbows'?0:45);$('pose-'+key).value=value;$('pose-'+key+'-value').textContent=value+'°';}
  const controls=$('character-panel').querySelectorAll(':is(#body-controls,#character-body-basic) :is(input,select,button)');
  controls.forEach(e=>{if(!e.closest('#hair-colour, .character-appearance-overlays'))e.disabled=true;});
  if(custom){$('body-help').textContent='Use a default male or female character to select GTA body parts.';return;}
  $('body-help').textContent='Body settings are saved separately for male and female.';
  try{
   if(!ready)return;
   if(!catalogs.has(character)){
    const pending=api('body-options/'+character+'?startup=1');
    catalogs.set(character,pending);
    pending.catch(()=>{if(catalogs.get(character)===pending)catalogs.delete(character);});
   }
   let catalog=await catalogs.get(character);
   const chosen=component=>component.startsWith('p_')?(project.bodyProps?.[character]?.[component]??-1):(parts[component]??-1);
   const missing=components.filter(component=>{
    const value=chosen(component);
    return value!==-1&&!catalog[component]?.some(option=>option.value===value)
     &&!(shownCatalog===character&&[...($('body-'+component)?.options||[])].some(option=>option.value===String(value)));
   });
   if(missing.length){
    const updates=await Promise.all(missing.map(async component=>[component,(await api('wardrobe-options/'+character+'/'+component))[component]]));
    if(request!==bodyRequest)return;
    catalog={...catalog,...Object.fromEntries(updates)};
    catalogs.set(character,Promise.resolve(catalog));
    catalogOptions.delete(character);
    shownCatalog=null;
   }
   if(request!==bodyRequest)return;
   if(!catalogOptions.has(character)){
    catalogOptions.set(character,Object.fromEntries(Object.entries(catalog).map(([component,indices])=>{
     const options=indices.map(option=>new Option(option.label,option.value));
     if(component!=='head')options.unshift(new Option('Hide this body part',-1));
     return [component,options];
    })));
   }
   for(const [component,options]of Object.entries(catalogOptions.get(character))){
    const control=$('body-'+component);if(!control)continue;
    if(shownCatalog!==character)control.replaceChildren(...options);
    control.value=component.startsWith('p_')?(project.bodyProps?.[character]?.[component]??-1):(parts[component]??0);
   }
   shownCatalog=character;
   controls.forEach(e=>{if(!e.matches('.wardrobe-trigger, .wardrobe-body-actions > button, .character-appearance-overlays button'))e.disabled=false;});
   for(const component of components)$('body-'+component)?.dispatchEvent(new Event('wardrobe-refresh'));
  }catch(error){toast('Body variants: '+error.message);}
 }
 document.addEventListener('clothroom-ready',()=>{ready=true;setTimeout(renderBody,0);},{once:true});
 document.addEventListener('clothroom-character',renderBody);
 for(const component of components.filter(key=>$('body-'+key)))$('body-'+component).onchange=()=>task(async()=>{const project=getProject(),character=project.gender||'male';project.bodyParts||={};project.bodyParts[character]||={};const raw=$('body-'+component).value,value=raw.startsWith('stock:')?raw:Number(raw);if(component.startsWith('p_')){(project.bodyProps||={})[character]||={};project.bodyProps[character][component]=value;(project.stockOutfits||={})[character]||={};if(value===-1)delete project.stockOutfits[character][component];else{const catalog=await api('wardrobe-options/'+character+'/'+component),entry=catalog[component].find(o=>String(o.value)===String(value)),result=await api('stock-extract',{id:entry.id});result.assets.forEach(remember);const a=result.model;project.stockOutfits[character][component]={id:'stock_'+character+'_'+component,name:entry.label,model:a.id,nativeSource:a.id,sourceName:a.name,sourceResource:a.resourceName,component,slot:'accessories',gender:character,stockEntry:entry.id,visible:true,colour:'#ffffff',bound:true,fit:{position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]},nativeTextureSource:result.textures[0]?.id||null};}}else{
   const previous=project.bodyParts[character][component]??0;
   if(value===-1&&previous!==-1&&['uppr','jbib','lowr','feet'].includes(component)){
    ((project.hiddenBodyVariants||={})[character]||={})[component]=previous;
   }
   project.bodyParts[character][component]=value;if(project.stockOutfits?.[character])delete project.stockOutfits[character][component];}await rebuild(null,undefined,{preservePreview:true});changed();});
 $('body-hide-top').onchange=()=>task(async()=>{
  const project=getProject(),character=project.gender||'male',checkbox=$('body-hide-top');
  const parts=((project.bodyParts||={})[character]||={}),previous=parts.jbib;
  const hidden=((project.hiddenBodyVariants||={})[character]||={});
  const oldHidden=hidden.jbib,stock=project.stockOutfits?.[character],oldStock=stock?.jbib;
  try{
   if(checkbox.checked){
    if(previous!==-1&&previous!==undefined)hidden.jbib=previous;
    parts.jbib=-1;
   }else{
    const preferred=hidden.jbib??(await api('appearance-defaults'))[character].jbib;
    parts.jbib=preferred===-1?0:preferred;
   }
   if(stock)delete stock.jbib;
   await rebuild(null,undefined,{preservePreview:true});
   changed();
  }catch(error){
   parts.jbib=previous;
   if(oldHidden===undefined)delete hidden.jbib;else hidden.jbib=oldHidden;
   if(oldStock)stock.jbib=oldStock;
   checkbox.checked=previous===-1;
   throw error;
  }
 });
 for(const key of ['leftArm','rightArm','elbows'])$('pose-'+key).oninput=()=>{const project=getProject(),character=project.gender||'male';project.bodyPose||={};project.bodyPose[character]||={};project.bodyPose[character][key]=Number($('pose-'+key).value);$('pose-'+key+'-value').textContent=$('pose-'+key).value+'°';getRoom().setBodyPose(project.bodyPose[character]);$('clip-select').value='';document.querySelectorAll('[data-motion]').forEach(b=>b.classList.toggle('selected',b.dataset.motion==='arms'));changed();};
 $('body-reset').onclick=()=>task(async()=>{const project=getProject(),character=project.gender||'male';if(project.bodyParts)delete project.bodyParts[character];if(project.hiddenBodyVariants)delete project.hiddenBodyVariants[character];if(project.bodyPose)delete project.bodyPose[character];if(project.bodyProps)delete project.bodyProps[character];if(project.stockOutfits)delete project.stockOutfits[character];await rebuild();changed();});
 const swatches=hairColours.map((colour,index)=>{
  const button=document.createElement('button');
  button.type='button';
  button.style.setProperty('--hair-swatch',colour);
  button.title='Colour '+(index+1)+' of '+hairColours.length;
  button.setAttribute('aria-label',button.title);
  button.onclick=()=>{
   const project=getProject();
   if(project.ped)return;
   (project.hairColours||={})[project.gender||'male']=colour;
   getRoom().setHairColour(colour);
   syncHairSwatches();
   changed();
   document.dispatchEvent(new Event('clothroom-hair-colour'));
  };
  return button;
 });
 $('hair-swatches').append(...swatches);
 function syncHairSwatches(){
  const project=getProject(),colour=project.hairColours?.[project.gender||'male'];
  const selected=colour?hairColours.indexOf(colour.toLowerCase()):-1;
  $('hair-colour-status').textContent=selected>=0?'Hair colour '+(selected+1)+' of '+hairColours.length:colour?'Hair colour · Saved custom colour':'Hair colour';
  swatches.forEach((button,index)=>{
   button.disabled=!!project.ped;
   button.setAttribute('aria-pressed',String(selected===index));
  });
 }
 let watchedDaylight;
 function syncPreviewLighting(){
  const room=getRoom(),mode=room?.lightingMode||getProject().previewLighting||'warm';
  const pending=room?.daylightPending;
  for(const button of $('preview-lighting').querySelectorAll('[data-lighting]')){
   const active=button.dataset.lighting===mode;
   button.classList.toggle('selected',active);
   button.setAttribute('aria-pressed',String(active));
   button.setAttribute('aria-busy',String(active&&mode==='daylight'&&!!pending));
  }
  if(pending&&pending!==watchedDaylight){
   watchedDaylight=pending;
   pending.then(syncPreviewLighting,syncPreviewLighting);
  }
 }
 document.addEventListener('clothroom-lighting-ui',syncPreviewLighting);
 $('preview-lighting').onclick=event=>{
  const button=event.target.closest('[data-lighting]');
  if(!button||!getRoom())return;
  getRoom().setLighting(button.dataset.lighting);
  syncPreviewLighting();
  document.dispatchEvent(new Event('clothroom-preferences'));
 };

 // Reserve native decode capacity for Equip and use the remaining workers for idle previews.
 const idleWorkers=Math.max(1,Math.min(4,Math.ceil((navigator.hardwareConcurrency||4)/3)-1));
 let timer,idleTimer,selectionTimer,selectionController,warmingItem,equipItem,running=false,requested=false;const failed=new Map(),force=new Set(),active=new Map();
 const canonical=item=>thumbnailItem(item,nativeVariations(item));
 const modelsBadge=$('item-count');
 modelsBadge.title='Models in the clothing library';
 const thumbnailBadge=document.createElement('button');
 thumbnailBadge.type='button';
 thumbnailBadge.id='thumbnail-count';
 thumbnailBadge.title='Thumbnails left to generate in the clothing library';
 modelsBadge.after(thumbnailBadge);
 const remainingThumbnails=new Set(),unavailableThumbnails=new Set(),failedAppearances=new WeakMap();
 const thumbnailIssues=document.createElement('dialog');
 thumbnailIssues.className='studio-dialog';
 thumbnailIssues.setAttribute('aria-labelledby','thumbnail-issues-title');
 thumbnailIssues.innerHTML='<button type="button" class="dialog-close" aria-label="Close">×</button><h2 id="thumbnail-issues-title">Unavailable previews</h2><div class="thumbnail-issues-list"></div>';
 document.body.append(thumbnailIssues);
 thumbnailIssues.querySelector('.dialog-close').onclick=()=>thumbnailIssues.close();
 function showThumbnailIssues(items){
  const list=thumbnailIssues.querySelector('.thumbnail-issues-list');
  list.replaceChildren();
  if(!items.length){list.textContent='No previews are unavailable.';return;}
  for(const item of items){
   const row=document.createElement('div');row.className='thumbnail-issue';
   const model=document.createElement('button');model.type='button';model.textContent=item.name;
   model.onclick=()=>{thumbnailIssues.close();inspectItem(item.id);};
   const reason=document.createElement('span');reason.className='helper';reason.textContent=item.thumbnailError||'Preview unavailable';
   const retry=document.createElement('button');retry.type='button';retry.textContent='↻ Retry';
   retry.setAttribute('aria-label','Retry preview for '+item.name);
   retry.onclick=()=>retryThumbnails([item]);
   row.append(model,reason,retry);list.append(row);
  }
 }
 function retryThumbnails(items){
  if(!items.length)return;
  for(const item of items){
   active.get(item.id)?.abort();
   failed.delete(item.id);
   failedAppearances.delete(item);
   delete item.thumbnailError;
   force.add(item.id);
  }
  renderList(true);
  recountThumbnails();
  document.dispatchEvent(new Event('clothroom-issues'));
  schedule();
 }
 function updateThumbnailCount(){
  thumbnailBadge.textContent=(remainingThumbnails.size+unavailableThumbnails.size).toLocaleString('en-US');
  thumbnailBadge.classList.toggle('complete',remainingThumbnails.size===0&&!unavailableThumbnails.size);
  const description=remainingThumbnails.size+' thumbnails left to generate'+(unavailableThumbnails.size?' · '+unavailableThumbnails.size+' unavailable':'');
  thumbnailBadge.setAttribute('aria-label',description);
  const failedItems=getProject().items.filter(item=>unavailableThumbnails.has(item.id));
  thumbnailBadge.disabled=!failedItems.length&&!remainingThumbnails.size;
  thumbnailBadge.title=failedItems.length
   ?[description,'Click to show unavailable previews',...failedItems.map(item=>item.name+(item.thumbnailError?' — '+item.thumbnailError:''))].join('\n')
   :description+(remainingThumbnails.size?' · Click to retry pending previews':'');
  if(thumbnailIssues.open)showThumbnailIssues(failedItems);
  document.dispatchEvent(new CustomEvent('clothroom-thumbnail-queue',{detail:remainingThumbnails.size}));
 }
 function recountThumbnails(){
  remainingThumbnails.clear();
  unavailableThumbnails.clear();
  const hairColour=getRoom()?.hairColour;
  for(const item of getProject().items){
   if(!item.model||item.reserveDrawable)continue;
   if(!force.has(item.id)&&(item.thumbnailKey&&item.thumbnail||failed.has(item.id))){
    const appearance=thumbnailAppearance(canonical(item),hairColour);
    if(item.thumbnailKey&&item.thumbnail&&item.thumbnailAppearance===appearance)continue;
    if(failedAppearances.get(item)===appearance){unavailableThumbnails.add(item.id);continue;}
   }
   remainingThumbnails.add(item.id);
  }
  updateThumbnailCount();
 }
 function thumbnailFinished(id,unavailable=false){
  const wasUnavailable=unavailableThumbnails.has(id);
  if(unavailable)unavailableThumbnails.add(id);
  else unavailableThumbnails.delete(id);
  if(remainingThumbnails.delete(id)||unavailable!==wasUnavailable)updateThumbnailCount();
 }
 for(const event of ['clothroom-ready','clothroom-library','clothroom-changed'])document.addEventListener(event,event=>{if(!event.detail?.outfitOnly)recountThumbnails();});
 thumbnailBadge.onclick=()=>{
  const items=getProject().items;
  const failures=items.filter(item=>unavailableThumbnails.has(item.id));
  if(failures.length){showThumbnailIssues(failures);thumbnailIssues.showModal();return;}
  retryThumbnails(items.filter(item=>remainingThumbnails.has(item.id)));
 };
 document.addEventListener('clothroom-retry-preview',event=>{
  const item=getProject().items.find(model=>model.id===event.detail);
  if(item)retryThumbnails([item]);
 });
 $('item-list').addEventListener('click',event=>{
  const button=event.target.closest('.thumbnail-retry');
  if(!button)return;
  const item=getProject().items.find(model=>model.id===button.closest('[data-item]')?.dataset.item);
  if(item)retryThumbnails([item]);
 });
 updateThumbnailCount();
 const stamps=new WeakMap();
 function stamp(item){
  const appearance=thumbnailAppearance(canonical(item),getRoom()?.hairColour);
  if(item.thumbnailAppearance===appearance&&/^[a-f0-9]{64}$/.test(item.thumbnailKey||''))return Promise.resolve(item.thumbnailKey);
  const previous=stamps.get(item);
  if(previous?.appearance===appearance)return previous.key;
  const key=hashThumbnailAppearance(appearance);
  stamps.set(item,{appearance,key});
  return key;
 }
 function rows(){const bounds=$('item-list').getBoundingClientRect();return [...document.querySelectorAll('#item-list [data-item]:not([data-native-placeholder])')].map(row=>({id:row.dataset.item,rect:row.getBoundingClientRect()})).filter(row=>row.rect.bottom>=bounds.top);}
 function visible(){const bottom=$('item-list').getBoundingClientRect().bottom;return rows().filter(row=>row.rect.top<=bottom).map(row=>row.id);}
 function nextRow(){const bottom=$('item-list').getBoundingClientRect().bottom,below=rows().filter(row=>row.rect.top>bottom);if(!below.length)return [];const top=Math.min(...below.map(row=>row.rect.top));return below.filter(row=>Math.abs(row.rect.top-top)<2).map(row=>row.id);}
 let progressScheduled=false,lastPreviewStatus='',equipUntil=0,scrollQuietUntil=0,visibleTexturesPending=false;
 const paused=()=>getBusy()||performance.now()<equipUntil||visibleTexturesPending;
 function previewProgress(){progressScheduled=false;const bottom=$('item-list').getBoundingClientRect().bottom,entries=rows().filter(row=>row.rect.top<=bottom);let ready=0,unavailable=0;for(const entry of entries){const node=document.querySelector(`[data-item="${entry.id}"] .item-swatch`);if(!node)continue;if(node.querySelector('img')&&!node.classList.contains('thumbnail-pending'))ready++;else if(node.dataset.thumbnailError||node.textContent.includes('Preview unavailable'))unavailable++;}const detail={ready,total:entries.length,unavailable},stamp=JSON.stringify(detail);if(stamp!==lastPreviewStatus){lastPreviewStatus=stamp;document.dispatchEvent(new CustomEvent('clothroom-preview-progress',{detail}));}}
 function previewProgressSoon(){if(!progressScheduled){progressScheduled=true;requestAnimationFrame(previewProgress);}}
 function schedule(){
  previewProgressSoon();requested=true;clearTimeout(idleTimer);idleTimer=null;clearTimeout(selectionTimer);
  // Equip can join a full-quality request already warming the same item.
  if(!equipItem||warmingItem!==equipItem){selectionController?.abort();selectionController=null;warmingItem=null;}
  const wanted=paused()?new Set():new Set(visible());for(const [id,controller]of active)if(!wanted.has(id))controller.abort();
  if(!timer&&!running)timer=setTimeout(()=>{timer=null;generateVisible();},Math.max(0,Math.max(equipUntil,scrollQuietUntil)-performance.now()));
 }
 function show(item,key,record){const resolved=!!item.thumbnailError;remember(record);item.thumbnail=record.id;item.thumbnailKey=key;item.thumbnailAppearance=thumbnailAppearance(canonical(item),getRoom()?.hairColour);item.thumbnailVersion=THUMBNAIL_VERSION;delete item.thumbnailError;thumbnailFinished(item.id);if(resolved)document.dispatchEvent(new Event('clothroom-issues'));const swatch=document.querySelector(`[data-item="${item.id}"] .item-swatch`);if(swatch){swatch.classList.remove('thumbnail-pending');delete swatch.dataset.thumbnailError;swatch.title='';const img=new Image();img.draggable=false;img.src=assetURL(record);img.alt=item.name+' preview';swatch.querySelector('.thumbnail-content').replaceChildren(img);}previewProgressSoon();}
 function warmNextSelection(){
  if(paused()||getRoom()?.loading||document.hidden||document.querySelector('dialog[open]'))return;
  const project=getProject(),items=new Map(project.items.map(item=>[item.id,item]));
  const candidates=visible().map(id=>items.get(id));
  const next=[...new Set(candidates)].filter(item=>item?.nativeSource&&!getRoom().items.has(item.id)&&(!item.gender||item.gender===(project.gender||'male'))).slice(0,3);
  if(!next.length)return;
  const controller=new AbortController();selectionController=controller;
  (async()=>{
   for(const item of next){
    if(controller.signal.aborted||paused()||getProject()!==project)return;
    warmingItem=item.id;
    try{await getRoom().prewarmSelection(structuredClone(item),project.assets,controller.signal);}
    catch(error){if(error.name!=='AbortError')console.debug('Idle preview preparation skipped');}
   }
  })().finally(()=>{if(selectionController===controller){selectionController=null;warmingItem=null;}});
 }
 let warmedProject=null;
 const warmedPreviews=new Map();
 let textureBacklog=false;
 async function warmPackTextures(project,ids,items){
  const view=getRoom();
  if(textureBacklog||ids.some(id=>remainingThumbnails.has(id))||view?.loading||document.hidden||paused()||requested||document.querySelector('dialog[open]'))return;
  if(warmedProject!==project){warmedProject=project;warmedPreviews.clear();}
  const controller=new AbortController(),{signal}=controller;
  clearTimeout(selectionTimer);
  selectionController?.abort();
  selectionController=controller;
  try{
   for(const id of ids){
    if(textureBacklog||signal.aborted||paused()||requested||document.hidden||getProject()!==project||document.querySelector('dialog[open]'))return;
    const item=items.get(id);
    if(!item?.nativeSource)continue;
    const asset=findPreviewAsset(project.assets,item.model,item.sourceName,item.sourceResource,true);
    if(!asset?.name.toLowerCase().endsWith('.ydd'))continue;
    const key=JSON.stringify([asset.id,asset.name,asset.resourceName,item.gender||project.gender,
     project.ped,item.nativeTextureSource,item.nativeTextureSlot,item.textureSlotOrder,item.disabledVariations,item.previewLod,item.clothSource,
     previewCompanions(asset,item,project.assets).map(a=>[a.id,a.name])]);
    if(warmedPreviews.get(id)===key)continue;
    warmingItem=id;
    try{
     await view.nativePreview(asset,item,project.assets,{signal,cacheOnly:true,progress:false});
    }catch(error){
     if(error.name==='AbortError')return;
     // Equip can retry unavailable previews normally.
    }
    if(!signal.aborted)warmedPreviews.set(id,key);
   }
  }finally{
   if(selectionController===controller){selectionController=null;warmingItem=null;}
  }
 }
 async function generateVisible(background=false){
  if(running)return;if(document.hidden)return;
  if(performance.now()<scrollQuietUntil){if(!timer)timer=setTimeout(()=>{timer=null;generateVisible();},scrollQuietUntil-performance.now());return;}
  if(paused()||!getRoom()||document.querySelector('#import-review[open] #import-attention:not([hidden])')){timer=setTimeout(()=>{timer=null;schedule();},150);return;}running=true;requested=false;
  try{
   const project=getProject(),identity=project.id,items=new Map(project.items.filter(item=>!item.reserveDrawable).map(i=>[i.id,i])),claimed=new Set(),generated=new Map();
   const foregroundIds=visible();
   const initial=await Promise.all(foregroundIds.map(async id=>{const item=items.get(id);return item?.model?{item,key:await stamp(item)}:null;}));
   const missing=initial.filter(x=>x&&!force.has(x.item.id)&&!(x.item.thumbnail&&x.item.thumbnailKey===x.key)),looked=new Set(missing.map(x=>x.key));
   const cached=missing.length?await withThumbnailDeadline(signal=>api('thumbnail-cache',{keys:[...new Set(missing.map(x=>x.key))].slice(0,128)},false,{signal})).catch(()=>({})):{};
   if(getProject()!==project)return;
   for(const {item,key}of missing)if(cached[key]&&await stamp(item)===key)show(item,key,cached[key]);
   if(getRoom().loading)return;
   async function prepareBatch(ids){
    const entries=await Promise.all(ids.map(async id=>{const item=items.get(id);return item?.model?{item,key:await stamp(item)}:null;}));
    const missing=entries.filter(entry=>entry&&!force.has(entry.item.id)&&!looked.has(entry.key)&&(!entry.item.thumbnail||entry.item.thumbnailKey!==entry.key)&&failed.get(entry.item.id)!==entry.key);
    if(!missing.length||requested||paused()||getProject()!==project)return;
    const keys=[...new Set(missing.map(({key})=>key))];
    const records=await withThumbnailDeadline(signal=>api('thumbnail-cache',{keys},false,{progress:false,signal})).catch(()=>null);
    if(!records||requested||paused()||getProject()!==project)return;
    keys.forEach(key=>looked.add(key));
    for(const {item,key}of missing)if(records[key]&&await stamp(item)===key)show(item,key,records[key]);
   }
   const worker=async(queue)=>{for(let id of queue){
    if(document.hidden||paused()||getProject()!==project||getProject().id!==identity){schedule();return;}
    if(background&&requested)return;
    if(claimed.has(id))continue;claimed.add(id);
    const item=items.get(id);if(!item?.model)continue;const key=await stamp(item);if(!force.has(id)&&item.thumbnail&&item.thumbnailKey===key||failed.get(id)===key)continue;
    if(background&&requested)return;
    if(!background&&requested)continue;
    if(paused()||requested)return;
    const controller=new AbortController(),signal=controller.signal;active.set(id,controller);
    const pending=document.querySelector(`[data-item="${id}"] .item-swatch`);if(pending){pending.classList.add('thumbnail-pending');pending.title='Rendering clothing preview…';}
    try{
     if(!force.has(id)&&!looked.has(key)){looked.add(key);const records=await withThumbnailDeadline(requestSignal=>api('thumbnail-cache',{keys:[key]},false,{signal:requestSignal}),signal).catch(()=>null);if(records?.[key]){signal.throwIfAborted();show(item,key,records[key]);continue;}}
     signal.throwIfAborted();
     let record;
     for(let attempt=0;attempt<3;attempt++){
      signal.throwIfAborted();
      if(attempt&&pending)pending.title='Retrying clothing preview ('+(attempt+1)+'/3)';
      if(!generated.has(key))generated.set(key,withThumbnailDeadline(async signal=>{
      const copy=structuredClone(canonical(item));progressUI(pending?.querySelector('.thumbnail-content'),'Preparing model',0,3);const prepared=await getRoom().prewarmThumbnail(copy,project.assets,signal);signal.throwIfAborted();
      progressUI(pending?.querySelector('.thumbnail-content'),'Rendering thumbnail',1,3);const png=await getRoom().thumbnail(copy,project.assets,prepared,{signal,asBlob:true});signal.throwIfAborted();
      progressUI(pending?.querySelector('.thumbnail-content'),'Saving thumbnail',2,3);return saveThumbnail(api,key,png,signal);
      },signal));
      const job=generated.get(key);
      try{record=await job;break;}
      catch(error){
       if(generated.get(key)===job)generated.delete(key);
       signal.throwIfAborted();
       if(attempt===2)throw error;
      }
     }
     signal.throwIfAborted();if(getProject()!==project||await stamp(item)!==key)continue;force.delete(id);show(item,key,record);
    }catch(error){
     if(signal.aborted){if(visible().includes(id))requested=true;continue;}
     force.delete(id);
     const newIssue=item.thumbnailError!==error.message;item.thumbnailError=error.message;failed.set(id,key);failedAppearances.set(item,thumbnailAppearance(canonical(item),getRoom()?.hairColour));thumbnailFinished(id,true);if(newIssue)document.dispatchEvent(new Event('clothroom-issues'));const row=document.querySelector(`[data-item="${id}"] .item-swatch`);if(row){row.classList.remove('thumbnail-pending');row.dataset.thumbnailError='true';row.title='Preview unavailable: '+error.message;const content=row.querySelector('.thumbnail-content');if(content){content.innerHTML=thumbnailRetryMarkup;}}
    }finally{active.delete(id);previewProgressSoon();}
   }};
   const drain=(ids,count)=>{
    const queue=ids.values();
    return Promise.all(Array.from({length:Math.min(count,ids.length)},()=>worker(queue)));
   };
   if(!background){
    await drain(foregroundIds,4);
    if(!requested&&!paused())selectionTimer=setTimeout(warmNextSelection,80);
   }
   else{
    const onScreen=new Set(foregroundIds);
    const nearby=nextRow().filter(id=>!onScreen.has(id));
    const priority=new Set([...onScreen,...nearby]);
    const retries=[...force].filter(id=>items.has(id)&&!priority.has(id));
    for(const id of retries)priority.add(id);
    const filtered=catalog.imported.map(item=>item.id).filter(id=>items.has(id)&&!priority.has(id));
    for(const id of filtered)priority.add(id);
    const remaining=[...items.keys()].filter(id=>!priority.has(id));
    const groups=[[...onScreen],nearby,retries,filtered,remaining];
    // Finish the thumbnail queue before warming full-quality equip previews.
    // Scroll and filter changes interrupt the queue and rebuild this order.
    for(const ids of groups){
     for(let offset=0;offset<ids.length;offset+=32){
      if(requested||document.hidden||paused()||getProject()!==project)return;
      const batch=ids.slice(offset,offset+32);
      await prepareBatch(batch);
      await drain(batch,idleWorkers);
     }
    }
    for(const ids of groups){
     if(requested||document.hidden||paused()||getProject()!==project)return;
     await warmPackTextures(project,ids,items);
    }
   }
  }catch(error){console.warn('Thumbnail cache unavailable',error);}
  finally{running=false;if(requested)schedule();else if(!background&&!getRoom()?.loading)idleTimer=setTimeout(()=>{idleTimer=null;generateVisible(true);},250);}
 }
 document.addEventListener('clothroom-texture-backlog',event=>{
  textureBacklog=event.detail;
  if(!textureBacklog)schedule();
 });
 document.addEventListener('clothroom-visible-textures',event=>{
  visibleTexturesPending=event.detail;
  if(!visibleTexturesPending)schedule();
 });
 document.addEventListener('clothroom-equip-start',event=>{equipItem=event.detail.id;equipUntil=performance.now()+100;schedule();});
 document.addEventListener('clothroom-idle',()=>{equipItem=null;});
 document.addEventListener('close',event=>{
  if(event.target instanceof HTMLDialogElement&&!document.querySelector('dialog[open]'))schedule();
 },true);
 document.addEventListener('clothroom-ready',schedule);document.addEventListener('clothroom-busy',schedule);document.addEventListener('clothroom-idle',schedule);document.addEventListener('clothroom-library',schedule);document.addEventListener('clothroom-window',schedule);document.addEventListener('clothroom-changed',event=>{if(!event.detail?.outfitOnly)schedule();});document.addEventListener('visibilitychange',schedule);$('item-list').addEventListener('scroll',()=>{
  // Native requests already decoding may finish even after the browser aborts.
  scrollQuietUntil=performance.now()+220;
  schedule();
 },{passive:true});
 const refresh=document.createElement('button');refresh.id='refresh-thumbnails';refresh.className='wide';refresh.textContent='Refresh thumbnails';$('import-resource').before(refresh);refresh.onclick=()=>{failed.clear();for(const item of getProject().items){delete item.thumbnailKey;delete item.thumbnailError;force.add(item.id);}recountThumbnails();schedule();};
}
