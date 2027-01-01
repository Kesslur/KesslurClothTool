import {issueAction,issueTypes} from './clothing_issues.js';

const headings={
 'missing-model':'Model file is missing',
 color:'Color texture is missing',
 'variation-color':'Variation is missing a color texture',
 preview:'Preview is unavailable',
 category:'GTA category is unassigned',
 gender:'Character is unassigned',
};

export function setupItemIssues(c){
 const {current,$}=c;
 const section=document.createElement('section');
 section.id='selected-item-issues';
 section.hidden=true;
 section.setAttribute('aria-labelledby','selected-item-issues-title');
 section.innerHTML='<h3 id="selected-item-issues-title">Issues</h3><ul></ul>';
 $('clothing-details-preview').after(section);
 const list=section.querySelector('ul');
 let lastStamp='';

 function renderRow(itemId,{code,detail,variation}){
  const li=document.createElement('li');
  const summary=document.createElement('div');
  const heading=document.createElement('strong');
  heading.textContent=headings[code];
  summary.append(heading);
  if(detail){
   const description=document.createElement('small');
   description.textContent=detail;
   summary.append(description);
  }
  const button=document.createElement('button');
  const [,action]=issueTypes[code];
  button.type='button';
  button.textContent=action;
  button.disabled=c.getBusy();
  if(variation)button.setAttribute('aria-label',action+' '+variation.name);
  button.onclick=()=>{
   const item=current();
   if(item?.id!==itemId||!c.itemIssues(item).includes(code))return;
   const affected=variation&&c.problemVariations(item).find(asset=>asset.id===variation.id&&asset.name===variation.name);
   if(!variation||affected)issueAction(c,item,code,affected);
  };
  li.append(summary,button);
  return li;
 }
 function refresh(){
  const item=current();
  const rows=item?c.itemIssues(item).flatMap(code=>{
   if(code==='variation-color')return c.problemVariations(item).map(variation=>({code,variation,detail:variation.name}));
   const detail=code==='preview'?item.thumbnailError:code==='missing-model'?item.sourceName:'';
   return [{code,detail}];
  }):[];
  const stamp=JSON.stringify([item?.id,rows.map(({code,detail,variation})=>[code,detail,variation?.id])]);
  if(stamp===lastStamp)return;
  lastStamp=stamp;
  list.replaceChildren(...rows.map(row=>renderRow(item.id,row)));
  section.hidden=!rows.length;
 }
 for(const event of ['clothroom-ready','clothroom-inspector','clothroom-changed','clothroom-issues'])
  document.addEventListener(event,refresh);
 for(const event of ['clothroom-busy','clothroom-idle'])document.addEventListener(event,()=>{
  for(const button of list.querySelectorAll('button'))button.disabled=c.getBusy();
 });
 refresh();
}
