import {isTextureImage,collectTextureDrop,readTextureDrop} from './texture_drop.js';
import {textureAccept} from './import_formats.js';
import {textureSize} from './texture_preview.js';
import {isNativePlaceholder} from './reserved_drawables.js';
import {workProgress} from './work_progress.js';
import {MeshoptSimplifier} from '/vendor/meshoptimizer/meshopt_simplifier.js';

// Index-only reduction retains the complete original vertex rows on the server.
export async function reductionPlans(report,budget,generate,settings={}){
 await MeshoptSimplifier.ready;
 const high=report.geometries.filter(g=>g.source[1]==='DrawableModelsHigh'),total=high.reduce((n,g)=>n+g.indices.length/3,0),plans=[],errors=[];
 let completed=0;for(const g of report.geometries){
  (settings.progress||workProgress)('Optimizing geometry',++completed,report.geometries.length);
  // Batch repair can continue even when WebView stops delivering animation frames.
  if(settings.signal){
   if(globalThis.scheduler?.yield)await globalThis.scheduler.yield();
   else await new Promise(resolve=>setTimeout(resolve,0));
   settings.signal.throwIfAborted();
  }else await new Promise(requestAnimationFrame);
  if(generate&&['DrawableModelsMedium','DrawableModelsLow'].includes(g.source[1]))continue;
  if(!g.indices.length)continue;
  const count=g.positions.length/3,hasN=g.normals.length===count*3,hasUV=g.uvs.length===count*2,bones=new Map();
  for(let i=0;i<g.joints.length;i++)if(g.weights[i]>0)bones.set(g.joints[i],(bones.get(g.joints[i])||0)+g.weights[i]);
  const selected=[...bones].sort((a,b)=>b[1]-a[1]).slice(0,27).map(x=>x[0]),stride=(hasN?3:0)+(hasUV?2:0)+selected.length,attrs=new Float32Array(count*stride),locks=new Uint8Array(count),weights=[...(hasN?[.25,.25,.25]:[]),...(hasUV?[1,1]:[]),...selected.map(()=>2)];
  for(let i=0;i<count;i++){let at=i*stride;if(hasN){attrs.set(g.normals.slice(i*3,i*3+3),at);at+=3;}if(hasUV){attrs.set(g.uvs.slice(i*2,i*2+2),at);at+=2;}for(let j=0;j<4&&g.weights.length;j++){const w=g.weights[i*4+j],bone=selected.indexOf(g.joints[i*4+j]);if(w>0){if(bone<0)locks[i]=1;else attrs[at+bone]+=w;}}}
  const sourceIndices=new Uint32Array(g.indices),positions=new Float32Array(g.positions);
  const simplify=(source,target,vertexLimit=Infinity)=>{
   const desired=Math.max(3,Math.min(g.indices.length,Math.floor(target)*3));
   const errorLimit=source[1]==='DrawableModelsLow'?(settings.rigidArmor ? .05 : .15):source[1]==='DrawableModelsMedium' ? .05 : .02;
   let [indices,error]=MeshoptSimplifier.simplifyWithAttributes(sourceIndices,positions,3,attrs,stride,weights,locks,desired,errorLimit,['LockBorder','Regularize']);
   const vertexCount=rows=>new Set(rows).size;
   const needsReduction=rows=>rows.length>desired||vertexCount(rows)>vertexLimit;
   if(settings.force&&needsReduction(indices)&&!(settings.rigidArmor&&source[1]!=='DrawableModelsHigh')){
    const [reduced,reductionError]=MeshoptSimplifier.simplifyWithAttributes(sourceIndices,positions,3,attrs,stride,weights,null,desired,1,['Permissive','Regularize']);
    if(reduced.length>=3&&(reduced.length<indices.length||vertexCount(reduced)<vertexCount(indices))){indices=reduced;error=reductionError;}
    if(['DrawableModelsMedium','DrawableModelsLow'].includes(source[1])&&needsReduction(indices)){
     // An index budget bounds the number of distinct vertices even on split meshes.
     const targetIndices=Math.min(desired,Math.max(3,Math.floor(vertexLimit/3)*3));
     const [fallback,fallbackError]=MeshoptSimplifier.simplifySloppy(sourceIndices,positions,3,null,targetIndices,1);
     if(fallback.length>=3&&(vertexCount(fallback)<vertexCount(indices)||fallback.length<indices.length&&vertexCount(fallback)<=vertexLimit)){indices=fallback;error=fallbackError;}
    }
   }
   plans.push({source,indices:Array.from(indices)});errors.push({source,error,targetTriangles:desired/3,triangles:indices.length/3,targetMet:!needsReduction(indices)});
   return vertexCount(indices);
  };
  const fraction=g.indices.length/3/(total||1);
  const preserveHigh=settings.rigidArmor&&g.source[1]==='DrawableModelsHigh'&&budget>=total;
  const highVertices=preserveHigh?count:simplify(g.source,g.source[1]==='DrawableModelsHigh'?budget*fraction:g.indices.length/3);
  if(generate&&g.source[1]==='DrawableModelsHigh'){
   const mediumRatio=settings.mediumRatio??(settings.rigidArmor ? .42 : .45);
   const mediumTarget=budget*fraction*mediumRatio;
   simplify([g.source[0],'DrawableModelsMedium',g.source[2],g.source[3]],mediumTarget,settings.force?Math.floor(highVertices/2):Infinity);
   const lowTarget=settings.rigidArmor?budget*fraction*Math.min(.27,mediumRatio*.75):Math.max(1,Math.floor(498/high.length/3));
   simplify([g.source[0],'DrawableModelsLow',g.source[2],g.source[3]],lowTarget);
  }
 }
 return{plans,errors};
}

