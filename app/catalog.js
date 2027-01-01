// Keep DOM and GPU work bounded even when a pack contains thousands of pieces.
export class VirtualCatalog {
 constructor(element){this.element=element;element.style.overflowAnchor='none';this.imported=[];this.stock=[];this.stockCard=null;this.key='';this.pending=0;this.metrics=null;this.nodes=new Map();this.content=document.createElement('div');this.content.className='catalog-content';element.replaceChildren(this.content);element.addEventListener('scroll',()=>this.schedule(),{passive:true});this.observer=new ResizeObserver(()=>this.schedule());this.observer.observe(element);element.classList.add('virtual-catalog');}
 anchor(){const m=this.metrics;if(!m||this.element.scrollTop===0)return null;const index=Math.floor(this.element.scrollTop/m.stride)*m.cols,entry=this.imported[index]||this.stock[index-this.imported.length];return entry?{id:entry.id,offset:this.element.scrollTop% m.stride}:null;}
 resetScroll(){this.restore=null;this.element.scrollTop=0;this.paint();}
 setImported(rows,card,key,savedAnchor=null){const anchor=savedAnchor||(key===this.key?this.anchor():null);this.imported=rows;this.importedCard=card;this.element.dataset.importedMatches=rows.length;this.nodes.clear();if(key!==this.key){this.key=key;this.metrics=null;this.element.scrollTop=0;}if(anchor)this.restore=anchor;this.paint();}
 setStock(rows,card){this.restore=this.anchor();this.stock=rows;this.stockCard=card;this.nodes.clear();this.paint();}
 schedule(){if(this.pending)return;this.pending=requestAnimationFrame(()=>{this.pending=0;this.paint();});}
 paint(){const el=this.element,mode=el.closest('.library').dataset.view||'grid',style=getComputedStyle(el),gap=parseFloat(style.rowGap)||0,width=Math.max(1,el.clientWidth-(parseFloat(style.paddingLeft)||0)-(parseFloat(style.paddingRight)||0)),cols=mode==='list'?1:Math.max(1,Math.floor((width+gap)/(132+gap))),height=mode==='list'?114:248,stride=height+gap,total=this.imported.length+this.stock.length,rows=Math.ceil(total/cols);
  let restore=this.restore;this.restore=null;if(!restore&&this.metrics&&(this.metrics.cols!==cols||this.metrics.stride!==stride))restore=this.anchor();const fullHeight=rows?rows*height+Math.max(0,rows-1)*gap:230;this.content.style.height=fullHeight+'px';this.content.style.width=width+'px';
  if(restore&&el.clientHeight===0)this.restore=restore;
  else if(restore){let at=this.imported.findIndex(e=>e.id===restore.id);if(at<0){const stockAt=this.stock.findIndex(e=>e.id===restore.id);if(stockAt>=0)at=this.imported.length+stockAt;}if(at>=0)el.scrollTop=Math.floor(at/cols)*stride+Math.min(restore.offset,height-1);}
  const top=el.scrollTop;this.metrics={cols,stride};let first=Math.max(0,Math.floor(top/stride)-2),last=Math.min(rows,Math.ceil((top+el.clientHeight)/stride)+2);if(first>=rows){first=Math.max(0,rows-1);last=rows;}const children=[],next=new Map(),cardWidth=(width-(cols-1)*gap)/cols;
  for(let index=first*cols;index<Math.min(total,last*cols);index++){const imported=index<this.imported.length,entry=imported?this.imported[index]:this.stock[index-this.imported.length],key=(imported?'i:':'s:')+entry.id,node=this.nodes.get(key)||(imported?this.importedCard(entry):this.stockCard(entry));node.setAttribute('aria-posinset',index+1);node.setAttribute('aria-setsize',total);Object.assign(node.style,{position:'absolute',top:Math.floor(index/cols)*stride+'px',left:(index%cols)*(cardWidth+gap)+'px',width:cardWidth+'px',height:height+'px',margin:'0'});next.set(key,node);children.push(node);}
  if(!total){const empty=document.createElement('div');empty.className='empty-library';empty.textContent=this.key?'No clothing matches these filters.':'Your next outfit starts here. Use + to add clothing.';children.push(empty);}
  // Leave overlapping cards attached: scrolling should not restart images or
  // discard keyboard focus on a card that is still in the visible window.
  const retained=new Set(children);for(const node of [...this.content.children])if(!retained.has(node))node.remove();
  let cursor=this.content.firstChild;for(const node of children){if(node===cursor)cursor=cursor.nextSibling;else this.content.insertBefore(node,cursor);}
  this.nodes=next;el.scrollTop=top;el.dataset.renderedCount=Math.min(total,last*cols)-first*cols;el.dataset.totalMatches=total;document.dispatchEvent(new Event('clothroom-window'));
 }
}

