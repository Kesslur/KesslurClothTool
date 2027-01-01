import {linkComparisonCameras} from './comparison_camera.js';
import * as T from 'three';
import {DressingRoom} from './scene.js';
import {previewCompanions,inspectionProject} from './preview_companions.js';
import {reductionPlans} from './advanced.js';
import {progressUI,workProgress,projectProgress,backgroundWorkers} from './work_progress.js';

const componentFromSource=item=>(item.sourceName||'').split('^').pop().match(/^(p_head|p_eyes|p_ears|p_lwrist|p_rwrist|head|berd|hair|uppr|lowr|hand|feet|teef|accs|task|decl|jbib)_/i)?.[1].toLowerCase();
const optimizable=new Set(['geometry','lods','low-lod','mesh']);
export function repairActions(issues){return [...new Set(issues.map(issue=>optimizable.has(issue.code)?'optimize':issue.code==='texture-size'?'textures':issue.code==='gender'?'gender':issue.code==='category'?'category':null).filter(Boolean))];}
export function canAutomaticallyRepair(item,issue){
 if(!item?.nativeSource)return false;
 const [action]=repairActions([issue]);
 if(action==='category')return !!componentFromSource(item);
 if(action==='optimize')return !item.clothSource;
 return !!action;
}
// Every accepted step must reduce the findings or improve their measured overages.
function improvesFindings(item,before,after,originalFindings,force){
 const codes=new Set(before.filter(issue=>canAutomaticallyRepair(item,issue)).map(issue=>issue.code));
 const count=issues=>issues.filter(issue=>codes.has(issue.code)).length;
 if(after.filter(issue=>issue.severity==='error').length>originalFindings.filter(issue=>issue.severity==='error').length)return false;
 if(after.length<originalFindings.length&&count(after)<count(before))return true;
 if(!force||after.length!==originalFindings.length||count(after)!==count(before))return false;
 const metric=issue=>issue.message.split('(')[0].replace(/[0-9,]+/g,'');
 const previous=new Map(before.filter(issue=>codes.has(issue.code)&&Number.isFinite(issue.actual)).map(issue=>[metric(issue),issue.actual-issue.target]));
 const measured=after.filter(issue=>codes.has(issue.code)&&Number.isFinite(issue.actual));
 return measured.length===previous.size&&measured.every(issue=>issue.actual-issue.target<=previous.get(metric(issue)))&&measured.some(issue=>issue.actual-issue.target<previous.get(metric(issue)));
}
export function setupExportRepairs(c,{report,refresh,onApplied,onIgnore,archiveExhausted,archivedRepairs,carryManualIgnores,onBatchReview,getCategory,matchesCategory,filterReport=result=>result}){
 const {$,getProject,setProject,api,task,rebuild,changed,toast}=c,dialog=$('export-dialog');
 const panel=document.createElement('section');panel.id='export-repair-review';panel.hidden=true;
 panel.innerHTML='<header class="repair-heading"><button id="repair-back" type="button">&larr; Back to checks</button><div><h3 id="repair-name">Review a repair</h3><p id="repair-counter" class="helper"></p></div></header><details class="repair-options"><summary>Preview and assignment options</summary><div class="repair-assignment"><label>Gender<select id="repair-gender"><option value="male">Male</option><option value="female">Female</option></select></label><label>Category<select id="repair-category"></select></label><label>Preview detail<select id="repair-lod"><option value="High">High</option><option value="Medium">Medium</option><option value="Low">Low</option></select></label></div></details><div class="repair-comparison"><section><h4>Original</h4><div id="repair-original-view" class="repair-viewport"><div class="repair-view-loading" id="repair-original-loading"></div></div><p id="repair-original-stats" class="helper"></p></section><section><h4>Proposed fix</h4><div id="repair-fixed-view" class="repair-viewport"><div class="repair-view-loading" id="repair-fixed-loading"></div></div><p id="repair-fixed-stats" class="helper"></p></section></div><p id="repair-result" role="status"></p><div class="button-row"><button id="repair-prev">Previous item</button><button id="repair-next">Next item</button><button id="repair-ignore">Ignore this item</button><button id="repair-rebuild">Rebuild proposal</button></div><div class="button-row repair-apply-row"><button id="repair-apply" class="primary">Apply this fix</button><button id="repair-apply-all">Fix recommended issues</button></div>';
 $('guided-export').after(panel);
 const categories={head:'Head',berd:'Mask',hair:'Hair',uppr:'Arms / torso',lowr:'Pants',hand:'Bag',feet:'Shoes',teef:'Neck accessory',accs:'Undershirt',task:'Vest',decl:'Decal',jbib:'Top / jacket',p_head:'Hat',p_eyes:'Glasses',p_ears:'Earrings',p_lwrist:'Watch',p_rwrist:'Bracelet'};
 $('repair-category').replaceChildren(...Object.entries(categories).map(([value,label])=>new Option(label,value)));
 let ids=[],index=0,pending=null,baseline=null,views=null,working=false,syncing=false,reviewScroll=0,reviewItem=null;
 function fingerprint(project){return JSON.stringify({...project,assets:undefined,items:project.items.map(item=>Object.fromEntries(Object.entries(item).filter(([key])=>!['thumbnail','thumbnailKey','thumbnailVersion','thumbnailError','thumbnailAppearance'].includes(key))))});}
 let retryProjectId;
 const attempted=new Map();
 function repairState(item){
  return JSON.stringify([item.nativeSource,item.sourceResource,item.nativeRevision,item.nativeTextureSource,
   item.disabledVariations,item.textureVariations,item.texture,item.colour,item.fit,item.meshEdits,item.clothSource,item.gender,item.component]);
 }
 const findingKey=issue=>JSON.stringify([issue.code,issue.message]);
 function remembered(item){
  if(retryProjectId!==getProject().id){retryProjectId=getProject().id;attempted.clear();}
  const state=repairState(item),entry=attempted.get(item.id);
  if(entry?.state===state)return entry;
  const replacement={state,findings:new Set()};
  attempted.set(item.id,replacement);
  return replacement;
 }
 function canRetry(item,issue){
  if(!canAutomaticallyRepair(item,issue))return false;
  const previous=retryProjectId===getProject().id&&attempted.get(item.id);
  return !previous||!previous.findings.has(findingKey(issue))||previous.state!==repairState(item);
 }
 const itemIssues=(result,id)=>result?.issues.filter(issue=>issue.item===id)||[];
 const itemsWithIssues=result=>[...new Set((result?.issues||[]).filter(issue=>issue.item).map(issue=>issue.item))];
 function controls(value){working=value;for(const button of panel.querySelectorAll('button,select'))button.disabled=value;if(value)$('export-fix-safe').disabled=$('export-fix-all').disabled=true;for(const close of dialog.querySelectorAll('[data-close]'))close.disabled=value;for(const id of ['export-deep-check','download-fivem','download-project','export-fix-undo','export-next','export-skip'])if($(id))$(id).disabled=value;panel.setAttribute('aria-busy',String(value));if(!value){$('repair-prev').disabled=index<=0;$('repair-next').disabled=index>=ids.length-1;$('repair-apply').disabled=!pending;}}
 function loading(side,label,done=0,total=1){const host=$('repair-'+side+'-loading');host.hidden=false;progressUI(host,label,done,total);}
 function stats(value){if(!value?.levels)return 'Preview only';return ['High','Medium','Low'].map(level=>{const row=value.levels['DrawableModels'+level];return level+': '+(row?.triangles||0).toLocaleString()+' triangles / '+(row?.vertices||0).toLocaleString()+' vertices';}).join(' · ');}
 function merge(project,result){const next={...project,items:[...project.items],assets:[...project.assets]},at=next.items.findIndex(item=>item.id===result.item.id);if(at<0)throw Error('This item was removed.');next.items[at]=result.item;for(const asset of result.assets)if(!next.assets.some(a=>a.id===asset.id&&a.name===asset.name&&a.resourceName===asset.resourceName))next.assets.push(asset);return next;}
 async function viewsFor(gender){
  if(!views){views={};for(const side of ['original','fixed']){const view=new DressingRoom($('repair-'+side+'-view'),()=>{},{deferEnvironment:true});view.playing=false;view.dark(true);view.controls.enableDamping=false;views[side]=view;view.nativePreview=(asset,item,records,options={})=>api('native-preview',{id:asset.id,component:item?.component,name:asset.name,resource:asset.resourceName||null,gender:item.gender||gender,assets:previewCompanions(asset,item,records),variation:item.nativeTextureSource||null,lod:item.previewLod||'High',cloth:item.clothSource||null},false,options);view.renderer.setAnimationLoop(()=>{if(dialog.open&&!panel.hidden)view.tick();});}linkComparisonCameras(Object.values(views),()=>dialog.open&&!panel.hidden);}
  const defaults=await api('appearance-defaults');
  await Promise.all(Object.entries(views).map(async([side,view])=>{if(view.repairGender===gender)return;loading(side,'Loading '+gender+' body',0,2);const body=await api('body-character',{gender,parts:defaults[gender]});await view.loadCharacter(body,[body]);view.setBodyPose({});view.dark(true);view.repairGender=gender;}));return views;
 }
 async function draw(original,proposal,assets){
  const gender=proposal.gender||original.gender||getProject().gender||'male',pair=await viewsFor(gender),lod=$('repair-lod').value;
  await Promise.all(Object.entries(pair).map(async([side,view])=>{for(const id of [...view.items.keys()])view.removeItem(id);loading(side,'Loading clothing',1,2);const candidate={...(side==='original'?original:proposal),id:'repair-comparison',gender,visible:true,previewLod:lod};await view.addItem(candidate,assets);view.syncBaseOutfit([candidate]);view.groundCharacter();view.frameDirty=true;$('repair-'+side+'-loading').hidden=true;}));
  const box=pair.original.itemBounds('repair-comparison'),center=box.getCenter(new T.Vector3()),size=box.getSize(new T.Vector3()),distance=Math.max(.7,Math.max(size.y,size.x)*2.3);
  for(const view of Object.values(pair)){view.controls.target.set(0,center.y,0);view.camera.position.set(0,center.y+.03,-distance);view.controls.update();view.frameDirty=true;view.renderer.render(view.scene,view.camera);}
 }
 async function propose(project,id,issues,overrides={},signal=null,reportStep=null,originalFindings=issues,force=false){
  const original=project.items.find(item=>item.id===id);
  let item=original&&structuredClone(original),candidate={...project,items:project.items.map(row=>row===original?item:row)};if(!item)throw Error('This item no longer exists.');
  const tool=(body,stage)=>{
   signal?.throwIfAborted();reportStep?.(stage);
   return api('native-tool',{...body,project:inspectionProject(body.project,item,{forTool:true})},false,{signal,progress:reportStep?state=>reportStep(state.label==='Preparing request'?stage:state.label):!signal});};
  const actions=repairActions(issues),notes=[];let altered=false;
  if(actions.includes('gender')){const suggestion=await api('import-gender',{item,fallback:project.gender||'male'});item.gender=suggestion.gender;notes.push('Suggested '+suggestion.gender+' ('+suggestion.confidence+' confidence)');altered=true;}
  if(actions.includes('category')){const component=componentFromSource(item);if(component){item.component=component;altered=true;}}
  for(const [key,value]of Object.entries(overrides))if(value&&item[key]!==value){item[key]=value;altered=true;if(key==='component'){item.componentOverride=true;item.forceNew=true;}}
  if(item.component)item.slot=({jbib:'tops',uppr:'tops',lowr:'legs',feet:'feet'})[item.component]||'accessories';
  if(!item.nativeSource)throw Error('This model needs native conversion. No automatic conversion is applied.');
  async function repairStage(label,run){
   try{await run();}
   catch(error){
    if(!force||signal?.aborted||error.code==='storage-full')throw error;
    notes.push(label+': '+error.message);
   }
  }
  if(actions.includes('optimize'))await repairStage('Model repair',async()=>{
   const inspection=await tool({project:candidate,item:id,action:'inspect',includeAtlas:false,regenerateLods:true,force},'Inspecting model'),high=inspection.levels.DrawableModelsHigh;
   const budget=Math.min(10000,Math.max(1,Math.floor(high.triangles*Math.min(1,10000/Math.max(1,high.vertices)))));
   if(item.clothSource||inspection.clothTopology)notes.push('Geometry kept: cloth physics requires its original topology.');
   else {reportStep?.('Planning detail levels');const plans=await reductionPlans(inspection,budget,true,{mediumRatio:.35,rigidArmor:item.rigProfile==='psk-armor',force,signal,progress:reportStep?(step,done,total)=>reportStep(step+' '+done+'/'+total):undefined}),result=await tool({project:candidate,item:id,action:'optimize',signature:inspection.signature,...plans,generateLods:true,force},'Building detail levels');if(result.report.changed!==false){candidate=merge(candidate,result);item=candidate.items.find(i=>i.id===id);altered=true;}else notes.push('No further safe changes are available for this item.');
   if(result.report.errors?.some(error=>!error.targetMet))notes.push('Some reduction targets could not be reached while protecting seams and skin weights.');}
  });
  if(actions.includes('textures'))await repairStage('Texture repair',async()=>{
   const selected=issues.filter(issue=>issue.code==='texture-size');
   const textureTargets=selected.every(issue=>issue.textureName)?Object.fromEntries(
    [...selected].sort((a,b)=>Number(!!b.retryBC7)-Number(!!a.retryBC7)).map(issue=>[issue.textureName,issue.retryBC7?'bc7-mips':'repair'])):null;
   const result=await tool({project:candidate,item:id,action:'texture-optimize',removeUnused:false,findingsOnly:true,force,textureTargets},'Repairing textures');if(result.report.changed!==false){candidate=merge(candidate,result);item=candidate.items.find(i=>i.id===id);altered=true;}else notes.push('No further safe changes are available for this item.');if(result.report.preserved?.length)notes.push(...result.report.preserved.map(texture=>texture.name+': '+texture.reason));});
  if(!altered)return {project:candidate,item,changed:false,noAutomaticGain:true,notes:[...notes,'The remaining findings need manual editing or can be ignored. This optimizer cannot safely remove more detail without damaging seams, skin weights, or protected texture maps.']};
  // One undo takes this item back past the complete combined proposal.
  item.nativeUndo=structuredClone(original);delete item.nativeUndo.nativeUndo;
  signal?.throwIfAborted();
  reportStep?.('Rechecking repaired item');
  const checked=await api('pack-review-model',{project:inspectionProject(candidate,item,{forTool:true}),item:id,reviewFindings:!!signal},false,{progress:!signal,signal});
  if(signal){
   if(!improvesFindings(original,issues,checked.findings,originalFindings,force)){
    return {changed:false,noAutomaticGain:true,notes:[...notes,'The proposed changes did not clear a recommendation. Use Review & fix to inspect this item.']};
   }
   return {item,assets:candidate.assets.slice(project.assets.length),changed:true,notes,findings:checked.findings};
  }
  const after=await api('pack-review',{project:candidate});item.exportRepairStatus={source:item.nativeSource,remaining:itemIssues(after,id).map(issue=>issue.code)};return {project:candidate,item,changed:true,notes,remaining:itemIssues(after,id),report:after};
 }
 async function prepare(overrides={}){
  pending=null;baseline=structuredClone(getProject());const id=ids[index],original=baseline.items.find(item=>item.id===id);if(!original)return;
  $('repair-name').textContent=original.name;$('repair-counter').textContent='Item '+(index+1)+' of '+ids.length;$('repair-result').textContent='Building a proposed fix…';for(const side of ['original','fixed'])loading(side,'Preparing comparison');
  const result=await propose(baseline,id,itemIssues(report(),id),overrides);
  $('repair-gender').value=result.item.gender||baseline.gender||'male';$('repair-category').value=result.item.component||'';
  const before=await api('pack-review-model',{project:baseline,item:id}),after=result.changed?await api('pack-review-model',{project:result.project,item:id}):before;
  const activeBytes=(project,item)=>{const ids=new Set([item.nativeSource,item.nativeTextureSource,item.texture]);for(const asset of project.assets)if(asset.name.toLowerCase().endsWith('.ytd')&&(asset.resourceName||null)===(item.sourceResource||null)&&new RegExp('(?:^|\\^)'+(item.component||'').replace('p_','p_')+'_diff_'+String(item.sourceDrawable??0).padStart(3,'0')+'_','i').test(asset.name))ids.add(asset.id);return [...ids].reduce((sum,id)=>sum+(project.assets.find(a=>a.id===id)?.size||0),0);};const oldBytes=activeBytes(baseline,original),newBytes=activeBytes(result.project,result.item),delta=oldBytes?(newBytes-oldBytes)/oldBytes*100:0;let size=$('repair-size-change');if(!size){size=document.createElement('p');size.id='repair-size-change';$('repair-fixed-stats').after(size);}size.textContent=oldBytes&&newBytes?`${delta>0?'+':''}${delta.toFixed(1)}% asset size (${(oldBytes/1048576).toFixed(2)} → ${(newBytes/1048576).toFixed(2)} MB)`:'Size comparison unavailable';size.className=delta>0?'size-increase':'size-decrease';$('repair-original-stats').textContent=stats(before);$('repair-fixed-stats').textContent=stats(after);
  await draw(original,result.item,result.project.assets);
  for(const [side,view]of Object.entries(views)){const sizes=new Set();view.items.get('repair-comparison')?.traverse(mesh=>{if(!mesh.isMesh)return;for(const material of Array.isArray(mesh.material)?mesh.material:[mesh.material]){const image=material.map?.image,width=image?.naturalWidth||image?.width,height=image?.naturalHeight||image?.height;if(width&&height)sizes.add(width+'×'+height);}});if(sizes.size)$('repair-'+side+'-stats').textContent+=' · Diffuse maps: '+[...sizes].join(', ');}
  if(result.changed)pending=result;
  else if(result.noAutomaticGain&&archiveExhausted(getProject(),itemIssues(report(),id)))changed();
  $('repair-result').textContent=[...result.notes,result.changed?(result.remaining.length?result.remaining.length+' findings still need attention.':'Recheck passed for this item.'):''].filter(Boolean).join(' ');let remaining=$('repair-remaining');if(!remaining){remaining=document.createElement('details');remaining.id='repair-remaining';$('repair-result').after(remaining);}remaining.replaceChildren();remaining.hidden=!result.remaining?.length;if(result.remaining?.length){const summary=document.createElement('summary');summary.textContent='Remaining findings ('+result.remaining.length+')';const list=document.createElement('ul');for(const issue of result.remaining){const line=document.createElement('li');line.textContent=issue.message.replace(original.name+': ','');list.append(line);}remaining.append(summary,list);}
 }
 async function perform(fn,{reuseReview=false}={}){if(working||c.getBusy())return;controls(true);try{await task(async()=>{let result;try{result=await fn();}catch(error){pending=null;$('repair-result').textContent=error.message;for(const side of ['original','fixed']){const host=$('repair-'+side+'-loading');progressUI(host,'Preview unavailable',0,1);}throw error;}finally{await refresh(reuseReview?result:undefined);}});}finally{controls(false);}}
 function open(id){
  const scroll=dialog.querySelector('.export-scroll');
  reviewScroll=scroll.scrollTop;reviewItem=id;
  ids=itemsWithIssues(report());index=Math.max(0,ids.indexOf(id));
  panel.hidden=false;$('guided-export').hidden=true;$('repair-lod').value='High';
  panel.querySelector('.repair-options').open=false;
  scroll.scrollTop=0;$('repair-back').focus();
  return perform(()=>prepare());
 }
 function back(){
  if(working||panel.hidden)return;
  backAfterBatch();pending=null;
 }
 async function commit(project){
  const previous=getProject();
  setProject(project);
  try{await rebuild();}catch(error){setProject(previous);throw error;}
  onApplied?.(previous);
  changed();
 }
 async function applyAll({alreadyInspected=false,inspectionNotes=[],category=getCategory(),force=false}={}){return perform(async()=>{
  backAfterBatch();
  const controller=new AbortController(),{signal}=controller;
  const cancel={label:'Cancel',disabled:false,run:()=>{
   controller.abort();cancel.disabled=true;cancel.label='Canceling…';
   job.update(completed,'Canceling batch');
  }};
  let completed=0,total=100,batchFailure=null;
  const textureBatch=category==='textures';
  const job=projectProgress(force?'Force fixing project':'Fixing project',total,cancel,{percentFirst:true});
  $('export-repair-summary').hidden=true;
  if($('export-repair-details'))$('export-repair-details').hidden=true;
  function progress(value,label){if(!signal.aborted){completed=value;job.update(value,label,total);}}
  progress(0,'Preparing repairs');
  try{const original=structuredClone(getProject());let candidate=structuredClone(original),failures=[...inspectionNotes],applied=0;
  let currentReport=await api('pack-review',{project:candidate});
  async function inParallel(items,label,start,span,run,onResult,weights){
   let next=0,done=0,finishedFindings=0;
   const outcomes=new Array(items.length);
   const active=new Map();
   function update(){
    const oldest=active.values().next().value;
    const elapsed=oldest?Math.floor((performance.now()-oldest.updated)/1000):0;
    const detail=oldest?oldest.name+' · '+oldest.stage+(elapsed>=5?' ('+elapsed+'s in this step)':''):label;
    progress(weights?finishedFindings*.99:start+span*done/Math.max(1,items.length),detail);
   }
   update();
   const ticker=setInterval(update,1000);
   async function worker(){
    while(!signal.aborted&&next<items.length){
     const index=next++;
     const state={name:items[index].name,stage:'Preparing item',updated:performance.now()};
     active.set(index,state);
     update();
     try{outcomes[index]=await run(items[index],stage=>{
      if(stage===state.stage)return;
      state.stage=stage;state.updated=performance.now();update();
     });}
     catch(error){
      outcomes[index]={error:error.message};
      if(error.code==='storage-full'&&!signal.aborted){
       batchFailure=error;
       cancel.disabled=true;
       job.update(completed,'Workspace drive is full');
       controller.abort();
      }
     }
     active.delete(index);done++;
     if(weights)finishedFindings+=weights.get(items[index].id);
     if(!signal.aborted)onResult?.(outcomes[index]);
     update();
    }
   }
   try{await Promise.all(Array.from({length:Math.min(backgroundWorkers,items.length)},worker));}
   finally{clearInterval(ticker);}
   if(batchFailure)throw batchFailure;
   return outcomes;
  }
  if((!alreadyInspected||force)&&!signal.aborted){
   const missing=new Set(currentReport.pendingModelIds);
   const models=candidate.items.filter(item=>missing.has(item.id));
   if(models.length){
    const results=await inParallel(models,'Checking '+models.length+' models before repair',0,0,item=>api('pack-review-model',{project:inspectionProject(candidate,item),item:item.id},false,{progress:false,signal}));
    signal.throwIfAborted();
    for(const [index,result]of results.entries())if(typeof result?.error==='string')failures.push({item:models[index].id,note:models[index].name+': '+result.error});
    currentReport=await api('pack-review',{project:candidate});
   }
  }
  signal.throwIfAborted();
  const visible=filterReport(currentReport).issues.filter(issue=>matchesCategory(category,issue));
  const deduplicate=visible.some(issue=>issue.code==='duplicate-records');
  const manifestResources=visible.filter(issue=>issue.code==='missing-manifest').map(issue=>issue.resource);
  if(deduplicate||manifestResources.length)candidate=(await api('pack-review-fix',{project:candidate,deduplicate,manifestResources})).project;
  // Keep the first claimant in its slot and export later claimants as new drawables.
  const movedDrawables=new Set(force?visible.filter(issue=>issue.code==='duplicate-index').map(issue=>issue.item):[]);
  if(movedDrawables.size)candidate.items=candidate.items.map(item=>movedDrawables.has(item.id)?{...item,forceNew:true}:item);
  const originalFindings=new Map();
  for(const issue of currentReport.issues){
   if(!originalFindings.has(issue.item))originalFindings.set(issue.item,[]);
   originalFindings.get(issue.item).push(issue);
  }
  const findings=new Map();
  const retries=force?archivedRepairs(candidate,currentReport.issues):[];
  for(const issue of [...visible,...retries]){
   if(!issue.item)continue;
   if(!findings.has(issue.item))findings.set(issue.item,[]);
   findings.get(issue.item).push(issue);
  }
  for(const item of candidate.items){
   if(findings.has(item.id))findings.set(item.id,findings.get(item.id).filter(issue=>force?canAutomaticallyRepair(item,issue):canRetry(item,issue)));
  }
  const repairs=candidate.items.filter(item=>findings.get(item.id)?.length);
  // Proposals read the same snapshot. Each native edit gets its own resource scope.
  const textureWeights=textureBatch?new Map(repairs.map(item=>[
   item.id,findings.get(item.id).filter(issue=>canAutomaticallyRepair(item,issue)).length,
  ])):null;
  if(textureWeights)total=Math.max(1,[...textureWeights.values()].reduce((sum,count)=>sum+count,0));
  onBatchReview(currentReport);
  async function repairItem(item,step){
   const scoped=inspectionProject(candidate,item,{forTool:true});
   const first=await propose(scoped,item.id,findings.get(item.id),{},signal,step,originalFindings.get(item.id),force);
   if(!first.changed)return first;
   let result=first,project=merge(scoped,first);
   while(true){
    const remaining=filterReport({issues:result.findings}).issues.filter(issue=>matchesCategory(category,issue)&&canAutomaticallyRepair(result.item,issue));
    if(!remaining.length)return result;
    step('Checking for further automatic fixes');
    let next;
    try{next=await propose(project,item.id,remaining,{},signal,step,result.findings,force);}
    catch(error){
     if(signal.aborted||error.code==='storage-full')throw error;
     return {...result,followupError:error.message};
    }
    if(!next.changed)return {...result,exhausted:remaining,notes:next.notes};
    next.item.nativeUndo=first.item.nativeUndo;
    project=merge(project,next);
    result={...next,assets:[...result.assets,...next.assets]};
   }
  }
  const results=await inParallel(repairs,'Repairing clothing',0,98,repairItem,result=>{
   if(result.changed)onBatchReview(currentReport,result);
  },textureWeights);
  signal.throwIfAborted();
  const repaired=new Map();
  for(const [index,result]of results.entries()){
   if(result.changed){repaired.set(result.item.id,result.item);candidate.assets.push(...result.assets);applied++;
    if(result.followupError||result.exhausted?.length)failures.push({item:repairs[index].id,note:repairs[index].name+': '+(result.followupError||result.notes.join(' '))});
   }
   else failures.push({item:repairs[index].id,note:repairs[index].name+': '+(result.error||result.notes.join(' '))});
  }
  candidate.items=candidate.items.map(item=>repaired.get(item.id)||item);
  progress(textureBatch?completed:98,'Checking remaining findings');
  const remaining=await api('pack-review',{project:candidate});
  const unresolved=new Map();
  for(const issue of remaining.issues){
   if(!repaired.has(issue.item))continue;
   if(!unresolved.has(issue.item))unresolved.set(issue.item,[]);
   unresolved.get(issue.item).push(issue.code);
  }
  for(const item of repaired.values())item.exportRepairStatus={source:item.nativeSource,remaining:unresolved.get(item.id)||[]};
  signal.throwIfAborted();
  cancel.disabled=true;
  progress(textureBatch?completed:99,'Applying repairs');
  const exhaustedByItem=new Map();
  for(const [index,result] of results.entries()){
   const exhausted=result.exhausted||(result.noAutomaticGain?findings.get(repairs[index].id):null);
   if(!exhausted?.length)continue;
   exhaustedByItem.set(repairs[index].id,new Set(exhausted.map(findingKey)));
   const entry=remembered(result.changed?result.item:repairs[index]);
   for(const issue of exhausted)entry.findings.add(findingKey(issue));
  }
  carryManualIgnores(original,candidate,remaining.issues);
  const archived=archiveExhausted(candidate,remaining.issues.filter(issue=>exhaustedByItem.get(issue.item)?.has(findingKey(issue))));
  const metadataChanged=JSON.stringify(original.assets)!==JSON.stringify(candidate.assets);
  if(applied||metadataChanged||movedDrawables.size||archived)await commit(candidate);
  const activeFindings=filterReport(remaining).issues;
  const warnings=activeFindings.filter(issue=>issue.severity!=='error').length;
  pending=null;
  const remainingText=(activeFindings.length-warnings)+' problems and '+warnings+' recommendations remain.';
  const text=[applied?'Applied fixes to '+applied+(applied===1?' item.':' items.'):'',
   metadataChanged&&!applied?'Updated pack files.':'',
   movedDrawables.size?'Assigned '+movedDrawables.size+' conflicting '+(movedDrawables.size===1?'item':'items')+' to new drawable slots.':'',
   archived?'Recommendations with no further automatic fixes moved to Ignored.':'',
   !applied&&!metadataChanged&&!movedDrawables.size&&!archived?'No additional recommended fixes applied.':'',remainingText].filter(Boolean).join(' ');
  $('repair-result').textContent=text;
  const summary=$('export-repair-summary');
  summary.hidden=false;
  summary.textContent=text;
  let detail=$('export-repair-details');
  if(!detail){
   detail=document.createElement('details');detail.id='export-repair-details';
   summary.after(detail);
  }
  detail.hidden=true;
  detail.open=false;
  const heading=document.createElement('summary');
  const list=document.createElement('ul');
  for(const {item,note} of failures){const entry=document.createElement('li');entry.dataset.item=item;entry.textContent=note;list.append(entry);}
  detail.replaceChildren(heading,list);
  job.finish();toast(text);backAfterBatch();return remaining;}catch(error){
   if(error.code==='storage-full'){
    const summary=$('export-repair-summary');
    summary.hidden=false;
    summary.textContent=error.message+' The batch was stopped before applying edits.';
    if($('export-repair-details'))$('export-repair-details').hidden=true;
    toast(summary.textContent);
   }else if(!signal.aborted)throw error;
   else toast('Repairs canceled. Your pack is unchanged.');
  }finally{onBatchReview(null);job.close();}
 },{reuseReview:true});}
 function backAfterBatch(){
  if(panel.hidden)return;
  panel.hidden=true;$('guided-export').hidden=false;
  dialog.querySelector('.export-scroll').scrollTop=reviewScroll;
  const reviewButton=dialog.querySelector(`[data-repair-item="${CSS.escape(reviewItem)}"] .issue-actions button`);
  (reviewButton||$('export-fix-safe')).focus({preventScroll:true});
  reviewItem=null;
 }
 $('repair-back').onclick=back;$('repair-prev').onclick=()=>{index--;perform(()=>prepare());};$('repair-next').onclick=()=>{index++;perform(()=>prepare());};
 $('repair-rebuild').onclick=()=>perform(()=>prepare({gender:$('repair-gender').value,component:$('repair-category').value}));
 for(const id of ['repair-gender','repair-category'])$(id).onchange=()=>{pending=null;$('repair-apply').disabled=true;$('repair-result').textContent='Selection changed. Rebuild the proposal to preview it before applying.';};
 $('repair-lod').onchange=()=>perform(async()=>{if(!baseline)return;const original=baseline.items.find(item=>item.id===ids[index]);await draw(original,pending?.item||original,pending?.project.assets||baseline.assets);});
 $('repair-apply').onclick=()=>perform(async()=>{if(!pending)return;if(fingerprint(getProject())!==fingerprint(baseline))throw Error('The pack changed. Rebuild this proposal before applying.');await commit(pending.project);pending=null;await refresh();ids=itemsWithIssues(report());if(ids.length){index=Math.min(index,ids.length-1);await prepare();}else backAfterBatch();});
 $('repair-ignore').onclick=()=>{if(working)return;onIgnore?.(ids[index]);ids=itemsWithIssues(report());pending=null;if(ids.length){index=Math.min(index,ids.length-1);perform(()=>prepare());}else backAfterBatch();};
 $('repair-apply-all').onclick=applyAll;
 dialog.addEventListener('cancel',event=>{if(working||!panel.hidden){event.preventDefault();back();}});dialog.addEventListener('close',()=>{pending=null;panel.hidden=true;$('guided-export').hidden=false;});
 return {open,applyAll,canRetry,reset:back};
}