const toolHelp='Apply changes directly, or optionally build a preview first. Close without applying to keep the current piece. New colour sets become a separate addon collection on FiveM export.';

function atlasSummary({layout,variants,inputBytes,outputBytes}){
 const count=layout.cells.length;
 const facts=[`${layout.width??layout.size} × ${layout.height??layout.size} atlas`,`${count} packed ${count===1?'region':'regions'}`,
  `${variants} texture ${variants===1?'variation':'variations'}`,`${Math.round(layout.coverage*100)}% filled`];
 if(layout.sharedIslands)facts.push(`Reused by ${layout.sharedIslands} additional UV ${layout.sharedIslands===1?'island':'islands'}`);
 const detail=[];
 const source=layout.sourceSizes?.DiffuseSampler;
 if(source?.[0]&&source[1])detail.push(`Color source up to ${source[0]} × ${source[1]}`);
 if(Number.isFinite(inputBytes)&&Number.isFinite(outputBytes)){
  const note=outputBytes>=inputBytes?' (no file size reduction)':'';
  detail.push(`YDD + YTD files ${textureSize(inputBytes)} → ${textureSize(outputBytes)}${note}`);
 }
 if(layout.texelScale<1)detail.push(`${Math.floor(layout.texelScale*100)}% of source texel density per axis. Choose a larger atlas to retain more detail.`);
 return[facts.join(' · '),...detail];
}