export function libraryMatch(item,$,project){
 const favourites=$('library-favourites')?.getAttribute('aria-pressed')==='true';
 return !favourites||item.favourite;
}

const primaryCategories={jbib:'tops',lowr:'legs',feet:'feet'};

export function rigCategory(item,options){
 const headComponent=headAccessoryCategory(item);
 if(headComponent&&options.includes(headComponent)&&(!item.component||item.component==='jbib'))return headComponent;
 const source=item.rigPskSource?.sourceName||item.rigSource?.sourceName||item.sourceName||'';
 if(options.includes('uppr')&&(!item.component||item.component==='jbib')&&
    /(?:^|[_ -])gloves?(?:[_ -]\d+)?\.psk$/i.test(source))return 'uppr';
 if(options.includes(item.component))return item.component;
 const name=[item.name,item.sourceName].filter(Boolean).join(' ').replace(/([a-z])([A-Z])/g,'$1 $2').toLowerCase();
 const vocabulary=[
  ['lowr',/\b(?:pants?|trousers?|jeans|joggers?|shorts|leggings|skirts?|chinos)\b/],
  ['feet',/\b(?:boots?|shoes?|sneakers?|trainers?|sandals?)\b/],
  ['p_head',/\b(?:hats?|helmets?|beanies?|headsets?|berets?)\b/],
  ['p_eyes',/\b(?:glasses|goggles|eyewear|sunglasses)\b/],
  ['berd',/\b(?:face mask|balaclava)\b/],
  ['hand',/\b(?:backpacks?|rucksacks?|satchels?)\b/],
  ['task',/\b(?:plate carrier|armor vest|armour vest|vests?)\b/],
 ];
 const words=name.replace(/[^a-z0-9]+/g,' ');
 return vocabulary.find(([component,pattern])=>options.includes(component)&&pattern.test(words))?.[0]||'jbib';
}

export function headAccessoryCategory(item){
 const name=[item.name,item.sourceName,item.targetName,item.rigSource?.sourceName].filter(Boolean).join(' ')
  .replace(/([a-z])([A-Z])/g,'$1 $2').replace(/[^a-z0-9]+/gi,' ').toLowerCase();
 if(/\b(?:gas ?masks?|respirators?)\b/.test(name))return 'berd';
 if(/\b(?:nvg|night vision)\b/.test(name))return 'p_eyes';
 return null;
}

export function clothingCategoryKeys(item){
 const {component}=item;
 return component?[Object.hasOwn(primaryCategories,component)?primaryCategories[component]:'component:'+component]:[];
}

export function matchesClothingCategory(item,category){
 return category==='all'||category==='favorites'||clothingCategoryKeys(item).includes(category);
}

export function matchingTattoos(tattoos,gender,search){
 const term=search.trim().toLowerCase();
 return tattoos.map((tattoo,index)=>({tattoo,index})).filter(({tattoo})=>
  (gender==='all'||(tattoo.gender||'custom')===gender)&&String(tattoo.name||'').toLowerCase().includes(term));
}

export function propAttachmentBone(bones,component){
 const side=component==='p_lwrist'?'L':component==='p_rwrist'?'R':null;
 if(!side)return bones.find(bone=>bone.name==='SKEL_Head');
 return bones.find(bone=>bone.name==='RB_'+side+'_ForeArmRoll')
  ||bones.find(bone=>bone.name==='SKEL_'+side+'_Hand');
}
