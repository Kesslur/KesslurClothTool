import {progressUI} from './work_progress.js';
import {saveThumbnail} from './thumbnail.js';

let openGlovePicker;
export function chooseGloveBodyStyle(options){
 return openGlovePicker?.(options)??Promise.resolve(null);
}

export function setupWardrobePicker(c){
 const {$,getProject,getRoom,api,getBusy,toast}=c,cache=new Map(),headPreviews=new Map();let active=null,thumbnailController=null,openCatalog=null;
 const dialog=document.createElement('dialog');dialog.id='wardrobe-picker';dialog.className='studio-dialog';
 dialog.setAttribute('aria-labelledby','wardrobe-title');
 dialog.innerHTML=`
  <button class="dialog-close" aria-label="Close wardrobe picker">×</button>
  <span class="eyebrow">LOCAL GTA WARDROBE</span>
  <h2 id="wardrobe-title">Choose clothing.</h2>
  <p id="wardrobe-glove-note" class="helper" hidden>This style is built into the rigged gloves. Automatic uses the current complete torso or Base game · 15.</p>
  <input id="wardrobe-search" class="wide" placeholder="Search number, collection or DLC…" aria-label="Search GTA wardrobe">
  <p id="wardrobe-status" class="helper" role="status"></p>
  <div id="wardrobe-loading" hidden><span class="startup-spinner" aria-hidden="true"></span><div id="wardrobe-progress" aria-live="polite"></div></div>
  <div id="wardrobe-results"></div>`;
 document.body.append(dialog);
 dialog.querySelector('.dialog-close').onclick=()=>dialog.close();
 function showCatalogProgress({label,done,total}){
  const percent=Math.min(100,Math.floor(100*done/Math.max(1,total)));
  progressUI($('wardrobe-progress'),label+' · '+percent+'%',done,total,false);
 }
 function catalog(gender,component){
  const key=gender+'/'+component;
  openCatalog=key;
  if(!cache.has(key)){
   const job={progress:{label:'Loading local wardrobe',done:0,total:1}};
   job.promise=api('wardrobe-options/'+key,undefined,false,{progress:state=>{
    job.progress=state;
    if(dialog.open&&openCatalog===key)showCatalogProgress(state);
   }});
   cache.set(key,job);
   job.promise.catch(()=>{if(cache.get(key)===job)cache.delete(key);});
  }
  const job=cache.get(key);
  showCatalogProgress(job.progress);
  return job.promise;
 }
 function choose({gender,component,title,value,gloves=false,trigger}){
  if(active)return Promise.resolve(null);
  return new Promise(resolve=>{
   active={gender,component,value,gloves,trigger,resolve};
   $('wardrobe-title').textContent=title;
   $('wardrobe-glove-note').hidden=!gloves;
   $('wardrobe-results').replaceChildren();
   $('wardrobe-status').textContent='';
   $('wardrobe-loading').hidden=false;
   $('wardrobe-search').value='';
   $('wardrobe-search').disabled=true;
   dialog.showModal();
   void loadOptions(active);
  });
 }
 async function loadOptions(request){
  const {gender,component,gloves}=request;
  try{
   const catalogs=await catalog(gender,component);
   if(active!==request||!dialog.open)return;
   request.catalogs=catalogs;
   request.entries=[...new Map((catalogs[component]||[]).map(entry=>[String(entry.value),entry])).values()];
   if(gloves)request.entries.unshift({value:null,label:'Automatic'});
   else if(component!=='head')request.entries.unshift({value:-1,label:'Hide this body part'});
   $('wardrobe-search').disabled=false;
   paint();
   $('wardrobe-search').focus();
  }catch(error){
   if(active===request&&dialog.open){
    $('wardrobe-search').disabled=false;
    $('wardrobe-status').textContent=error.message;
   }
  }finally{
   if(active===request&&dialog.open)$('wardrobe-loading').hidden=true;
  }
 }
 openGlovePicker=({gender,value=null,trigger})=>choose({
  gender,component:'uppr',title:'Choose arms & torso for gloves',value,gloves:true,trigger
 });
 async function headPreview(entry){if(!entry)return null;if(!headPreviews.has(entry.id))headPreviews.set(entry.id,api('stock-thumbnail-source',{id:entry.id,prepare:true}).then(result=>result.preview).catch(error=>{headPreviews.delete(entry.id);throw error;}));return headPreviews.get(entry.id);}
 function label(select){return select.selectedOptions[0]?.textContent||'Choose variant';}
 for(const select of document.querySelectorAll('#character-panel select[id^=body-]')){const component=select.id.slice(5),button=document.createElement('button');button.id='wardrobe-open-'+component;button.className='wardrobe-trigger';button.type='button';button.setAttribute('aria-haspopup','dialog');const field=select.closest('label'),caption=document.createElement('span'),variant=document.createElement('span');
  const description=(select.getAttribute('aria-label')||component).replace(/ variant$/,'');
  caption.className='wardrobe-caption';caption.textContent=description+':';
  variant.className='wardrobe-value';variant.textContent=label(select);
  button.append(caption,variant);field.firstChild.remove();select.hidden=true;select.setAttribute('aria-hidden','true');select.after(button);
  let hide;
  const partLabel=description.toLowerCase();
  const sync=()=>{
   variant.textContent=label(select);
   button.disabled=select.disabled;
   if(hide){
    const hidden=select.value==='-1';
    hide.textContent=hidden?'Show':'Hide';
    hide.setAttribute('aria-label',(hidden?'Show ':'Hide ')+partLabel);
    hide.disabled=select.disabled||!select.value||![...select.options].some(option=>option.value==='-1');
   }
  };
  if(select.closest('#character-body-basic')){
   const actions=document.createElement('div');actions.className='wardrobe-body-actions';
   hide=document.createElement('button');hide.type='button';hide.textContent='Hide';
   hide.onclick=()=>{
    if(getBusy()||hide.disabled)return;
    if(select.value==='-1'){
     const project=getProject(),gender=project.gender||'male';
     const options=[...select.options].filter(option=>option.value!==''&&option.value!=='-1');
     const previous=String(project.hiddenBodyVariants?.[gender]?.[component]??0);
     const restore=options.find(option=>option.value===previous)||options.find(option=>option.value==='0')||options[0];
     if(!restore)return;
     select.value=restore.value;
    }else select.value='-1';
    sync();
    select.dispatchEvent(new Event('change'));
   };
   button.after(actions);actions.append(button,hide);
  }
  sync();
  select.addEventListener('change',sync);
  select.addEventListener('wardrobe-refresh',sync);
  new MutationObserver(sync).observe(select,{childList:true,attributes:true,subtree:true});
  button.onclick=async()=>{
   const entry=await choose({gender:getProject().gender||'male',component,title:'Choose '+partLabel+'.',value:select.value,trigger:button});
   if(!entry)return;
   if(![...select.options].some(option=>option.value===String(entry.value)))select.add(new Option(entry.label,entry.value));
   select.value=entry.value;
   select.dispatchEvent(new Event('change'));
  };
 }
 dialog.addEventListener('close',()=>{
  thumbnailController?.abort();
  openCatalog=null;
  const request=active;
  active=null;
  request?.trigger?.focus();
  request?.resolve(request.result??null);
 });
 $('wardrobe-search').oninput=paint;

 function paint(){
  if(!active?.entries)return;
  const request=active,{entries,catalogs,component,gender,value}=request;
  thumbnailController?.abort();
  thumbnailController=new AbortController();
  const {signal}=thumbnailController;
  const query=$('wardrobe-search').value.trim().toLowerCase();
  const tokens=query.split(/[\s_·]+/).filter(Boolean);
  const filtered=entries.filter(entry=>{
   const label=entry.label.toLowerCase();
   if(/^\d+$/.test(query))return Number(label.split(' · ').at(-1))===Number(query);
   return tokens.every(token=>label.includes(token));
  });
  const project=getProject();
  const headEntry=component==='hair'?(catalogs.head||[]).find(e=>String(e.value)===String(project.bodyParts?.[gender]?.head??0)):null;
  $('wardrobe-status').textContent=filtered.length?filtered.length+' options':'No matches';
  const previews=filtered.map(entry=>{
   const button=document.createElement('button');
   button.className='wardrobe-option';
   button.dataset.wardrobeValue=entry.value??'automatic';
   button.setAttribute('aria-pressed',String(String(entry.value)===String(value)));
   const host=document.createElement('span');
   host.className='wardrobe-image'+(entry.id?' pending':'');
   host.textContent=entry.id?'Loading preview…':entry.value===null?'Complete torso':'—';
   const title=document.createElement('span');
   title.textContent=component==='hair'&&entry.base&&entry.value===0?'Bald · '+entry.label:entry.label;
   button.append(host,title);
   button.onclick=()=>{
    if(active!==request)return;
    if(getBusy()){toast('Please wait for the current operation.');return;}
    request.result=entry;
    dialog.close();
   };
   return {entry,button,host};
  });
  const results=$('wardrobe-results');
  results.replaceChildren(...previews.map(({button})=>button));
  results.scrollTop=0;
  const byButton=new Map(previews.filter(({entry})=>entry.id).map(preview=>[preview.button,preview]));
  const visible=new Set();
  let loading=false;
  async function loadVisible(){
   if(loading)return;
   loading=true;
   try{
    while(visible.size&&!signal.aborted){
     const next=[...visible].slice(0,12);
     next.forEach(button=>{visible.delete(button);observer.unobserve(button);});
     await loadPreviews(next.map(button=>byButton.get(button)),component,gender,headEntry,signal);
    }
   }finally{loading=false;}
  }
  const observer=new IntersectionObserver(changes=>{
   for(const {target,isIntersecting} of changes){
    if(isIntersecting)visible.add(target);else visible.delete(target);
   }
   void loadVisible();
  },{root:results,rootMargin:'160px 0px'});
  signal.addEventListener('abort',()=>observer.disconnect(),{once:true});
  byButton.forEach((_,button)=>observer.observe(button));
 }

 async function loadPreviews(previews,component,gender,headEntry,signal){
  if(!previews.length)return;
  const prefix='wardrobe-picker-17:'+(component==='berd'?'beard-cutout-v1:':'');
  const hair=['hair','berd','teef'].includes(component)?':'+(getRoom().hairColour||'#3b2c23')+':'+(headEntry?.id||''):'';
  const options={signal,progress:false};
  const failed=host=>{
   host.classList.remove('pending');
   host.textContent='Preview unavailable';
  };
  let keys;
  try{
   keys=await Promise.all(previews.map(async ({entry})=>{
    const bytes=new TextEncoder().encode(prefix+entry.id+hair);
    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),n=>n.toString(16).padStart(2,'0')).join('');
   }));
  }catch{
   if(!signal.aborted)previews.forEach(({host})=>failed(host));
   return;
  }
  if(signal.aborted)return;
  let stored={};
  try{stored=await api('thumbnail-cache',{keys},false,options);}catch{}
  let next=0;
  await Promise.all(Array.from({length:3},async()=>{
   while(next<previews.length&&!signal.aborted){
    const i=next++,{entry,host}=previews[i];
    try{
     let record=stored[keys[i]];
     if(!record){
      const source=await api('stock-thumbnail-source',{id:entry.id,prepare:true},false,options);
      signal.throwIfAborted();
      let prepared=source.preview;
      if(headEntry){
       const head=await headPreview(headEntry);
       prepared={...prepared,meshes:[...head.meshes.filter(m=>m.component==='head'),...prepared.meshes.filter(m=>!(entry.base&&entry.value===0&&m.component==='hair'))]};
      }
      signal.throwIfAborted();
      const item={model:source.model.id,sourceName:source.model.name,sourceResource:source.model.resourceName,gender,component,colour:'#ffffff',nativeTextureSource:source.textures[0]?.id};
      const png=await getRoom().thumbnail(item,source.assets,prepared,{asBlob:true,signal});
      signal.throwIfAborted();
      record=await saveThumbnail(api,keys[i],png,signal);
     }
     signal.throwIfAborted();
     const image=new Image();
     image.alt=entry.label;
     image.src='/assets/'+record.id+'/'+encodeURIComponent(record.name);
     host.classList.remove('pending');
     host.replaceChildren(image);
    }catch(error){
     if(!signal.aborted){failed(host);host.title=error.message;}
    }
   }
  }));
 }
}