export function setupAdvanced(c){
 const {$,current,api,getProject,getRoom,task,remember,changed,rebuild,select,toast,choose,upload,nativeVariations}=c;
 const section=document.createElement('div');section.innerHTML='<div class="divider"></div><h3>Clothing tools</h3><p class="helper">Original skin weights, UVs and vertex attributes stay attached to retained vertices.</p><button id="tool-optimize" class="wide">Optimize model & LODs</button><button id="tool-atlas" class="wide">Remap texture atlas</button><button id="tool-undo" class="wide">Undo last clothing tool</button>';$('export-model').before(section);
 const colors=document.createElement('div');colors.innerHTML='<p id="variation-count" class="helper"></p><div class="button-row"><button id="variation-add">Add textures</button><button id="variation-copy">Duplicate colour</button></div><button id="variation-delete" class="text-button" title="Remove this variation from the clothing piece">Remove selected variation</button>';$('texture-preview').before(colors);
 const textureDrop=document.createElement('section');
 textureDrop.id='texture-drop-zone';
 textureDrop.setAttribute('aria-label','Add texture variations');
 textureDrop.innerHTML='<span class="texture-drop-mark" aria-hidden="true">＋</span><div class="texture-drop-copy"><strong>Drop textures here</strong><span class="helper">Images, folders or ZIP, RAR, 7z</span></div>';
 const addTextures=$('variation-add');
 addTextures.classList.add('primary');
 textureDrop.append(addTextures);
 $('variation-count').before(textureDrop);
 const dialog=document.createElement('dialog');dialog.id='native-tool-dialog';dialog.innerHTML=`<button id="tool-close" class="dialog-close" aria-label="Close clothing tools">×</button><span class="eyebrow">LOCAL CLOTHING TOOLS</span><h2 id="tool-title"></h2><p id="tool-info"></p><div id="tool-options"><label class="field">High LOD triangle budget<input id="tool-budget" type="number" value="10000" min="1" max="1000000"></label><label class="check"><input type="checkbox" id="tool-lods" checked> Generate medium and low LODs</label><label class="field">Atlas resolution<select id="tool-size"><option value="512">512 × 512</option><option value="1024">1024 × 1024</option><option value="2048" selected>2048 × 2048</option><option value="4096">4096 × 4096</option></select></label></div><label class="field" id="tool-lod-field" hidden>Preview detail level<select id="tool-lod"><option>High</option><option>Medium</option><option>Low</option></select></label><div id="tool-report"></div><figure id="tool-atlas-preview" hidden><img id="tool-image" alt="Packed color texture atlas"><figcaption id="tool-atlas-caption" class="helper"></figcaption></figure><div class="button-row"><button id="tool-preview">Build preview</button><button id="tool-apply" class="primary">Apply changes</button></div><p id="tool-help" class="helper"></p><p id="tool-status" role="status" class="helper"></p><div id="tool-loading" hidden role="status" aria-live="polite"><span class="startup-spinner"></span><strong id="tool-loading-text">Processing…</strong></div>`;document.body.append(dialog);
 let operation,inspection,original,pending,identity,pendingKey,atlasPreviewShown=false,running=false;
 const request=(action,extra={})=>api('native-tool',{project:getProject(),item:identity||current()?.id,action,...extra});
 const isTextureVariationEdit=item=>['add-variation','remove-variation','replace-variation'].includes(item.toolReport?.operation);
 async function refreshEditedItem(item,preserveOutfit,preservePreview=false){
  if(preserveOutfit){
   await rebuild(null,item.id,{preservePreview});
   c.inspectItem(item.id);
  }else{
   await rebuild();
   select(item.id);
  }
  changed();
  if(preserveOutfit)document.dispatchEvent(new Event('clothroom-history-checkpoint'));
  refresh();
 }
 async function apply(result){
  const project=getProject();
  const atlas=result.report?.operation==='atlas';
  const preserveOutfit=atlas||isTextureVariationEdit(result.item);
  if(preserveOutfit)document.dispatchEvent(new Event('clothroom-history-checkpoint'));
  result.assets.forEach(remember);
  const index=project.items.findIndex(i=>i.id===result.item.id);
  if(index<0)throw Error('This item was removed');
  project.items[index]=result.item;
  await refreshEditedItem(result.item,preserveOutfit,atlas);
 }
 function refresh(){
  const item=current(),count=nativeVariations(item).length,canAdd=!!item?.nativeSource&&!isNativePlaceholder(item);
  const excess=count-26,label=$('variation-count');
  const preview=$('texture-preview').dataset;
  const hasBase=!!item&&preview.textureItem===item.id&&preview.textureModel===(item.model||'');
  label.textContent=count?`${count} / 26 texture variations`:hasBase
   ?`1 texture set · ${item.texture?'Current':canAdd?'Original embedded':'Original'}`
   :canAdd?'No texture variations':'';
  if(excess>0)label.textContent+=` · Remove ${excess} before exporting.`;
  label.classList.toggle('over-limit',excess>0);
  textureDrop.hidden=!canAdd;
  for(const id of ['variation-add','variation-copy'])$(id).disabled=!canAdd;
  for(const id of ['tool-optimize','tool-atlas'])$(id).disabled=isNativePlaceholder(item);
  $('variation-delete').disabled=count===0;
  $('tool-undo').disabled=!item?.nativeUndo;
 }
 for(const event of ['clothroom-library','clothroom-inspector','clothroom-texture-preview'])document.addEventListener(event,refresh);
 function settingsKey(){return JSON.stringify([operation,$('tool-budget').value,$('tool-lods').checked,$('tool-size').value]);}
 async function processTool(message,fn){if(running)return;running=true;dialog.dataset.running='true';$('tool-loading-text').textContent=message;$('tool-status').textContent='';$('tool-loading').hidden=false;for(const control of dialog.querySelectorAll('button,input,select'))control.disabled=true;try{await task(async()=>{await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));try{await fn();}catch(error){$('tool-status').textContent=error.message;throw error;}});}finally{running=false;dialog.dataset.running='false';$('tool-loading').hidden=true;for(const control of dialog.querySelectorAll('button,input,select'))control.disabled=false;$('tool-apply').disabled=operation==='atlas'&&pending?.report.changed===false;}}
 async function inspect(){
  if(inspection)return;
  inspection=await request('inspect',{includeAtlas:false});
  if(operation==='atlas')return;
  const high=inspection.levels.DrawableModelsHigh;
  $('tool-info').textContent=inspection.guidance+'. High: '+high.vertices+' vertices / '+high.triangles+' triangles.';
  $('tool-report').textContent=inspection.issues.join(' · ');
 }
 function clearAtlasPreview(){
  $('tool-atlas-preview').hidden=true;
  $('tool-image').removeAttribute('src');
  $('tool-atlas-caption').textContent='';
 }
 function open(action){
  if(!current()?.nativeSource)throw Error('Select native YDD clothing first.');
  identity=current().id;
  original=structuredClone(current());
  pending=null;pendingKey=null;inspection=null;atlasPreviewShown=false;
  $('tool-lod-field').hidden=true;
  $('tool-lod').value='High';
  operation=action;
  const atlas=action==='atlas';
  $('tool-title').textContent=atlas?'Repack texture atlas':'A lighter clothing model.';
  $('tool-info').textContent=atlas?'Packs the UV regions used by the model into a shared layout for every texture variation and detail level.':'Choose your settings, then Apply changes. Build preview is optional.';
  $('tool-help').textContent=atlas?'Build a preview to check the atlas and the garment. Close without applying to keep the current textures.':toolHelp;
  $('tool-report').textContent='';
  $('tool-status').textContent='';
  clearAtlasPreview();
  $('tool-loading').hidden=true;
  $('tool-apply').disabled=false;
  $('tool-budget').closest('label').hidden=atlas;
  $('tool-lods').closest('label').hidden=atlas;
  $('tool-size').closest('label').hidden=!atlas;
  dialog.showModal();
 }
 $('tool-optimize').onclick=()=>task(()=>open('optimize'));$('tool-atlas').onclick=()=>task(()=>open('atlas'));
 function renderAtlasReport(report){
  const lines=report.layout?atlasSummary(report):[];
  $('tool-report').replaceChildren(...lines.map((line,index)=>{
   const row=document.createElement('p');
   if(index)row.className='helper';
   row.textContent=line;
   return row;
  }));
  if(report.preview){
   const slot=report.previewSlot??0;
   const label=slot<26?`Slot ${String.fromCharCode(65+slot)}`:`Variation ${slot+1}`;
   $('tool-image').src='/assets/'+report.preview+'/atlas-preview.png';
   $('tool-atlas-caption').textContent=label+' · Color atlas preview';
   $('tool-atlas-preview').hidden=false;
  }
 }
 async function build(showPreview){
  await inspect();
  const atlas=operation==='atlas',key=settingsKey();
  if(!atlas&&pending&&pendingKey===key)return pending;
  if(!pending||pendingKey!==key){
   const extra={signature:inspection.signature};
   if(atlas){
    $('tool-loading-text').textContent='Remapping texture atlas…';
    extra.size=Number($('tool-size').value);
   }else{
    const budget=Number($('tool-budget').value);
    if(!Number.isInteger(budget)||budget<1||budget>1000000)throw Error('Choose a triangle budget between 1 and 1,000,000.');
    $('tool-loading-text').textContent='Optimizing model and LODs…';
    Object.assign(extra,await reductionPlans(inspection,budget,$('tool-lods').checked,{rigidArmor:original.rigProfile==='psk-armor'}),{generateLods:$('tool-lods').checked});
   }
   pending=await request(operation,extra);
   pendingKey=key;
   const r=pending.report;
   if(atlas)renderAtlasReport(r);
   else $('tool-report').textContent=Object.entries(r.after.levels).map(([k,v])=>k.replace('DrawableModels','')+': '+v.vertices+' vertices / '+v.triangles+' triangles').join(' · ')+'. '+r.after.issues.join(' · ')+(r.errors.some(e=>!e.targetMet)?' Some targets could not be reached while protecting seams and skinning.':'');
  }
  if(showPreview&&(!atlas||pending.report.changed!==false&&pending.item.visible&&!atlasPreviewShown)){
   if(!atlas)pending.item.previewLod=$('tool-lod').value;
   await getRoom().addItem(pending.item,[...getProject().assets,...pending.assets]);
   atlasPreviewShown=atlas;
   $('tool-lod-field').hidden=atlas;
  }
  return pending;
 }
 function restoreAtlasPreview(){
  const item=getProject().items.find(row=>row.id===identity);
  return item&&getRoom().addItem(item,getProject().assets);
 }
 $('tool-size').onchange=()=>{
  if(operation!=='atlas')return;
  pending=null;pendingKey=null;inspection=null;
  clearAtlasPreview();
  $('tool-report').textContent='';
  $('tool-status').textContent='';
  $('tool-apply').disabled=false;
  if(atlasPreviewShown)return processTool('Restoring original texture…',async()=>{
   await restoreAtlasPreview();
   atlasPreviewShown=false;
  });
 };
 $('tool-preview').onclick=()=>processTool('Building preview…',async()=>{
  const result=await build(true);
  $('tool-status').textContent=operation==='atlas'&&result.report.changed===false?(result.report.reason||'This atlas already matches the requested layout.'):'Preview ready. Apply changes to keep it.';
 });
 $('tool-lod').onchange=()=>processTool('Loading preview detail…',async()=>{if(!pending)return;pending.item.previewLod=$('tool-lod').value;await getRoom().addItem(pending.item,[...getProject().assets,...pending.assets]);});
 $('tool-apply').onclick=()=>processTool('Applying changes…',async()=>{
  const result=await build(false),atlas=operation==='atlas';
  if(atlas&&result.report.changed===false){
   $('tool-status').textContent=result.report.reason||'This atlas already matches the requested layout.';
   return;
  }
  if(!atlas)delete result.item.previewLod;
  $('tool-loading-text').textContent='Updating clothing preview…';
  await apply(result);
  pending=null;pendingKey=null;atlasPreviewShown=false;
  dialog.close();
  toast(atlas?'Texture atlas applied. Undo is available in Clothing tools.':result.report?.errors?.some(error=>!error.targetMet)?'Changes applied. Some triangle targets could not be reached while protecting seams and skinning. Undo is available in Clothing tools.':'Clothing changes applied. Undo is available in Clothing tools.');
 });
 $('tool-close').onclick=()=>{if(!running)dialog.close();};
 dialog.addEventListener('cancel',event=>{if(running)event.preventDefault();});
 dialog.addEventListener('close',()=>{
  const project=getProject();
  const item=project.items.find(row=>row.id===identity);
  if(item&&(operation==='atlas'?atlasPreviewShown:pending))void task(()=>getRoom().addItem(item,project.assets));
  pending=null;pendingKey=null;identity=null;atlasPreviewShown=false;
 });
 $('tool-undo').onclick=()=>task(async()=>{
  const item=current();
  if(!item?.nativeUndo)return;
  const atlas=item.toolReport?.operation==='atlas';
  const preserveOutfit=atlas||isTextureVariationEdit(item);
  const prior=preserveOutfit?{...item.nativeUndo,visible:item.visible,keepEquipped:item.keepEquipped}:item.nativeUndo;
  if(preserveOutfit)document.dispatchEvent(new Event('clothroom-history-checkpoint'));
  getProject().items[getProject().items.indexOf(item)]=prior;
  await refreshEditedItem(prior,preserveOutfit,atlas);
 });
 $('variation-copy').onclick=()=>task(async()=>{
  const item=current();
  if(!item?.nativeSource)return;
  identity=item.id;
  try{await apply(await request('add-variation',{template:item.nativeTextureSource}));}
  finally{identity=null;}
 });
 const isArchive=file=>/\.(zip|7z|rar)$/i.test(file.name);
 const addTextureFiles=async files=>{
  const item=current();
  if(!item?.nativeSource)throw Error('Select native clothing before adding texture variations.');
  const images=[];
  for(const file of files){
   if(isArchive(file)){
    const archive=await upload(file);
    const contents=await api('import-archive',{id:archive.id,name:archive.name});
    const textures=(contents.assets||[]).filter(isTextureImage);
    if(!textures.length)throw Error(file.name+' has no supported texture images.');
    images.push(...textures);
   }else images.push(await upload(file));
  }
  await addTextureRecords(images,item.id);
 };
 const addTextureRecords=async (images,itemId)=>{
  const project=getProject(),item=project.items.find(row=>row.id===itemId);
  if(!item?.nativeSource)throw Error('The clothing piece for this drop is no longer available.');
  identity=item.id;
  let skipped=0;
  try{
   for(const source of images){
    const image=await c.normalizeImportedTexture(source);
    remember(image);
    try{
     await apply(await request('add-variation',{template:getProject().items.find(row=>row.id===itemId)?.nativeTextureSource,image:image.id,imageName:image.name}));
    }catch(error){
     if(!error.message.startsWith('Use a color texture for this slot. Material map:'))throw error;
     skipped++;
    }
   }
   if(skipped)toast('Skipped '+skipped+' material '+(skipped===1?'map':'maps')+'. Texture slots use color images.');
  }finally{identity=null;}
 };
 $('variation-add').onclick=()=>choose(textureAccept+',.zip,.7z,.rar',addTextureFiles,true);
 textureDrop.addEventListener('dragover',event=>{
  if(!event.dataTransfer.types.includes('Files'))return;
  event.preventDefault();event.stopPropagation();
  event.dataTransfer.dropEffect=addTextures.disabled?'none':'copy';
  textureDrop.classList.toggle('is-dragging',!addTextures.disabled);
 });
 textureDrop.addEventListener('dragleave',event=>{
  if(!(event.relatedTarget instanceof Node)||!textureDrop.contains(event.relatedTarget))textureDrop.classList.remove('is-dragging');
 });
 window.addEventListener('drop',()=>textureDrop.classList.remove('is-dragging'),true);
 textureDrop.addEventListener('drop',event=>{
  if(!event.dataTransfer.types.includes('Files'))return;
  event.preventDefault();event.stopPropagation();
  if(addTextures.disabled)return;
  const drop=collectTextureDrop(event.dataTransfer);
  if(!drop){toast('Drop texture images, folders, or ZIP, RAR and 7z archives here.');return;}
  const itemId=current()?.id;
  task(()=>readTextureDrop(drop.files,drop.snapshot,{choose,upload,api},addTextureFiles,records=>addTextureRecords(records,itemId)),'Saving texture variations…');
 });
 function removeVariation(itemId,variation){
  return task(async()=>{
   const item=getProject().items.find(row=>row.id===itemId);
   const variations=item?nativeVariations(item):[];
   if(!variation||!variations.some(asset=>asset.id===variation.id&&asset.name===variation.name))throw Error('This texture variation is no longer available.');
   identity=itemId;
   try{await apply(await request('remove-variation',{variation:variation.id,variationName:variation.name}));}
   finally{identity=null;}
  },'Removing texture variation…');
 }
 $('variation-delete').onclick=()=>{
  const item=current();
  if(item)removeVariation(item.id,nativeVariations(item)[$('texture-variation').selectedIndex]);
 };
 function replaceVariation(itemId,variation){
  return choose(textureAccept,async ([file])=>{
   const item=getProject().items.find(row=>row.id===itemId);
   if(!item||!nativeVariations(item).some(asset=>asset.id===variation.id&&asset.name===variation.name))throw Error('This texture variation is no longer available.');
   const image=await upload(file);
   identity=itemId;
   try{await apply(await request('replace-variation',{variation:variation.id,variationName:variation.name,image:image.id,imageName:image.name}));}
   finally{identity=null;}
  },false);
 }
 return {removeVariation,replaceVariation};
}
