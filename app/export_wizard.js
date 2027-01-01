import {createWorkflowGuide} from './workflow_guide.js';
import {saveThumbnail} from './thumbnail.js';
import {findPreviewAsset,inspectionProject} from './preview_companions.js';
import {thumbnailStamp,thumbnailItem,thumbnailAppearance} from './thumbnail_key.js';
import bundledProfiles from './export_profiles.json';
import {setupExportRepairs,canAutomaticallyRepair} from './export_repairs.js';
import {workProgress,projectProgress,backgroundWorkers} from './work_progress.js';
const tabs={all:'All issues',geometry:'Models & detail levels',textures:'Textures',assignments:'Assignments',files:'Missing files',conflicts:'Conflicts',other:'Other',ignored:'Ignored'};
const labels={geometry:'High-detail model is too heavy',lods:'Missing medium or low detail', 'low-lod':'Low-detail model needs reducing',mesh:'Model detail needs attention','texture-size':'Texture size or mipmaps need fixing',variations:'Too many texture variations',gender:'Gender needs assigning',category:'Clothing category needs assigning','missing-model':'Source model is missing','missing-file':'Local file is missing','missing-texture':'Texture dictionary is missing','check-embedded':'Check embedded textures','preview-model':'Convert this model for FiveM','duplicate-index':'Drawable index conflict','duplicate-records':'Duplicate file references',conflict:'Streamed filename conflict',resource:'Resource needs attention',dependency:'Server dependency'};
function group(issue){return ['geometry','lods','low-lod','mesh'].includes(issue.code)?'geometry':['texture-size','variations','missing-texture','check-embedded'].includes(issue.code)?'textures':['gender','category','preview-model'].includes(issue.code)?'assignments':['missing-file','missing-model'].includes(issue.code)?'files':['conflict','duplicate-records','duplicate-index','resource','missing-manifest'].includes(issue.code)?'conflicts':'other';}
function hash(value){let n=2166136261;for(let i=0;i<value.length;i++){n^=value.charCodeAt(i);n=Math.imul(n,16777619);}return (n>>>0).toString(16);}
export function setupExportWizard(c){
 const {$,getProject,setProject,api,task,changed,rebuild,toast,getRoom}=c,dialog=$('export-dialog');dialog.classList.add('export-wizard');
 const flow=createWorkflowGuide();
 flow.id='export-workflow-guide';
 $('export-workflow-placeholder').replaceWith(flow);
 function setStep(step){
  dialog.setAttribute('aria-label',step==='review'?'Review your pack':'Export your pack');
  for(const entry of flow.querySelectorAll('[data-workflow]')){
   if(entry.dataset.workflow===step)entry.setAttribute('aria-current','step');
   else entry.removeAttribute('aria-current');
  }
 }
 setStep('review');
 const checks=document.createElement('section');checks.id='guided-export';checks.innerHTML='<div class="export-review-overview"><div><p id="export-review-status" role="status"></p><p id="export-fix-counts" class="helper"></p></div></div><div id="export-issue-groups" role="tablist" aria-label="Issue categories"></div><p id="export-repair-summary" role="status" hidden></p><div id="export-review-issues"></div><div class="button-row wizard-footer"><button id="export-fix-safe">Fix recommended issues</button><button id="export-fix-all" title="Repair the entire pack with stronger geometry reduction and texture recompression.">Fix all issues</button><button id="export-deep-check">Check models & textures</button><button id="export-fix-undo" hidden>Undo fixes</button><button id="export-skip">Continue without fixes →</button><button id="export-next" class="primary">Continue →</button></div>';
 dialog.querySelector('.notice').before(checks);
 checks.querySelector('.export-review-overview').append($('check-pack'));
 const final=document.createElement('section');final.id='export-final';final.hidden=true;final.innerHTML='<div class="export-format-options" role="group" aria-label="Export format"><button data-export-format="fivem" aria-pressed="true"><b>FiveM pack</b><small>Ready-to-install server resources</small></button><button data-export-format="zip" aria-pressed="false"><b>Project ZIP</b><small>Editable project with all its assets</small></button></div><div id="export-target"><label class="field">Your FiveM game version<select id="export-game-version"><option value="">Select your version…</option></select></label><p id="export-preset-summary" class="helper"></p><p id="export-edition-note" class="helper"></p></div><details id="export-advanced"><summary>Advanced settings</summary></details><p id="export-skipped-summary" class="helper"></p><p id="export-final-status" role="status"></p><div class="button-row wizard-footer" id="export-final-actions"><button id="export-back">← Back to fixes</button></div>';
 checks.after(final);
 for(const id of ['download-project','download-fivem']){const button=$(id);button.setAttribute('aria-describedby','export-blocking-summary');final.querySelector('#export-final-actions').append(button);button.className='primary';button.replaceChildren(document.createTextNode(id==='download-fivem'?'Export FiveM pack':'Export project ZIP'));}
 const notice=dialog.querySelector('.notice');notice.hidden=true;
 const advanced=$('build-drawables').closest('details');advanced.id='export-advanced-settings';advanced.querySelector('summary').textContent='Build settings & server checks';$('export-advanced').append(advanced);$('export-advanced').append($('export-checks'));
 const blocking=document.createElement('p');blocking.id='export-blocking-summary';blocking.className='helper';blocking.setAttribute('role','status');final.querySelector('#export-final-status').before(blocking);const edition=$('build-edition');edition.closest('label').hidden=true;
 for(const element of [...dialog.children])if(![checks,final].includes(element)&&element!==dialog.querySelector('.dialog-close')&&!element.matches('.eyebrow,h2')&&element!==notice){if(element.tagName==='BUTTON'||element.tagName==='DETAILS')$('export-advanced').append(element);}
 let report=null,active='all',issuePage=0,before=null,scan=0,format='fivem',profiles=bundledProfiles,thumbnailController=null,thumbRunning=false,thumbRequested=false,thumbCache=new Map(),inspectionFailures=new Map(),inspectionController=null;
 function issueKeys(project){
  const items=new Map(project.items.map(item=>[item.id,item]));
  const stamps=new Map();
  return issue=>{
   const id=issue.item||'';
   const item=items.get(id);
   if(item&&!stamps.has(id))stamps.set(id,hash(JSON.stringify([item.nativeSource,item.nativeRevision,item.nativeTextureSource,item.texture,item.colour,item.fit,item.meshEdits])));
   return JSON.stringify([issue.code,id,issue.message,stamps.get(id)||'']);
  };
 }
 function ignoredIssues(project){
  const keys=new Set([...(project.exportReviewIgnored||[]),...(project.exportReviewAutomaticIgnored||[])]),key=issueKeys(project);
  return issue=>keys.size>0&&keys.has(key(issue));
 }
 function visibleReport(){const ignored=ignoredIssues(getProject());return report?{...report,issues:report.issues.filter(issue=>!ignored(issue))}:null;}
 function ignore(issues,value=true){const project=getProject(),keys=new Set(project.exportReviewIgnored||[]),key=issueKeys(project);const automatic=new Set(project.exportReviewAutomaticIgnored||[]);for(const issue of issues){const stamp=key(issue);automatic.delete(stamp);value?keys.add(stamp):keys.delete(stamp);}project.exportReviewAutomaticIgnored=[...automatic];project.exportReviewIgnored=[...keys];changed();render();}
 function archiveExhausted(project,issues){
  const keys=new Set(project.exportReviewAutomaticIgnored||[]),manual=new Set(project.exportReviewIgnored||[]),before=keys.size,key=issueKeys(project);
  for(const issue of issues){
   if(issue.severity==='warning'&&['geometry','lods','low-lod','mesh','texture-size'].includes(issue.code)&&!manual.has(key(issue)))keys.add(key(issue));
  }
  if(keys.size===before)return false;
  project.exportReviewAutomaticIgnored=[...keys];
  return true;
 }
 function archivedRepairs(project,issues){
  const automatic=new Set(project.exportReviewAutomaticIgnored||[]),manual=new Set(project.exportReviewIgnored||[]),key=issueKeys(project);
  const blocked=new Set(issues.filter(issue=>issue.textureName&&manual.has(key(issue))).map(issue=>JSON.stringify([issue.item,issue.textureName])));
  const items=new Map(project.items.map(item=>[item.id,item]));
  return issues.filter(issue=>{
   const stamp=key(issue);
   return automatic.has(stamp)&&!manual.has(stamp)
    &&!blocked.has(JSON.stringify([issue.item,issue.textureName]))
    &&canAutomaticallyRepair(items.get(issue.item),issue);
  }).map(issue=>issue.code==='texture-size'&&issue.textureName&&issue.missingMipmaps
   ?{...issue,retryBC7:true}:issue);
 }
 function carryManualIgnores(previous,candidate,issues){
  const keys=new Set(previous.exportReviewIgnored||[]),oldKey=issueKeys(previous),newKey=issueKeys(candidate);
  for(const issue of issues){
   if(keys.has(oldKey(issue)))keys.add(newKey(issue));
  }
  if(keys.size)candidate.exportReviewIgnored=[...keys];
 }
 function repairCounts(issues,items){
  const automatic=new Set(),manual=new Set();
  let packAutomatic=false,packManual=0;
  for(const issue of issues){
   const item=items.get(issue.item);
   if(item)(repairs.canRetry(item,issue)?automatic:manual).add(item.id);
   else if(['duplicate-records','missing-manifest'].includes(issue.code))packAutomatic=true;
   else packManual++;
  }
  return {automatic,manual,packAutomatic,packManual};
 }
 function syncDownload(){
  const project=getProject();
  const native=project.items.some(item=>item.nativeSource)||project.assets.some(asset=>asset.resourcePath)||project.tattoos?.length||project.customPed;
  const required=(report?.issues||[]).filter(issue=>issue.severity==='error');
  const missing=required.filter(issue=>['missing-file','missing-model'].includes(issue.code));
  const version=$('export-game-version').value;
  $('download-fivem').disabled=!native||!version||c.getBusy()||required.length>0;
  $('download-project').disabled=c.getBusy()||missing.length>0;
  const relevant=format==='fivem'?required:missing;
  let message='';
  if(relevant.length){
   const first=relevant[0].message;
   message=first+(relevant.length>1?' '+(relevant.length-1)+' more in Review.':'');
  }else if(format==='fivem'&&!native)message='Add native clothing or choose Project ZIP.';
  else if(format==='fivem'&&!version)message='Choose a FiveM game version to export.';
  blocking.textContent=message;
  blocking.hidden=!message;
 }
 function appendFindingSummary(copy,item,findings,expanded,id){
  const short=finding=>item?finding.message.replace(item.name+': ',''):finding.message;
  const primary=findings.find(finding=>finding.severity==='error')
   ||findings.find(finding=>finding.code==='lods')
   ||findings.find(finding=>finding.code!=='texture-size');
  const textures=findings.filter(finding=>finding.code==='texture-size').length;
  const hidden=findings.length-textures-Number(!!primary);
  const summary=document.createElement('p');
  let text=primary?(primary.code!=='variations'&&labels[primary.code]&&item?labels[primary.code]:short(primary)):'';
  if(primary?.code==='lods'){
   const count=short(primary).includes('Missing medium and low')?2:1;
   text='Missing '+count+' detail '+(count===1?'level':'levels');
  }
  summary.className='issue-summary';
  const textureSummary=textures===1?'1 texture needs attention':textures+' textures need attention';
  const other=hidden===1?'1 more finding':hidden+' more findings';
  summary.textContent=[text,textures&&textureSummary,hidden&&other].filter(Boolean).join(' · ');
  copy.append(summary);

  const details=document.createElement('div'),toggle=document.createElement('button');
  details.className='issue-details';details.dataset.issueKey=id;
  const detailId='issue-details-'+encodeURIComponent(id);
  details.id=detailId;toggle.setAttribute('aria-controls',detailId);
  function populate(){
   if(details.hidden||details.childElementCount)return;
   for(const finding of findings){
    const line=document.createElement('p');
   const automatic=item?repairs.canRetry(item,finding):['duplicate-records','missing-manifest'].includes(finding.code);
   const status=document.createElement('strong');
   status.textContent=automatic?'Automatic fix':'Manual review';
   line.append(status,document.createTextNode(' · '+short(finding)));
    if(Number.isFinite(finding.actual)&&Number.isFinite(finding.target)){
     const numbers=document.createElement('span');
     numbers.className='issue-metric';
     const actual=document.createElement('strong'),target=document.createElement('strong');
     actual.className='size-increase';target.className='size-decrease';
     actual.textContent=finding.actual.toLocaleString();target.textContent=finding.target.toLocaleString();
     numbers.append(actual,document.createTextNode(' > '),target,document.createTextNode(' '+finding.unit));
     line.append(document.createElement('br'),numbers);
    }
    details.append(line);
   }
  }
  function show(open){
   details.hidden=!open;
   toggle.textContent=open?'Fewer details':'More details';
   toggle.setAttribute('aria-expanded',String(open));
   populate();
  }
  show(expanded);
  toggle.className='issue-details-toggle';toggle.onclick=()=>show(details.hidden);
  copy.append(details);
  return toggle;
 }
 let batchReport=null,batchRenderTimer=null;
 const checkedRepairs=new Map();
 const checkedItems=new Map();
 const recheckedCodes=new Set(['geometry','lods','low-lod','mesh','texture-size','missing-texture','check-embedded','gender','category','variations','inspection']);
 function updateBatchReview(baseline,result){
  batchReport=baseline;
  if(!baseline){clearTimeout(batchRenderTimer);batchRenderTimer=null;checkedRepairs.clear();checkedItems.clear();return;}
  if(result){checkedItems.set(result.item.id,result.item);checkedRepairs.set(result.item.id,result.findings.filter(issue=>recheckedCodes.has(issue.code)));}
  batchRenderTimer??=setTimeout(()=>{batchRenderTimer=null;render();},200);
 }
 function render(){const displayed=batchReport||report;if(!displayed)return;thumbnailController?.abort();
  const project=getProject(),itemsById=new Map(project.items.map(item=>[item.id,checkedItems.get(item.id)||item])),ignored=ignoredIssues(project),issueKey=issueKeys(project);
  const displayedIssues=batchReport?[
   ...batchReport.issues.filter(issue=>!checkedRepairs.has(issue.item)||!recheckedCodes.has(issue.code)),
   ...(report?.issues||[]).filter(issue=>issue.code==='inspection'&&!checkedRepairs.has(issue.item)&&batchReport.pendingModelIds.includes(issue.item)),
   ...[...checkedRepairs.values()].flat(),
  ]:displayed.issues;
  const remaining=displayedIssues.filter(issue=>!ignored(issue)),hidden=displayedIssues.length-remaining.length;$('export-review-status').textContent=displayedIssues.length+' findings · '+displayed.checkedModels+' models checked'+(displayed.uninspectedModels?' · '+displayed.uninspectedModels+' not yet inspected':'')+(hidden?' · '+hidden+' ignored':'');
  const details=$('export-repair-details');
  if(details){
   const activeItems=new Set(remaining.map(issue=>issue.item));
   const reviewItems=new Set();
   for(const note of details.querySelectorAll('li[data-item]')){
    note.hidden=!activeItems.has(note.dataset.item);
    if(!note.hidden)reviewItems.add(note.dataset.item);
   }
   const heading=details.querySelector('summary');
   if(heading)heading.textContent=reviewItems.size+(reviewItems.size===1?' item needs':' items need')+' review';
   details.hidden=!!batchReport||$('export-repair-summary').hidden||!reviewItems.size;
  }
  const counts=repairCounts(remaining,itemsById);
  const itemCount=(count,label)=>count.toLocaleString()+' '+(count===1?'item':'items')+' '+label;
  $('export-fix-counts').textContent=[
   itemCount(counts.automatic.size,'with automatic fixes'),
   itemCount(counts.manual.size,'requiring manual attention'),
   displayed.clothLodModels&&itemCount(displayed.clothLodModels,'using original cloth detail levels'),
   displayed.paletteTextures&&displayed.paletteTextures+' palette '+(displayed.paletteTextures===1?'texture':'textures')+' preserved',
   counts.packAutomatic&&'Pack file fixes are available',
   counts.packManual&&counts.packManual+' pack-level '+(counts.packManual===1?'finding needs':'findings need')+' manual attention',
  ].filter(Boolean).join(' · ');
  $('export-fix-counts').title='Items can appear in both counts. Automatic fixes are attempted where safe.';
  $('export-issue-groups').replaceChildren(...Object.entries(tabs).map(([key,label])=>{const button=document.createElement('button');button.setAttribute('role','tab');button.setAttribute('aria-selected',String(active===key));button.dataset.issueGroup=key;const count=key==='ignored'?hidden:key==='all'?displayedIssues.length:remaining.filter(issue=>group(issue)===key).length;button.textContent=label+' ('+count+')';button.onclick=()=>{active=key;issuePage=0;render();};return button;}));
  const issues=active==='all'?[...remaining,...displayedIssues.filter(ignored)]:active==='ignored'?displayedIssues.filter(ignored):remaining.filter(issue=>group(issue)===active),groups=new Map();
  const scopedCounts=active==='all'?counts:repairCounts(active==='ignored'?[]:issues,itemsById);
  const fixStatus=$('export-fix-safe');
  fixStatus.title=active==='ignored'?'Ignored findings are excluded from automatic repairs.':
   (scopedCounts.packAutomatic||scopedCounts.automatic.size)?'Apply automatic repairs in '+tabs[active]+'.':
   'Review individual findings to see what needs manual attention.';

  for(const issue of issues){const key=(ignored(issue)?'ignored:':'active:')+(issue.item||issueKey(issue));if(!groups.has(key))groups.set(key,[]);groups.get(key).push(issue);}
  issuePage=Math.min(issuePage,Math.max(0,Math.ceil(groups.size/80)-1));const host=$('export-review-issues');const expanded=new Set([...host.querySelectorAll('.issue-details:not([hidden])')].map(node=>node.dataset.issueKey));host.replaceChildren();for(const [key,findings]of [...groups].slice(issuePage*80,(issuePage+1)*80)){const id=findings[0].item,isIgnored=ignored(findings[0]),item=itemsById.get(id),card=document.createElement('article');card.className='export-issue-card';if(item){card.dataset.repairItem=id;const image=document.createElement('img');image.alt=item.name;const asset=findPreviewAsset(project.assets,item.thumbnail);const appearance=reviewThumbnailAppearance(item);const cached=thumbCache.get(appearance);if(asset&&item.thumbnailAppearance===appearance)image.src='/assets/'+asset.id+'/'+encodeURIComponent(asset.name);else if(cached)image.src=cached;else{image.hidden=true;const placeholder=document.createElement('span');placeholder.className='issue-thumb-placeholder';placeholder.textContent='Loading preview…';card.append(placeholder);}card.append(image);}
   const copy=document.createElement('div');copy.className='issue-copy';const title=document.createElement('b');title.textContent=(item?.name||'Pack files')+(isIgnored?' · Ignored':'');copy.append(title);const detailButton=appendFindingSummary(copy,item,findings,expanded.has(key),key);card.append(copy);
   const actions=document.createElement('div');actions.className='issue-actions';if(!isIgnored&&findings.some(f=>['missing-model','missing-file','missing-texture'].includes(f.code))){
    const locate=document.createElement('button');locate.textContent='Locate files';locate.className='issue-primary-action';
    locate.onclick=()=>{$('export-dialog').close();$('project-tools').click();$('recovery-folder').focus();};actions.append(locate);
   }else if(item&&!isIgnored){const fix=document.createElement('button');fix.textContent='Review & fix';fix.className='issue-primary-action';fix.onclick=()=>repairs.open(id);actions.append(fix);}const skip=document.createElement('button');skip.textContent=isIgnored?'Restore issue':'Ignore';skip.disabled=!!batchReport;skip.onclick=()=>ignore(findings,!isIgnored);actions.append(skip,detailButton);card.append(actions);host.append(card);
  }if(!groups.size){host.textContent=active==='ignored'?'No ignored findings.':'No issues in this category.';if(active==='all'&&!remaining.length&&!report.uninspectedModels){const image=new Image();image.alt='Pack checks are clear';image.className='checks-complete-gif';image.hidden=true;image.onload=()=>image.hidden=false;host.append(image);image.src='/app/media/perfect.gif';}}if(groups.size>80){const more=document.createElement('nav');more.className='button-row';more.setAttribute('aria-label','Issue pages');const previous=document.createElement('button'),next=document.createElement('button'),count=document.createElement('span');previous.textContent='Previous 80';next.textContent='Next 80';previous.disabled=issuePage===0;next.disabled=(issuePage+1)*80>=groups.size;count.textContent='Items '+(issuePage*80+1)+'–'+Math.min((issuePage+1)*80,groups.size)+' of '+groups.size;const move=delta=>{thumbnailController?.abort();issuePage+=delta;render();dialog.querySelector('.export-scroll').scrollTop=0;};previous.onclick=()=>move(-1);next.onclick=()=>move(1);more.append(previous,count,next);host.append(more);}
  const hasActiveFindings=remaining.length>0;
  $('export-next').textContent='Next →';
  $('export-next').classList.toggle('ready-next',!hasActiveFindings&&!report.uninspectedModels);
  $('export-next').hidden=hasActiveFindings;
  $('export-skip').hidden=!hasActiveFindings;
  $('export-skip').classList.add('primary');$('export-fix-safe').disabled=!!batchReport||fixesQueued||active==='ignored'||!(scopedCounts.packAutomatic||scopedCounts.automatic.size||(['all','geometry','textures','other'].includes(active)&&(inspectionController||report.uninspectedModels)));$('export-fix-all').disabled=!!batchReport||!!fixesQueued||!(visibleReport().issues.length||archivedRepairs(getProject(),report.issues).length||report.uninspectedModels);syncDownload();scheduleThumbnails();
 }
 const canonical=item=>thumbnailItem(item,c.nativeVariations(item));
 const reviewThumbnailAppearance=item=>thumbnailAppearance(canonical(item),getRoom()?.hairColour);
 async function scheduleThumbnails(){
  if(thumbRunning){thumbRequested=true;return;}if(c.getBusy()||checks.hidden||!dialog.open)return;thumbRunning=true;thumbnailController=new AbortController();const signal=thumbnailController.signal,project=getProject();
  try{const clip=dialog.querySelector('.export-scroll').getBoundingClientRect(),cards=[...$('export-review-issues').querySelectorAll('[data-repair-item]')].filter(card=>{const rect=card.getBoundingClientRect();return rect.bottom>=clip.top&&rect.top<=clip.bottom+150;});
   const jobs=await Promise.all(cards.map(async card=>{const item=project.items.find(i=>i.id===card.dataset.repairItem);if(!item||!card.querySelector('img[hidden]'))return null;return {card,item,key:await thumbnailStamp(canonical(item),getRoom()?.hairColour)};}));
   const wanted=jobs.filter(Boolean),cached=wanted.length?await api('thumbnail-cache',{keys:[...new Set(wanted.map(j=>j.key))]},false,{signal}):{};let next=0;
   const worker=async()=>{while(next<wanted.length){const {card,item,key}=wanted[next++];if(signal.aborted||c.getBusy()||checks.hidden||!dialog.open||getProject()!==project)return;try{let record=cached[key];if(!record){const copy=structuredClone(canonical(item)),prepared=await getRoom().prewarmThumbnail(copy,project.assets,signal),png=await getRoom().thumbnail(copy,project.assets,prepared,{signal,asBlob:true});signal.throwIfAborted();record=await saveThumbnail(api,key,png,signal);cached[key]=record;}signal.throwIfAborted();if(await thumbnailStamp(canonical(item),getRoom()?.hairColour)!==key)continue;const url='/assets/'+record.id+'/'+encodeURIComponent(record.name);thumbCache.set(reviewThumbnailAppearance(item),url);if(thumbCache.size>256)thumbCache.delete(thumbCache.keys().next().value);if(card.isConnected){const image=card.querySelector('img');image.src=url;image.hidden=false;card.querySelector('.issue-thumb-placeholder')?.remove();}}catch(error){if(error.name==='AbortError')return;const label=card.querySelector('.issue-thumb-placeholder');if(label)label.textContent='Preview unavailable';}}};await Promise.all([worker(),worker(),worker()]);
  }catch(error){if(error.name!=='AbortError')console.debug('Export previews unavailable',error);}finally{thumbRunning=false;if(thumbRequested){thumbRequested=false;queueMicrotask(scheduleThumbnails);}}
 }
 dialog.addEventListener('scroll',()=>{thumbnailController?.abort();scheduleThumbnails();},true);

 document.addEventListener('clothroom-busy',()=>thumbnailController?.abort());document.addEventListener('clothroom-idle',()=>{syncDownload();scheduleThumbnails();});
 async function check(rechecked){const at=++scan,result=rechecked??await api('pack-review',{project:getProject()});if(at!==scan)return;report=result;for(const [id,failure]of inspectionFailures){if(getProject().items.some(i=>i.id===id&&i.nativeSource===failure.source))report.issues.push({item:id,code:'inspection',message:failure.message,severity:'warning',group:'other'});else inspectionFailures.delete(id);}render();}
 const matchesCategory=(category,issue)=>category==='all'||category===group(issue);
 const repairs=setupExportRepairs(c,{report:visibleReport,refresh:check,archiveExhausted,archivedRepairs,carryManualIgnores,getCategory:()=>active,matchesCategory,onBatchReview:updateBatchReview,onApplied:previous=>{before||=previous;$('export-fix-undo').hidden=false;},onIgnore:id=>{ignore(report.issues.filter(issue=>issue.item===id));},filterReport:result=>{const ignored=ignoredIssues(getProject());return {...result,issues:result.issues.filter(issue=>!ignored(issue))};}});
 async function versions(){if($('export-game-version').options.length<2){const result=await api('export-profiles').catch(()=>bundledProfiles);if(!Array.isArray(result)||!result.length)throw Error('Could not load game versions. Reopen the latest installed app and try again.');profiles=result;$('export-game-version').replaceChildren(new Option('Select your version…',''),...profiles.map(profile=>new Option(profile.label,profile.id)));}const preferences=await api('efficiency-settings').catch(()=>({})),value=getProject().buildSettings?.profile||preferences.exportProfile||'';$('export-game-version').value=value;if(value&&!getProject().buildSettings?.profile)$('export-game-version').onchange();profileSummary();}
 function profileSummary(){const profile=profiles.find(p=>p.id===$('export-game-version').value),settings=getProject().buildSettings||{};$('export-preset-summary').textContent=profile?'Ready for '+profile.label+'. Recommended packaging settings are selected.':'Select a version to choose the recommended collection and stream sizes.';$('export-edition-note').textContent=profile?.edition==='enhanced'?'Enhanced conversion is experimental; check the result on your target client.':'';syncDownload();}
 $('export-game-version').onchange=()=>{const profile=profiles.find(p=>p.id===$('export-game-version').value);if(profile){getProject().buildSettings={...(getProject().buildSettings||{}),profile:profile.id,gameBuild:profile.gameBuild,edition:profile.edition,drawablesPerType:profile.drawablesPerType,streamSizeMB:profile.streamSizeMB};$('build-edition').value=profile.edition;$('build-drawables').value=profile.drawablesPerType;$('build-size').value=profile.streamSizeMB;api('efficiency-settings',{exportProfile:profile.id}).catch(error=>toast('Could not remember this game version: '+error.message));changed();}profileSummary();};
 for(const id of ['build-drawables','build-size'])$(id).addEventListener('change',profileSummary);
 function selectFormat(value){format=value;for(const button of final.querySelectorAll('[data-export-format]'))button.setAttribute('aria-pressed',String(button.dataset.exportFormat===value));$('export-target').hidden=value!=='fivem';$('export-advanced').hidden=value!=='fivem';$('download-fivem').hidden=value!=='fivem';$('download-project').hidden=value!=='zip';syncDownload();}
 for(const button of final.querySelectorAll('[data-export-format]'))button.onclick=()=>selectFormat(button.dataset.exportFormat);
 async function next(){clearQueuedFixes();scan++;inspectionController?.abort();thumbnailController?.abort();repairs.reset();checks.hidden=true;final.hidden=false;scroll.scrollTop=0;$('export-advanced').open=false;$('export-final-status').textContent='';setStep('export');await versions();selectFormat(getProject().items.some(i=>i.nativeSource)||getProject().assets.some(a=>a.resourcePath)||getProject().tattoos?.length||getProject().customPed?format:'zip');$('export-skipped-summary').textContent=report?.issues.length?report.issues.length+' findings remain or were ignored. Missing required files can still prevent export.':'Your pack is ready to export.';}
 $('export-next').onclick=()=>{if(!batchReport)next().catch(error=>toast(error.message));};$('export-skip').onclick=()=>{if(!batchReport)next().catch(error=>toast(error.message));};
 $('export-back').onclick=()=>{final.hidden=true;checks.hidden=false;scroll.scrollTop=0;setStep('review');render();};
 const fixButton=$('export-fix-safe'),forceButton=$('export-fix-all');
 let fixesQueued=false,inspectionComplete=false;
 function clearQueuedFixes(){
  fixesQueued=false;
  fixButton.textContent='Fix recommended issues';
  forceButton.textContent='Fix all issues';
 }
 document.addEventListener('clothroom-idle',()=>{
  if(!fixesQueued)return;
  const {category,force}=fixesQueued;
  clearQueuedFixes();
  if(report&&dialog.open&&!checks.hidden)render();
  if(dialog.open&&!checks.hidden&&inspectionComplete&&report){
   const counts=repairCounts(visibleReport().issues.filter(issue=>matchesCategory(category,issue)),new Map(getProject().items.map(item=>[item.id,item])));
   if(force||counts.packAutomatic||counts.automatic.size){
    const inspectionNotes=getProject().items.flatMap(item=>{
     const failure=inspectionFailures.get(item.id);
     return failure?.source===item.nativeSource&&failure?[{item:item.id,note:item.name+': '+failure.message}]:[];
    });
    repairs.applyAll({alreadyInspected:true,inspectionNotes,category,force});
   }
   else toast('No recommended fixes to apply.');
  }
 });
 const reviewActions=['export-fix-safe','export-fix-all','export-deep-check','export-next','export-skip','export-fix-undo'];
 async function loadReview(){
  report=null;
  $('export-repair-summary').hidden=true;
  if($('export-repair-details'))$('export-repair-details').hidden=true;
  $('export-issue-groups').replaceChildren();
  $('export-review-issues').replaceChildren();
  $('export-review-status').textContent='';
  $('export-fix-counts').textContent='';
  workProgress('Preparing pack review',0,1);
  for(const id of reviewActions)$(id).hidden=true;
  const expectedScan=scan+1;
  try{
   await check();
  }catch(error){
   if(!dialog.open||scan!==expectedScan)return;
   $('export-review-status').textContent='Could not check your pack.';
   const message=document.createElement('p');
   message.textContent=error.name==='TimeoutError'?'The check took too long. Try again.':error.message;
   const retry=document.createElement('button');
   retry.type='button';
   retry.textContent='Retry pack check';
   retry.onclick=()=>task(loadReview);
   $('export-review-issues').replaceChildren(message,retry);
   return;
  }
  if(!dialog.open||scan!==expectedScan)return;
  fixButton.hidden=false;
  forceButton.hidden=false;
  $('export-deep-check').hidden=false;
  $('export-fix-undo').hidden=!before;
  await inspectAll();
 }
 $('export-project').onclick=()=>task(async()=>{
  clearQueuedFixes();
  inspectionFailures.clear();
  if(reportProject!==getProject().id)before=null;
  reportProject=getProject().id;
  repairs.reset();
  active='all';
  issuePage=0;
  checks.hidden=false;
  final.hidden=true;
  setStep('review');
  dialog.showModal();
  await loadReview();
 });
 function startFix(force){
  const category=force?'all':active;
  if(inspectionController){
   fixesQueued={category,force};
   (force?forceButton:fixButton).textContent='Fixes queued…';
   fixButton.disabled=forceButton.disabled=true;
   return;
  }
  repairs.applyAll({category,force});
 }
 fixButton.onclick=()=>startFix(false);
 forceButton.onclick=()=>startFix(true);
 $('export-fix-undo').onclick=()=>task(async()=>{if(!before)return;setProject(before);before=null;repairs.reset();await rebuild();changed();$('export-fix-undo').hidden=true;await check();});
 async function inspectAll(){
  inspectionComplete=false;
  const at=++scan,project=getProject(),controller=new AbortController();
  const {signal}=controller;
  inspectionController?.abort();inspectionController=controller;
  const active=()=>dialog.open&&at===scan&&!signal.aborted;
  fixButton.disabled=fixesQueued;
  inspectionFailures.clear();
  const pending=Array.isArray(report?.pendingModelIds)?new Set(report.pendingModelIds):null;
  const models=project.items.filter(item=>item.nativeSource);
  const items=models.filter(item=>!pending||pending.has(item.id));
  if(!items.length){inspectionController=null;inspectionComplete=true;return;}
  const checked=report?.checkedModels||0;
  const total=checked+items.length;
  const progress=projectProgress('Inspecting project',total);
  const button=$('export-deep-check');
  button.disabled=true;button.textContent='Checking…';
  let done=checked;
  progress.update(done,'Models checked');
  try{
   let next=0,lastRefresh=performance.now(),lastShown=done,pendingReport;
   const refreshEvery=Math.max(64,Math.ceil(items.length/12));
   let firstUpdate=true;
   const refresh=()=>{
    const interval=firstUpdate?Math.min(12,items.length):refreshEvery;
    if(pendingReport||done-lastShown<interval||(!firstUpdate&&performance.now()-lastRefresh<2500)||done>=total)return;
    firstUpdate=false;
    lastRefresh=performance.now();lastShown=done;
    pendingReport=(async()=>{
     const updated=await api('pack-review',{project:getProject()},false,{signal,progress:false});
     if(active()){report=updated;render();}
    })().catch(error=>{
     if(active()&&error.name!=='AbortError')console.debug('Intermediate pack report skipped',error);
    }).finally(()=>{pendingReport=null;});
   };
   async function inspect(){
    while(active()&&next<items.length){
     const item=items[next++];
     try{
      await api('pack-review-model',{project:inspectionProject(project,item),item:item.id},false,{signal,progress:false});
     }catch(error){
      if(!active()||error.name==='AbortError')return;
      inspectionFailures.set(item.id,{source:item.nativeSource,message:error.message});
     }
     if(active()){
      done++;
      if(done%4===0||done===total)progress.update(done,'Models checked');
      refresh();
     }
    }
   }
   await Promise.all(Array.from({length:Math.min(backgroundWorkers,items.length)},inspect));
   if(pendingReport)await pendingReport;
   if(active()){
    await check();
    inspectionComplete=dialog.open&&!signal.aborted&&scan===at+1;
   }
  }finally{
   progress.close();
   if(inspectionController===controller)inspectionController=null;
   button.disabled=false;button.textContent='Recheck models & textures';
  }
 }
 $('export-deep-check').onclick=()=>task(async()=>{await check();if(dialog.open&&!checks.hidden)await inspectAll();});
 for(const [id,game]of [['download-project',false],['download-fivem',true]])$(id).onclick=()=>task(async()=>{try{if(game&&!$('export-game-version').value)throw Error('Select your FiveM game version.');$('export-final-status').textContent='Preparing export…';const complete=await c.exportProject(game);$('export-final-status').textContent=complete===false?'Export cancelled.':'Export complete.';}catch(error){$('export-final-status').textContent='Could not export: '+error.message;throw error;}});
 const scroll=document.createElement('div');scroll.className='export-scroll';const dock=document.createElement('div');dock.className='export-dock';for(const node of [...dialog.children])if(node!==flow&&!node.classList.contains('dialog-close'))scroll.append(node);dialog.append(scroll);dialog.insertBefore($('export-repair-review').querySelector('.repair-heading'),scroll);for(const [id,kind]of [['guided-export','review'],['export-final','final'],['export-repair-review','repair']]){const section=$(id),footer=section.querySelector(kind==='repair'?'.repair-apply-row':'.wizard-footer');footer.dataset.exportDock=kind;if(kind==='final')footer.prepend(blocking,$('export-final-status'));dock.append(footer);}dialog.append(scroll,dock);
 dialog.addEventListener('close',()=>{clearQueuedFixes();scan++;inspectionController?.abort();thumbnailController?.abort();});document.addEventListener('clothroom-character',()=>{if(report&&getProject().id!==reportProject){report=null;before=null;reportProject=getProject().id;}});let reportProject=getProject().id;
}
