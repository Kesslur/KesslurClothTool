import {textureSize} from './texture_preview.js';
import {setupExportWizard} from './export_wizard.js';
import {setupImportReview} from './import_review.js';
export function setupWorkflowImprovements(c){
 const {$,getProject,setProject,getRoom,api,task,current,select,changed,rebuild,renderList,renderVariations,nativeVariations,remember,toast,exportProject}=c;
 const labels={head:'Head',hair:'Hair',uppr:'Arms / torso',jbib:'Top / jacket',lowr:'Pants',feet:'Shoes',berd:'Mask',hand:'Bag',teef:'Neck accessory',accs:'Undershirt',task:'Vest',decl:'Decal',p_head:'Hat',p_eyes:'Glasses',p_ears:'Earrings',p_lwrist:'Watch',p_rwrist:'Bracelet'};
 const categories=[['all','All'],['tops','Tops / Jackets'],['legs','Pants / Legs / Skirts'],['feet','Shoes'],['component:hair','Hairstyles'],['component:head','Face / Head shape'],['component:berd','Masks / Beards'],['component:uppr','Torso / Arms / Gloves'],['component:hand','Bags / Backpacks'],['component:teef','Neck Accessories'],['component:accs','Undershirts'],['component:task','Body Armor / Vests'],['component:decl','Decals / Prints'],['component:p_head','Hats / Helmets'],['component:p_eyes','Glasses'],['component:p_ears','Earrings / Ears'],['component:p_lwrist','Watches'],['component:p_rwrist','Bracelets']];
 $('slot-filter').replaceChildren(...categories.map(([value,label])=>new Option(label,value)));$('slot-filter').hidden=true;$('slot-filter').setAttribute('aria-hidden','true');
 const shortcuts=document.createElement('div');shortcuts.id='library-shortcuts';shortcuts.innerHTML='<button id="library-favourites" aria-pressed="false">☆ Favourites</button>'+categories.map(([value,label])=>`<button data-category="${value}" aria-pressed="${value==='all'}">${label}</button>`).join('');$('item-list').before(shortcuts);
 shortcuts.onclick=event=>{const button=event.target.closest('button');if(!button)return;if(button.id==='library-favourites')button.setAttribute('aria-pressed',String(button.getAttribute('aria-pressed')!=='true'));else $('slot-filter').value=button.dataset.category;renderList();};
 document.addEventListener('clothroom-library',()=>shortcuts.querySelectorAll('[data-category]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.category===$('slot-filter').value))));

 // Common fitting and colours stay in front; technical editors are one disclosure away.
 const advanced=document.createElement('details');advanced.id='clothing-advanced';advanced.innerHTML='<summary>Advanced model & material tools</summary>';$('item-controls').append(advanced);
 for(const id of ['export-model','material-editor','texture-studio','model-studio','tool-optimize','tool-atlas','tool-undo']){const node=$(id);if(node)advanced.append(node);}
 for(const node of [...$('item-controls').children])if(node!==advanced&&!node.contains($('texture-preview'))&&!node.contains($('item-name'))&&!node.contains($('item-gender'))&&!node.contains($('item-slot'))&&!node.contains($('roughness'))&&!node.contains($('item-colour'))&&!node.contains($('replace-texture'))&&!node.contains($('clear-texture'))&&!node.contains($('texture-variation'))&&node.querySelector('h3')&&/shape|sculpt|Clothing tools|New collection order|linked|physics|pair|advanced|mesh/i.test(node.textContent))advanced.append(node);
 const quick=document.createElement('section');quick.id='quick-fit';quick.innerHTML='<h3>Try on & fit</h3><p class="helper" id="quick-lod">Highest available model detail</p><div class="button-row"><button id="quick-wear">Wear this piece</button><button id="quick-hide">Hide piece</button><button id="quick-ground">Set feet on floor</button></div><label class="field">Fit with body<select id="quick-body"><option value="keep">Keep current body</option><option value="sleeves">Minimal skin · GTA variant 15</option><option value="bare">Original arms · GTA variant 0</option></select></label><div class="fit-hide-parts"><label><input type="checkbox" data-hide-part="uppr"> Hide arms / torso beneath this piece</label><label><input type="checkbox" data-hide-part="lowr"> Hide legs beneath this piece</label><label><input type="checkbox" data-hide-part="feet"> Hide base feet beneath this piece</label></div><p class="helper">Body choices are saved per gender. Hiding covered skin is a reversible fitting preview.</p>';$('texture-preview').before(quick);
 $('quick-wear').onclick=()=>{if(current())select(current().id,true);};
 $('quick-hide').onclick=()=>{const item=current();if(!item)return;item.visible=false;const group=getRoom().items.get(item.id);if(group)group.visible=false;renderList();changed();};
 $('quick-ground').onclick=()=>{getRoom().groundCharacter();toast('Visible shoes aligned to the wardrobe floor.');};
 $('quick-body').onchange=()=>task(async()=>{const p=getProject(),gender=p.gender||'male',value=$('quick-body').value;if(value==='keep')return;(p.bodyParts||={})[gender]||={};p.bodyParts[gender].uppr=value==='sleeves'?15:0;await rebuild();changed();$('quick-body').value='keep';});
 quick.querySelectorAll('[data-hide-part]').forEach(input=>input.onchange=()=>{const item=current();if(!item)return;item.fitHiddenParts=[...quick.querySelectorAll('[data-hide-part]:checked')].map(e=>e.dataset.hidePart);renderList();changed();});
 const nudges=document.createElement('div');nudges.className='button-row';nudges.innerHTML='<button data-fit-nudge="up">Raise</button><button data-fit-nudge="down">Lower</button><button data-fit-nudge="smaller">Smaller</button><button data-fit-nudge="larger">Larger</button>';quick.append(nudges);nudges.onclick=event=>{const button=event.target.closest('[data-fit-nudge]'),item=current();if(!button||!item)return;const action=button.dataset.fitNudge;item.fit||={position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]};if(action==='up'||action==='down')item.fit.position[1]+=(action==='up'?1:-1)*.005;else item.fit.scale=item.fit.scale.map(value=>value*(action==='larger'?1.01:1/1.01));getRoom().applyTransform(item.id,item.fit);changed();};
 const precise=[...$('item-controls').children].find(node=>node.tagName==='H3'&&node.textContent==='Model & fit');if(precise){let node=precise;while(node&&node!==advanced){const next=node.nextElementSibling;if(node.contains($('duplicate-item')))quick.append(node);else advanced.append(node);node=next;}precise.textContent='Precise model transforms';}if($('replace-model'))quick.append($('replace-model'));
 const picker=$('texture-variation'),swatches=document.createElement('div');
 swatches.id='texture-swatches';
 swatches.setAttribute('role','group');
 swatches.setAttribute('aria-label','Texture variations');
 picker.closest('label').classList.add('texture-selection-binding');
 picker.closest('label').after(swatches);
 const renameDialog=document.createElement('dialog');
 renameDialog.className='studio-dialog';
 renameDialog.setAttribute('aria-labelledby','texture-rename-heading');
 renameDialog.innerHTML='<form method="dialog"><h2 id="texture-rename-heading">Rename texture variation</h2><label class="field">Name<input maxlength="120" autofocus></label><div class="button-row"><button type="button">Cancel</button><button class="primary">Save name</button></div></form>';
 document.body.append(renameDialog);
 const renameInput=renameDialog.querySelector('input');
 renameDialog.querySelector('[type="button"]').onclick=()=>renameDialog.close();
 function renameVariation(item,asset){
  if(renameDialog.open)return;
  renameInput.value=item.textureVariationNames?.[asset.name]||asset.name;
  renameDialog.querySelector('form').onsubmit=event=>{
   event.preventDefault();
   const garment=getProject().items.find(row=>row.id===item.id);
   if(garment&&nativeVariations(garment).some(row=>row.id===asset.id&&row.name===asset.name)){
    const title=renameInput.value.trim();
    if(title&&title!==asset.name)(garment.textureVariationNames||={})[asset.name]=title;
    else delete garment.textureVariationNames?.[asset.name];
    changed();
    void renderTextureRows(current());
   }
   renameDialog.close();
  };
  renameDialog.showModal();
  renameInput.select();
 }
 const previewCount=$('variation-preview-count');
 let textureBacklog=false;
 function updatePreviewCount(remaining){
  previewCount.textContent=remaining.toLocaleString('en-US');
  previewCount.title=remaining+' texture variation previews left to generate';
  previewCount.setAttribute('aria-label',previewCount.title);
  previewCount.classList.toggle('pending',remaining>0);
  const pending=remaining>0;
  if(pending!==textureBacklog){
   textureBacklog=pending;
   document.dispatchEvent(new CustomEvent('clothroom-texture-backlog',{detail:pending}));
  }
 }
 let variationKey='',renderedItemId,swatchRequest=0;
 const slotControls=new WeakMap();
 const texturePreviews=new Map(),queuedPreviews=new Set();
 let libraryTextures=new Map(),remainingPreviews=0,activePreviews=0,refreshQueued=false;
 let thumbnailsPending=false,visibleTexturesPending=false;
 function visibleTextureJobs(){
  if(!swatches.getClientRects().length)return [];
  const bounds=swatches.getBoundingClientRect();
  const inspector=swatches.closest('.inspector').getBoundingClientRect();
  const top=Math.max(bounds.top,inspector.top,0),bottom=Math.min(bounds.bottom,inspector.bottom,innerHeight);
  if(bottom<=top)return [];
  return [...new Set([...swatches.children].flatMap(row=>{
   const job=texturePreviews.get(row.dataset.textureAsset);
   if(!job||job.finished)return [];
   const rect=row.getBoundingClientRect();
   return rect.top<bottom&&rect.bottom>top?[job]:[];
  }))];
 }
 function reportLibraryPreviews(){
  let remaining=0;
  for(const [id,{count}] of libraryTextures){
   if(!texturePreviews.get(id)?.finished)remaining+=count;
  }
  remainingPreviews=remaining;
  updatePreviewCount(remainingPreviews);
 }
 function pumpTexturePreviews(){
  const visible=visibleTextureJobs();
  const pending=visible.length>0;
  if(pending!==visibleTexturesPending){
   visibleTexturesPending=pending;
   document.dispatchEvent(new CustomEvent('clothroom-visible-textures',{detail:pending}));
  }
  const queue=pending?visible:thumbnailsPending?[]:queuedPreviews;
  const limit=pending?3:4;
  for(const job of queue){
   if(activePreviews>=limit)break;
   if(!queuedPreviews.delete(job))continue;
   activePreviews++;
   (async()=>{
    try{
     const record=await api('texture-swatch',{id:job.asset.id,name:job.asset.name});
     // Generation is complete when the server has cached the swatch.
     // The visible row and the inspector decode it when they display it.
     job.resolve(record);
    }catch(error){
     if(texturePreviews.get(job.asset.id)===job&&/No color texture was found in this dictionary/i.test(error.message))
      c.markVariationMissingColor(job.asset);
     job.resolve(null);
    }
    finally{
     job.finished=true;
     activePreviews--;
     if(texturePreviews.get(job.asset.id)===job){
      remainingPreviews-=libraryTextures.get(job.asset.id)?.count||0;
      updatePreviewCount(remainingPreviews);
     }
     pumpTexturePreviews();
    }
   })();
  }
 }
 function queueTexturePreview(asset){
  let job=texturePreviews.get(asset.id);
  if(job)return job;
  job={asset};
  job.promise=new Promise(resolve=>{job.resolve=resolve;});
  texturePreviews.set(asset.id,job);
  queuedPreviews.add(job);
  return job;
 }
 function refreshLibraryPreviews(){
  if(refreshQueued)return;
  refreshQueued=true;
  queueMicrotask(()=>{
   refreshQueued=false;
   libraryTextures=new Map();
   for(const item of getProject().items){
    if(item.reserveDrawable)continue;
    for(const asset of nativeVariations(item)){
     const entry=libraryTextures.get(asset.id);
     if(entry)entry.count++;
     else libraryTextures.set(asset.id,{asset,count:1});
    }
   }
   for(const [id,job] of texturePreviews){
    if(libraryTextures.has(id))continue;
    texturePreviews.delete(id);
    if(queuedPreviews.delete(job))job.resolve(null);
   }
   for(const {asset} of libraryTextures.values())queueTexturePreview(asset);
   reportLibraryPreviews();
   pumpTexturePreviews();
  });
 }
 document.addEventListener('clothroom-thumbnail-queue',event=>{
  thumbnailsPending=event.detail>0;
  queueMicrotask(pumpTexturePreviews);
 });
 document.addEventListener('clothroom-tab',()=>queueMicrotask(pumpTexturePreviews));
 document.addEventListener('scroll',event=>{
  if(event.target===swatches||event.target.contains?.(swatches))pumpTexturePreviews();
 },{capture:true,passive:true});
 new ResizeObserver(pumpTexturePreviews).observe(swatches);
 document.addEventListener('clothroom-library',refreshLibraryPreviews);
 document.addEventListener('clothroom-ready',refreshLibraryPreviews);
 const textureRowsKey=(item,variants)=>JSON.stringify([item?.id,variants.map(({id,name,size})=>[id,name,size,item?.textureVariationNames?.[name]])]);
 async function renderTextureRows(item){
  const variants=item?nativeVariations(item):[];
  const titles=item?.textureVariationNames;
  const preview=$('texture-preview');
  const base=!variants.length&&item&&preview.dataset.textureItem===item.id&&
   preview.dataset.textureModel===(item.model||'')&&preview.querySelector('img');
  const manual=base&&item.nativeSource&&c.showManualTextureSlot(item);
  const key=base?JSON.stringify([item.id,item.model,item.texture,base.src,!!manual]):textureRowsKey(item,variants);
  const selected=variants[item?.nativeTextureSlot]?.id===item?.nativeTextureSource&&Number.isInteger(item?.nativeTextureSlot)
   ?item.nativeTextureSlot:Math.max(0,variants.findIndex(asset=>asset.id===item?.nativeTextureSource));
  if(key===variationKey){
   if(!variants.length)return;
   for(const [index,row] of [...swatches.children].entries()){
    row.querySelector('.texture-variation-row').setAttribute('aria-pressed',String(index===selected));
   }
   return;
  }
  const sameItem=item?.id===renderedItemId;
  const scrollTop=sameItem?swatches.scrollTop:0;
  renderedItemId=item?.id;
  variationKey=key;
  const request=++swatchRequest;
  if(base){
   const entry=document.createElement('div');
   entry.className='texture-variation-entry';
   const row=document.createElement('div');
   row.className='texture-variation-row';
   row.setAttribute('aria-current','true');
   const thumb=document.createElement('span');
   thumb.className='texture-row-preview';
   const image=new Image();
   image.src=base.src;
   image.alt='';
   thumb.append(image);
   const details=document.createElement('span');
   details.className='texture-row-details';
   const name=document.createElement('span');
   name.className='texture-row-name';
   name.textContent=item.texture?'Current texture':item.nativeSource?'Original embedded texture':/\.psk$/i.test(item.sourceName||'')?'Original linked texture':'Original texture';
   const note=document.createElement('span');
   note.className='helper';
   note.textContent=item.nativeSource?(manual?'No variation slots yet.':'Checking for embedded textures…'):'No alternate texture sets';
   details.append(name,note);
   row.append(thumb,details);
   entry.append(row);
   if(manual){
    const create=document.createElement('button');
    create.type='button';
    create.className='create-first-variation';
    create.textContent='Create Slot A from original';
    create.onclick=()=>$('variation-copy').click();
    entry.append(create);
   }
   swatches.replaceChildren(entry);
   pumpTexturePreviews();
   return;
  }
  const jobs=[];
  const rows=variants.map((asset,index)=>{
   let position=index;
   const entry=document.createElement('div');
   entry.className='texture-variation-entry';
   entry.dataset.textureAsset=asset.id;
   queueTexturePreview(asset);
   const row=document.createElement('button');
   row.type='button';
   row.className='texture-variation-row';
   row.title=asset.name;
   row.onkeydown=event=>{
    if(event.key==='F2'){event.preventDefault();renameVariation(item,asset);}
   };
   row.setAttribute('aria-pressed',String(index===selected));
   const thumb=document.createElement('span'),image=new Image();
   thumb.className='texture-row-preview';
   image.alt='';
   image.decoding='async';
   const loading=document.createElement('span');
   loading.textContent='Loading…';
   thumb.append(loading);
   const details=document.createElement('span'),letter=document.createElement('span'),name=document.createElement('span'),size=document.createElement('span');
   details.className='texture-row-details';
   letter.className='texture-row-slot';
   size.className='texture-row-size';
   const bytes=textureSize(asset.size);
   const sourceSize=bytes?(asset.name.toLowerCase().endsWith('.ytd')?'YTD '+bytes:bytes):'';
   size.textContent=sourceSize;
   size.title='Full source YTD file size and original texture resolution';
   name.className='texture-row-name';
   name.textContent=titles?.[asset.name]||asset.name;
   name.title=asset.name;
   name.ondblclick=()=>renameVariation(item,asset);
   details.append(letter,name);
   row.append(thumb,details);
   const actions=document.createElement('div'),remove=document.createElement('button');
   actions.className='texture-row-actions';
   remove.className='texture-row-remove';
   remove.type='button';
   remove.textContent='×';
   remove.onclick=()=>c.removeVariation(item.id,asset);
   const buttons=document.createElement('div'),replace=document.createElement('button');
   buttons.className='texture-row-buttons';
   replace.type='button';
   replace.className='texture-row-replace';
   replace.textContent='⇄';
   replace.onclick=()=>c.replaceVariation(item.id,asset);
   const arrows=[-1,1].map(step=>{
    const arrow=document.createElement('button');
    arrow.type='button';
    arrow.textContent=step<0?'↑':'↓';
    arrow.onclick=()=>{
     if(c.getBusy()||current()!==item)return;
     const reordered=nativeVariations(item);
     const target=position+step;
     const neighbor=swatches.children[target];
     if(!neighbor||reordered[position]!==asset)return;
     const activeIndex=Number.isInteger(item.nativeTextureSlot)&&reordered[item.nativeTextureSlot]?.id===item.nativeTextureSource
      ?item.nativeTextureSlot:Math.max(0,reordered.findIndex(texture=>texture.id===item.nativeTextureSource));
     const active=reordered[activeIndex];
     const scrollTop=swatches.scrollTop;
     [reordered[position],reordered[target]]=[reordered[target],reordered[position]];
     document.dispatchEvent(new Event('clothroom-history-checkpoint'));
     item.textureSlotOrder=reordered.map(texture=>texture.name);
     item.nativeTextureSource=active.id;
     item.nativeTextureSlot=reordered.indexOf(active);
     // Move the adjacent row so the clicked control and decoded previews stay in place in the DOM.
     swatches.insertBefore(neighbor,step<0?entry.nextSibling:entry);
     [...swatches.children].forEach((row,index)=>slotControls.get(row)(index,reordered.length,item.nativeTextureSlot));
     swatches.scrollTop=scrollTop;
     variationKey=textureRowsKey(item,reordered);
     renderVariations();
     void c.renderTexture();
     changed({exportSlotsChanged:false});
     document.dispatchEvent(new Event('clothroom-history-checkpoint'));
    };
    return arrow;
   });
   function updateSlot(index,count,active){
    position=index;
    const slot=index<26?String.fromCharCode(65+index):String(index+1);
    letter.textContent='Texture variation · Slot '+slot;
    row.setAttribute('aria-pressed',String(index===active));
    for(const [button,label] of [[remove,'Remove texture in Slot '+slot],[replace,'Replace texture in Slot '+slot],
                                  [arrows[0],'Move Slot '+slot+' up'],[arrows[1],'Move Slot '+slot+' down']]){
     button.title=label;
     button.setAttribute('aria-label',label);
    }
    arrows[0].disabled=index===0;
    arrows[1].disabled=index===count-1;
   }
   slotControls.set(entry,updateSlot);
   updateSlot(index,variants.length,selected);
   buttons.append(...arrows,replace,remove);
   actions.append(size,buttons);
   entry.append(row,actions);
   row.onclick=()=>{
    if(c.getBusy()||row.getAttribute('aria-pressed')==='true')return;
    picker.selectedIndex=position;
    picker.dispatchEvent(new Event('change'));
   };
   jobs.push(async()=>{
    try{
     const record=await queueTexturePreview(asset).promise;
     if(!record)throw Error('Texture preview unavailable');
     if(request!==swatchRequest)return;
     if(record.width&&record.height)size.textContent=[`${record.width} × ${record.height}`,sourceSize].filter(Boolean).join(' · ');
     image.src='/assets/'+record.id+'/'+encodeURIComponent(record.name);
     await image.decode();
     if(request===swatchRequest)thumb.replaceChildren(image);
    }catch{if(request===swatchRequest)thumb.textContent='No preview';}
   });
   return entry;
  });
  swatches.replaceChildren(...rows);
  swatches.scrollTop=scrollTop;
  const active=rows[selected];
  if(!sameItem&&active&&active.offsetTop+active.offsetHeight>swatches.clientHeight)swatches.scrollTop=active.offsetTop;
  pumpTexturePreviews();
  await Promise.all(jobs.map(job=>job()));
 }
 const textureExport=document.createElement('div');textureExport.className='texture-export-row';textureExport.innerHTML='<select id="texture-export-format" aria-label="Texture export format"><option value="png">PNG</option><option value="webp">WebP (lossless)</option><option value="dds">DDS</option></select><button id="export-texture">Export PNG</button>';swatches.after(textureExport);
 $('texture-export-format').onchange=()=>{$('export-texture').textContent='Export '+$('texture-export-format').value.toUpperCase();};
 const exportCurrentTexture=format=>task(async()=>{const item=current();if(!item)throw Error('Choose clothing first.');let image;if(!item.texture&&!item.nativeSource){let original;getRoom().items.get(item.id)?.traverse(m=>{if(!original&&m.isMesh)original=m.material.map?.image;});if(original){const canvas=document.createElement('canvas');canvas.width=original.width;canvas.height=original.height;canvas.getContext('2d').drawImage(original,0,0);image=canvas.toDataURL('image/png').split(',')[1];}}const blob=await api('texture-export',{item,assets:getProject().assets,format,image},true);const choices=c.nativeVariations(item),at=Math.max(0,Number.isInteger(item.nativeTextureSlot)&&choices[item.nativeTextureSlot]?.id===item.nativeTextureSource?item.nativeTextureSlot:choices.findIndex(a=>a.id===item.nativeTextureSource)),slot=String.fromCharCode(65+Math.min(25,at));c.download(blob,item.name+'-'+slot+'-'+String(at+1).padStart(2,'0')+'.'+format);});
 $('export-texture').onclick=()=>exportCurrentTexture($('texture-export-format').value);
 const exportPreview=document.createElement('button');
 exportPreview.id='texture-preview-export';
 exportPreview.type='button';
 exportPreview.title='Export current texture as PNG';
 exportPreview.setAttribute('aria-label',exportPreview.title);
 exportPreview.innerHTML='<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 10H5v10h14V10h-3M12 15V3m-4 4 4-4 4 4"/></svg>';
 exportPreview.onclick=()=>exportCurrentTexture('png');
 $('texture-preview').after(exportPreview);
 const appearance=document.createElement('div');appearance.innerHTML='<label class="field">Preview surface<select id="preview-surface"><option value="auto">Original material (automatic)</option><option value="cutout">Cutout / lace / hair</option><option value="glass">Transparent glass</option><option value="opaque">Opaque</option></select></label><label class="field">Thumbnail view<select id="thumbnail-view"><option value="front">Front</option><option value="back">Back</option><option value="left">Left</option><option value="right">Right</option></select></label><p class="helper">These two overrides affect previews only. Use Materials to change exported GTA shaders.</p>';advanced.prepend(appearance);
 $('preview-surface').onchange=()=>{const item=current();if(!item)return;item.previewSurface=$('preview-surface').value;getRoom().setMaterial(item.id,item);changed();renderList();};
 $('thumbnail-view').onchange=()=>{if(current()){current().thumbnailView=$('thumbnail-view').value;delete current().thumbnailKey;changed();}};
 function inspector(){
  const item=current();
  void renderTextureRows(item);
  if(!item)return;
  const levels=new Set();
  getRoom().items.get(item.id)?.traverse(mesh=>{if(mesh.isMesh)levels.add(mesh.material.userData?.sourceLod||'Imported');});
  $('quick-lod').textContent='Preview detail: '+([...levels].join(' / ')||'High');
  quick.querySelectorAll('[data-hide-part]').forEach(e=>e.checked=item.fitHiddenParts?.includes(e.dataset.hidePart));
  $('preview-surface').value=item.previewSurface||'auto';
  $('thumbnail-view').value=item.thumbnailView||'front';
 }
 document.addEventListener('clothroom-inspector',inspector);
 document.addEventListener('clothroom-texture-preview',()=>void renderTextureRows(current()));

 setupImportReview(c,labels);

 setupExportWizard(c);
 return asset=>{
  const {promise}=queueTexturePreview(asset);
  pumpTexturePreviews();
  return promise;
 };
}
