// Presentation only: keep project data and existing editor handlers as the source of truth.
export function setupPolish(c){
 const {$,getProject,getRoom,select,changed,renderList,exportClothingFiles,unequip,unequipAll}=c;
 document.body.classList.add('polished');
 function group(id,title,parent,nodes,open=false){
  const candidates=[...new Set(nodes.filter(Boolean))].filter(node=>parent.contains(node));if(!candidates.length)return null;
  const details=document.createElement('details');details.id=id;details.className='settings-group';const summary=document.createElement('summary');summary.textContent=title;details.append(summary);const content=document.createElement('div');content.className='settings-content';details.append(content);
  parent.insertBefore(details,candidates[0]);candidates.forEach(node=>content.append(node));
  const key='kesslur-section:'+id;details.open=(localStorage.getItem(key)??String(open))==='true';details.addEventListener('toggle',()=>localStorage.setItem(key,String(details.open)));return details;
 }
 const controls=$('item-controls');
 function roots(ids,parent=controls){return [...new Set(ids.map(id=>$(id)).filter(Boolean).map(node=>{while(node.parentElement!==parent&&node.parentElement)node=node.parentElement;return node.parentElement===parent&&node.id!=='clothing-advanced'&&!node.classList.contains('settings-group')?node:null;}).filter(Boolean))];}
 group('settings-piece','Piece details',controls,roots(['item-name','item-gender','item-slot']),false);
 group('settings-textures','Textures & colour',controls,roots(['texture-variation','texture-swatches','variation-count','variation-add','variation-copy','variation-delete','texture-preview','replace-texture','paint-texture','texture-export-format','export-texture','item-colour','roughness','clear-texture']),true);
 group('settings-quick-fit','Fit with character',controls,roots(['quick-fit']),false);
 // Pull the precise controls out of older nested quick/advanced wrappers.
 for(const id of ['replace-model','transform-modes','gizmo-toggle','axis-inputs','reset-fit','bind-rig','binding-info']){const node=$(id);if(node)controls.append(node.closest('label')||node);}
 const placement=group('settings-placement','Model & placement',controls,roots(['replace-model','transform-modes','gizmo-toggle','axis-inputs','reset-fit','bind-rig','binding-info']),false);if(placement&&$('clothing-advanced'))controls.insertBefore(placement,$('clothing-advanced'));
 $('clothing-advanced')?.querySelectorAll('h3').forEach(node=>{if(node.textContent==='Precise model transforms')node.remove();});
 controls.querySelectorAll(':scope > .divider').forEach(node=>node.remove());
 controls.querySelectorAll(':scope > h3').forEach(node=>{if(node.textContent==='Model & fit')node.remove();});
 controls.querySelectorAll(':scope > p').forEach(node=>{if(node.textContent.startsWith('Adjust the preview'))node.remove();});
 controls.querySelector(':scope > .control-heading')?.remove();$('quick-fit')?.querySelector('h3')?.remove();
 if($('clothing-advanced'))$('clothing-advanced').classList.add('settings-group');
 const character=$('character-panel'),body=$('body-controls');
 const wardrobe=group('settings-wardrobe','Body & GTA wardrobe',character,[body]);
 body.querySelector(':scope > .divider')?.remove();
 body.querySelector(':scope > h3')?.remove();
 $('body-head').closest('label').before(
  $('hair-colour'),
  $('body-hide-top').closest('label')
 );
 const pedProject=$('ped-project-settings');
 pedProject.classList.add('settings-group');
 pedProject.querySelector('summary').after($('import-ped'),$('reset-ped'));
 const animations=group('settings-animations','Other Animations',character,roots(['clip-select','clip-info','game-animations'],character));
 const display=group('settings-display','Preview display',character,roots(['body-visible','wireframe','skeleton-visible','auto-rotate'],character));
 const outfits=$('settings-outfits');
 const advanced=group('character-advanced-tools','Advanced tools',character,[wardrobe,pedProject,animations,display,outfits]);
 const basic=document.createElement('div');
 basic.id='character-body-basic';
 basic.append(...['uppr','lowr','feet'].map(component=>$('body-'+component).closest('label')));
 advanced.before(basic);
 character.querySelectorAll(':scope > h3').forEach(node=>{if(node.textContent==='Character animations')node.remove();});
 character.querySelectorAll(':scope > .divider').forEach(node=>node.remove());
 // Put storage explanations with Help instead of repeating them in the fitting controls.
 const storage=$('storage-path'),heading=[...character.querySelectorAll(':scope > h3')].find(node=>node.textContent==='What stays local?');
 if(heading){const info=heading.nextElementSibling;const section=document.createElement('details');section.id='local-storage-privacy';section.className='settings-group';section.innerHTML='<summary>Local storage & privacy</summary>';$('advanced-library-actions').append(section);if(info)section.append(info);section.append(storage);heading.remove();}
 const strip=document.createElement('section');strip.id='outfit-strip';strip.hidden=true;strip.setAttribute('aria-label','Currently equipped clothing');strip.innerHTML='<div class="outfit-controls"><div class="outfit-heading"><span class="eyebrow">Your Outfit</span><span id="outfit-count"></span></div><div class="outfit-actions"><button type="button" id="unequip-current-outfit">Unequip All</button><button type="button" id="export-current-outfit" title="Export equipped GTA clothing and textures in one ZIP">Export Outfit</button></div></div><div id="outfit-items"></div>';document.querySelector('.library').append(strip);
 const outfitItems=$('outfit-items');
 function equipped(project){
  const gender=project.gender||'male';
  const imported=project.items.filter(i=>!i.reserveDrawable&&i.visible&&(!i.gender||i.gender===gender||project.ped));
  const stock=Object.values(project.stockOutfits?.[gender]||{}).filter(i=>getRoom()?.items.get(i.id)?.visible);
  return [...imported,...stock];
 }
 $('export-current-outfit').onclick=()=>exportClothingFiles(equipped(getProject()),true);
 $('unequip-current-outfit').onclick=unequipAll;
 strip.addEventListener('wheel',event=>{
  const {deltaMode,deltaX,deltaY}=event;
  if(event.ctrlKey||event.shiftKey||Math.abs(deltaY)<=Math.abs(deltaX)||outfitItems.scrollWidth<=outfitItems.clientWidth)return;
  const unit=deltaMode===1?16:deltaMode===2?outfitItems.clientWidth:1;
  outfitItems.scrollLeft+=deltaY*unit;
  event.preventDefault();
 },{passive:false});
 let scheduled=false,outfitStamp=null;
 function update(){scheduled=false;const project=getProject(),itemIndex=new Map(project.items.map(i=>[i.id,i])),worn=equipped(project);strip.hidden=!worn.length;$('outfit-count').textContent=worn.length+' piece'+(worn.length===1?'':'s');
  const stamp=JSON.stringify([project.id,worn.map(i=>[i.id,i.name,i.thumbnail,i.keepEquipped])]);if(stamp!==outfitStamp){outfitStamp=stamp;const assets=new Map(project.assets.map(a=>[a.id,a]));$('outfit-items').replaceChildren(...worn.map(item=>{const imported=itemIndex.has(item.id);const chip=document.createElement('div');chip.className='outfit-chip'+(item.keepEquipped?' pinned':'');const button=document.createElement(imported?'button':'span');if(imported)button.dataset.outfitSelect=item.id;button.className='outfit-select';button.title=item.name;const record=assets.get(item.thumbnail);if(record){const image=new Image();image.src='/assets/'+record.id+'/'+encodeURIComponent(record.name);image.alt='';button.append(image);}const name=document.createElement('span');name.textContent=item.name;button.append(name);chip.append(button);const remove=document.createElement('button');remove.dataset.outfitRemove=item.id;remove.textContent='×';remove.title='Remove from outfit';remove.setAttribute('aria-label','Remove '+item.name+' from outfit');chip.append(remove);return chip;}));}
  for(const row of document.querySelectorAll('#item-list [data-item]')){const item=itemIndex.get(row.dataset.item);if(!item)continue;row.classList.toggle('pinned',!!item.keepEquipped);row.dataset.equipped=String(!!item.visible);const indicator=row.querySelector('.equipped-indicator');if(indicator)indicator.textContent=item.keepEquipped?'Pinned':item.visible?'Equipped':'';const input=row.querySelector('.wear-pin');if(input)input.checked=!!item.keepEquipped;}
 }
 function schedule(){if(!scheduled){scheduled=true;requestAnimationFrame(update);}}
 strip.onclick=event=>{const button=event.target.closest('button');if(!button)return;const id=button.dataset.outfitSelect||button.dataset.outfitRemove;if(!id)return;const item=getProject().items.find(i=>i.id===id);if(!item){
  const stock=getProject().stockOutfits?.[getProject().gender||'male'];
  const component=Object.keys(stock||{}).find(key=>stock[key].id===button.dataset.outfitRemove);
  if(component){getRoom().removeItem(stock[component].id);delete stock[component];renderList();changed();}
  return;
 }if(button.dataset.outfitSelect){c.inspectItem(id);return;}unequip(item);};
 for(const event of ['clothroom-ready','clothroom-library','clothroom-window','clothroom-changed','clothroom-wear'])document.addEventListener(event,schedule);
 // Keep helper copy concise without changing any actions or available formats.
 $('search').placeholder='Search clothing, tags or notes…';$('replace-model').textContent='Replace model';$('bind-rig').closest('label').lastChild.textContent=' Attach to ped skeleton';
 schedule();
}
