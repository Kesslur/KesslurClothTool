import {findPreviewAsset} from './preview_companions.js';

export function clothingIssues(item,project,labels,nativeVariations,problemVariations){
 if(item.sample||item.reserveDrawable||item.isPedBody)return [];
 const issues=[];
 if(!findPreviewAsset(project.assets,item.model))issues.push('missing-model');
 if(!item.gender)issues.push('gender');
 if(!labels[item.component])issues.push('category');
 if(item.thumbnailError)issues.push('preview');
 if(item.nativeSource&&item.missingColorTexture===item.nativeSource&&!item.texture&&!nativeVariations(item).length)
  issues.push('color');
 if(item.nativeSource&&problemVariations(item).length)issues.push('variation-color');
 return issues;
}

export const issueTypes={
 color:['Missing color textures','Add color texture'],
 'variation-color':['Variations missing color','Replace variation'],
 preview:['Unavailable previews','Retry preview'],
 category:['Unassigned GTA categories','Choose category'],
 gender:['Unassigned characters','Choose character'],
 'missing-model':['Missing model files','Replace model'],
};

function makeButton(text,action){
 const button=document.createElement('button');
 button.type='button';
 button.textContent=text;
 button.onclick=action;
 return button;
}

export function issueAction(c,item,code,variation){
  if(code==='preview'){
   document.dispatchEvent(new CustomEvent('clothroom-retry-preview',{detail:item.id}));
   return;
  }
  if(c.current()?.id!==item.id)c.inspectItem(item.id);
  if(code==='variation-color'){c.replaceProblemVariation(item,variation);return;}
  const control=c.$(({color:'variation-add',category:'item-component',gender:'item-gender','missing-model':'replace-model'})[code]);
  if(!control)return;
  for(let section=control.parentElement;section;section=section.parentElement)if(section.tagName==='DETAILS')section.open=true;
  if(code==='color'||code==='missing-model')control.click();
  else{
   control.scrollIntoView({block:'nearest'});
   control.focus();
  }
}

export function setupImportIssues(c,host,close){
 const groups=new Map();
 let lastStamp='';
 function group(key,label,rows,action){
  let card=groups.get(key);
  if(!card){
   const details=document.createElement('details');
   const heading=document.createElement('summary');
   const list=document.createElement('ul');
   details.append(heading,list);
   card={details,heading,list,rows:[],limit:30};
   const draw=()=>{
    if(!details.open)return;
    const shown=card.rows.slice(0,card.limit);
    const entries=shown.map(value=>{
     const row=document.createElement('li');
     const name=document.createElement('span');
     if(value.item){
      const title=document.createElement('strong');
      title.textContent=value.item.name;
      name.append(title);
      if(value.reason){
       const reason=document.createElement('small');
       reason.textContent=value.reason;
       name.append(reason);
      }
     row.append(name,makeButton(action,()=>{
      const item=c.getProject().items.find(item=>item.id===value.item.id);
      if(item&&c.itemIssues(item).includes(key)){
       close();
       issueAction(c,item,key);
      }
     }));
     }else{
      name.textContent=[value.name,value.reason].filter(Boolean).join(' · ');
      row.append(name);
     }
     return row;
    });
    if(shown.length<card.rows.length){
     const more=document.createElement('li');
     more.append(makeButton('Show more',()=>{card.limit+=30;draw();}));
     entries.push(more);
    }
    list.replaceChildren(...entries);
   };
   details.addEventListener('toggle',draw);
   card.draw=draw;
   groups.set(key,card);
   host.insertBefore(details,actions);
  }
  const stamp=JSON.stringify(rows.map(({item,name,reason})=>[item?.id,item?.name||name,reason]));
  if(card.stamp===stamp)return;
  card.stamp=stamp;
  card.details.hidden=!rows.length;
  card.heading.textContent=label+' ('+rows.length.toLocaleString()+')';
  card.rows=rows;
  card.draw();
 }
 const actions=document.createElement('div');
 actions.className='import-issue-actions';
 const show=makeButton('Show affected items',()=>{
  close();
  c.showClothingIssues(batchIds);
 });
 show.title='Show clothing with issues from this import';
 const retry=makeButton('Retry failed files',()=>{
  const files=[...retryFiles];
  close();
  c.task(()=>c.importFolder(files),undefined,{startupImport:true});
 });
 if(host.id==='import-report-rows')retry.id='import-report-retry';
 actions.append(show,retry);
 host.append(actions);
 let retryFiles=[],batchIds=[];
 return (items,report)=>{
  batchIds=items.map(item=>item.id);
  const buckets=new Map(Object.keys(issueTypes).map(key=>[key,[]]));
  for(const item of items)for(const key of c.itemIssues(item))
   buckets.get(key).push({item,reason:key==='preview'?item.thumbnailError:null});
  const failed=report?.failures||[],skipped=report?.skipped||[];
  retryFiles=report?.retryFiles||[];
  const stamp=JSON.stringify([[...buckets.values()].map(rows=>rows.map(({item,reason})=>[item.id,item.name,reason])),failed,skipped,retryFiles.length]);
  if(stamp===lastStamp)return;
  lastStamp=stamp;
  for(const [key,[label,action]] of Object.entries(issueTypes))group(key,label,buckets.get(key),action);
  group('failed','Failed files',failed);
  group('skipped','Skipped files',skipped);
  const hasIssues=[...buckets.values()].some(rows=>rows.length);
  host.hidden=!(hasIssues||failed.length||skipped.length);
  show.hidden=!hasIssues;
  retry.hidden=!retryFiles.length;
  actions.hidden=show.hidden&&retry.hidden;
 };
}
