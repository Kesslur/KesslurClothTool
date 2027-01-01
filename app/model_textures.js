import {enableTextureDrag,setTexturePreviewCaption,showPreviewPngSize,textureSize} from './texture_preview.js';
import {findPreviewAsset,inspectionProject} from './preview_companions.js';
import {isNativePlaceholder} from './reserved_drawables.js';
import {textureAccept} from './import_formats.js';

const assetURL=record=>'/assets/'+record.id+'/'+encodeURIComponent(record.name);

export function setupModelTextures(c){
 const {$,api,choose,upload,remember,getProject,current,renderInspector,renderList,rebuild,changed,download,task}=c;
 const section=document.createElement('section');
 section.id='model-textures';
 section.hidden=true;
 section.innerHTML='<h3>Model textures</h3><div class="model-texture-entries"></div>';
 $('texture-quick').after(section);
 const rows=section.querySelector('.model-texture-entries');
 const preview=$('texture-preview'),exportButton=$('texture-preview-export');
 const variationNote=document.createElement('p');
 variationNote.className='helper';
 variationNote.textContent='Texture variation slots and Add textures become available after rigging this model as GTA clothing.';
 variationNote.hidden=true;
 section.before(variationNote);
 let selected=null;
 const fullPreviews=new Map();
 async function fullTexture(choice){
  if(!choice.embedded)return choice.record;
  const {item,embedded}=choice,project=getProject();
  const key=JSON.stringify([project.id,item.model,embedded.drawable,embedded.index]);
  if(!fullPreviews.has(key)){
   const pending=api('native-tool',{project,item:item.id,action:'embedded-export',drawable:embedded.drawable,index:embedded.index,format:'png'},false,{progress:false}).then(result=>result.export);
   fullPreviews.set(key,pending);
   pending.catch(()=>fullPreviews.delete(key));
  }
  return fullPreviews.get(key);
 }
 function markSelection(){
  for(const button of section.querySelectorAll('[data-texture-choice]'))
   button.setAttribute('aria-pressed',String(button.dataset.textureChoice===selected?.key));
 }
 function selectTexture(choice){
  selected=choice;
  markSelection();
  const currentChoice=()=>selected===choice&&current()===choice.item;
  const label='Embedded · '+choice.name;
  const fallback=new Image();
  fallback.src=assetURL(choice.record);
  fallback.alt=choice.name;
  fallback.draggable=false;
  preview.replaceChildren(fallback);
  setTexturePreviewCaption(preview,{label,status:'Preparing full-resolution PNG…'});
  void (async()=>{
   try{
    const record=await fullTexture(choice);
    if(!currentChoice())return;
    const image=new Image();
    image.src=assetURL(record);
    image.alt=choice.name;
    await image.decode();
    if(!currentChoice())return;
    enableTextureDrag(image,record.name.replace(/\.[^.]+$/,''));
    preview.replaceChildren(image);
    setTexturePreviewCaption(preview,{status:''});
    showPreviewPngSize(image,record,{name:choice.name+'.dds',size:choice.embedded.size});
   }catch{
    if(currentChoice())setTexturePreviewCaption(preview,{status:'Full-resolution PNG unavailable'});
   }
  })();
 }
 function clearSelection(){
  selected=null;
  markSelection();
 }
 $('texture-variation').addEventListener('change',clearSelection,true);
 $('texture-swatches').addEventListener('click',event=>{
  if(!selected||!event.target.closest('.texture-variation-row'))return;
  clearSelection();
  queueMicrotask(renderInspector);
 },true);
 exportButton.addEventListener('click',event=>{
  if(!selected||selected.item.id!==current()?.id)return;
  event.stopImmediatePropagation();
  const choice=selected;
  task(async()=>{
   const record=await fullTexture(choice),response=await fetch(assetURL(record));
   if(!response.ok)throw Error('Could not download the selected texture.');
   download(await response.blob(),record.name);
  });
 },true);
 const nativeCache=new WeakMap();
 let sequence=0,renderedItem=null,renderedSignature=null,renderedKeys=null;
 function row(choice,label,replace,remove){
  const {name,record}=choice;
  const element=document.createElement('div');
  element.className='model-texture-entry';
  const pick=document.createElement('button');
  pick.type='button';
  pick.className='model-texture-pick';
  pick.dataset.textureChoice=choice.key;
  pick.setAttribute('aria-pressed','false');
  pick.onclick=()=>selectTexture(choice);
  pick.disabled=!record;
  const size=document.createElement('span');
  const updateSize=(width,height)=>{size.textContent=[width&&height?width+' × '+height:'',Number.isFinite(choice.embedded?.size)?'DDS '+textureSize(choice.embedded.size):''].filter(Boolean).join(' · ');};
  size.className='texture-row-size';
  updateSize(choice.embedded?.width,choice.embedded?.height);
  if(record){
   const image=new Image();
   image.alt='';
   image.loading='lazy';
   if(!choice.embedded)image.onload=()=>updateSize(image.naturalWidth,image.naturalHeight);
   image.src=assetURL(record);
   pick.append(image);
  }
  const details=document.createElement('div'),title=document.createElement('b'),caption=document.createElement('small');
  title.textContent=name;
  caption.textContent=label+(record?' · '+record.name:'');
  details.append(title,caption);
  const actions=document.createElement('div'),buttons=document.createElement('div');
  actions.className='texture-row-actions';
  buttons.className='texture-row-buttons';
  if(record&&choice.embedded&&name.startsWith('cr_design_proj_')&&c.repositionDesign){
   const reposition=document.createElement('button');
   reposition.type='button';
   reposition.className='texture-row-reposition';
   reposition.textContent='Reposition';
   reposition.title='Reposition '+name+' on the garment';
   reposition.setAttribute('aria-label',reposition.title);
   reposition.onclick=async()=>{
    if(c.getBusy())return;
    reposition.disabled=true;
    try{
     const full=await fullTexture(choice);
     if(current()===choice.item){
      reposition.disabled=false;
      await c.repositionDesign(choice.item,choice.embedded,full,reposition);
     }
    }catch(error){c.toast(error.message);}
    finally{reposition.disabled=false;}
   };
   buttons.append(reposition);
  }
  for(const [icon,className,action,callback] of [['⇄','replace','Replace',replace],['×','remove','Remove',remove]]){
   const button=document.createElement('button');
   button.type='button';
   button.className='texture-row-'+className;
   button.textContent=icon;
   button.title=action+' '+name+' '+label.toLowerCase();
   button.setAttribute('aria-label',button.title);
   button.onclick=callback;
   buttons.append(button);
  }
  actions.append(size,buttons);
  pick.append(details);
  element.append(pick,actions);
  return element;
 }
 async function editEmbedded(item,entry,project,action,extra){
  if(getProject()!==project||!project.items.includes(item))return;
  const result=await api('native-tool',{project,item:item.id,action,drawable:entry.drawable,index:entry.index,...extra});
  const index=project.items.indexOf(item);
  if(getProject()!==project||index<0)return;
  document.dispatchEvent(new Event('clothroom-history-checkpoint'));
  result.assets.forEach(remember);
  project.items[index]=result.item;
  if(action==='embedded-delete')selected=null;
  else if(current()===result.item)selected={item:result.item,key:'embedded:'+entry.drawable+':'+entry.index};
  await rebuild(undefined,item.id,{preservePreview:true});
  changed();
 }
 async function show(){
  const request=++sequence,project=getProject(),item=current();
  const model=item&&findPreviewAsset(project.assets,item.model,item.sourceName,item.sourceResource,true);
  const isPsk=!!model&&!item.nativeSource&&/\.pskx?$/i.test(model.name);
  variationNote.hidden=!isPsk;
  if(selected?.item.id!==item?.id)selected=null;
  if(!model||!item.nativeSource||isNativePlaceholder(item)){
   renderedItem=null;
   section.hidden=true;
   return;
  }
  const variations=c.nativeVariations(item);
  const variation=variations.find(asset=>asset.id===item.nativeTextureSource)||variations[0];
  const signature=JSON.stringify([item.nativeSource,variation?.id,item.previewLod]);
  if(renderedItem===item&&renderedSignature===signature)return;
  if(renderedItem?.id!==item.id)section.hidden=true;
  try{
    let cached=nativeCache.get(item);
    if(cached?.signature!==signature){
     const pending=api('native-tool',{project:inspectionProject(project,item),item:item.id,action:'inspect-visible-embedded',variation:variation?.id},false,{progress:false});
     cached={signature,pending};
     nativeCache.set(item,cached);
     pending.catch(()=>{if(nativeCache.get(item)===cached)nativeCache.delete(item);});
    }
    const result=await cached.pending;
    if(request!==sequence)return;
    void c.seedSelectedTextureSlot(item);
    const entries=result.embedded.map(entry=>({
     choice:{key:'embedded:'+entry.drawable+':'+entry.index,item,name:entry.name,record:entry.preview,embedded:entry},
     label:'Embedded texture',
     replace:()=>choose(entry.name.startsWith('cr_design_')?'.png':textureAccept,async ([file])=>{
      const image=remember(await upload(file));
      await editEmbedded(item,entry,project,'embedded-replace',{image:image.id});
     },false),
     remove:()=>task(()=>editEmbedded(item,entry,project,'embedded-delete',{unlink:true})),

    }));
   const keys=JSON.stringify(entries.map(({choice})=>[choice.key,choice.record?.id]));
   if(renderedItem===item&&renderedKeys===keys){
    renderedSignature=signature;
    return;
   }
   rows.replaceChildren(...entries.map(({choice,label,replace,remove})=>row(choice,label,replace,remove)));
   renderedKeys=keys;
   section.hidden=!entries.length;
   renderedItem=item;
   renderedSignature=signature;
   if(selected){
    const next=entries.find(({choice})=>selected.name?.startsWith('cr_design_proj_')?
     choice.name===selected.name:choice.key===selected.key);
    if(next)selectTexture(next.choice);
    else {selected=null;queueMicrotask(renderInspector);}
   }
  }catch{
   if(request===sequence){
    renderedItem=null;
    section.hidden=true;
   }
  }
 }
 document.addEventListener('clothroom-inspector',()=>void show());
 return item=>!!selected?.record&&selected.item===item;
}
