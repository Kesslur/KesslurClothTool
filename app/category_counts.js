import {clothingCategoryKeys,matchingTattoos} from './catalog.js';

// Facet counts ignore the category itself, so empty categories stay discoverable.
export function categoryCounts(imported,stock=[],favorites=[],tattoos=[]){
 const counts={all:0,favorites:0,tattoos:tattoos.length},starred=new Set(favorites);
 const increment=key=>counts[key]=(counts[key]||0)+1;
 const add=(item,isStock)=>{if(item.reserveDrawable)return;increment('all');if(isStock?starred.has(item.id):item.favourite)increment('favorites');for(const key of clothingCategoryKeys(item))increment(key);};
 imported.forEach(item=>add(item,false));stock.forEach(item=>add(item,true));return counts;
}
export function setupCategoryCounts(c){
 const select=c.$('slot-filter'),options=[...select.options],labels=new Map(options.map(option=>[option.value,option.textContent]));let imported=c.getProject().items,stock=[],favorites=[],pending=false,previous='';
 function update(){pending=false;const tattoos=matchingTattoos(c.getProject().tattoos||[],c.$('gender-filter').value,c.$('search').value),counts=categoryCounts(imported,stock,favorites,tattoos),issueCount=imported.filter(item=>!item.reserveDrawable&&c.itemIssues(item).length).length;counts.issues=issueCount;const stamp=JSON.stringify(options.map(option=>counts[option.value]||0));if(stamp===previous)return;previous=stamp;const selected=select.value;
  for(const option of options){const count=counts[option.value]||0;option.textContent=labels.get(option.value)+(count?' ('+count.toLocaleString('en-US')+')':'');option.dataset.count=String(count);}
  const ordered=[...options].sort((a,b)=>a===b?0:a.value==='all'?-1:b.value==='all'?1:Number(!(counts[a.value]>0))-Number(!(counts[b.value]>0)));
  if(ordered.some((option,index)=>select.options[index]!==option))select.replaceChildren(...ordered);select.value=selected;
 }
 function schedule(){if(!pending){pending=true;requestAnimationFrame(update);}}
 document.addEventListener('clothroom-library',event=>{imported=event.detail?.categoryItems||c.getProject().items;schedule();});
 document.addEventListener('clothroom-stock-counts',event=>{if(event.detail){stock=event.detail.categoryItems;favorites=event.detail.favorites;}schedule();});
 document.addEventListener('clothroom-changed',schedule);document.addEventListener('clothroom-issues',schedule);schedule();
}
