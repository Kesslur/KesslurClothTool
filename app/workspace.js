import {isNativePlaceholder} from './reserved_drawables.js';

export function setupWorkspace(c){
 const {$,getProject,setProject,getRoom,api,task,remember,changed,rebuild,current,select,unequip,toast,renderList,renderInspector,download}=c;
 let projectId=null,states=[],cursor=-1,restoring=false,timer,pendingChange=false;const picked=new Set(),thumbnailIds=new Set();
 const snapshot=()=>{
  const clean=JSON.parse(JSON.stringify(getProject(),(key,value)=>{if(key==='thumbnail'&&value)thumbnailIds.add(value);return ['thumbnail','thumbnailKey','thumbnailVersion','thumbnailError','thumbnailAppearance'].includes(key)?undefined:value;}));
  const referenced=new Set();JSON.stringify({...clean,assets:undefined},(_,value)=>{if(typeof value==='string'&&/^[a-f0-9]{64}$/.test(value))referenced.add(value);return value;});
  clean.assets=clean.assets.filter(asset=>!thumbnailIds.has(asset.id)||referenced.has(asset.id));return JSON.stringify(clean);
 };
 function syncUndo(){const disabled=restoring||c.getBusy()||!projectId||!(cursor>0||pendingChange);$('global-undo').disabled=disabled;$('global-undo').title=disabled?'No project change to undo':'Undo last project change (Ctrl+Z)';$('global-redo').disabled=restoring||c.getBusy()||cursor>=states.length-1||pendingChange;const draft=c.configurationHistory.status();if(draft){$('global-undo').disabled=!draft.undo;$('global-redo').disabled=!draft.redo;$('global-undo').title='Undo Configure edit (Ctrl+Z)';}if($('bulk-undo'))$('bulk-undo').disabled=disabled;if($('bulk-redo'))$('bulk-redo').disabled=restoring||c.getBusy()||cursor>=states.length-1;}
 function reset(){const id=getProject().id;if(projectId!==id){clearTimeout(timer);projectId=id;thumbnailIds.clear();states=[snapshot()];cursor=0;pendingChange=false;picked.clear();}syncUndo();}
 function resetHistory(){projectId=null;reset();}
 function capture(){reset();if(restoring)return;pendingChange=false;const state=snapshot();if(state!==states[cursor]){states.splice(cursor+1);states.push(state);let size=states.reduce((total,s)=>total+s.length*2,0);while(states.length>100||(size>64*1024*1024&&states.length>2))size-=states.shift().length*2;cursor=states.length-1;}syncUndo();}
 document.addEventListener('clothroom-ready',resetHistory);
 document.addEventListener('clothroom-changed',()=>{if(restoring)return;reset();pendingChange=true;syncUndo();clearTimeout(timer);timer=setTimeout(capture,250);});
 document.addEventListener('clothroom-history-checkpoint',()=>{clearTimeout(timer);capture();});
 document.addEventListener('clothroom-busy',syncUndo);document.addEventListener('clothroom-idle',syncUndo);
 async function undo(delta){clearTimeout(timer);capture();const next=cursor+delta;if(next<0||next>=states.length){syncUndo();return;}const previous=getProject(),previousCursor=cursor,selection=current()?.id??null;restoring=true;syncUndo();try{cursor=next;setProject(JSON.parse(states[cursor]));await rebuild(null,selection);changed();}catch(error){cursor=previousCursor;setProject(previous);await rebuild(null,selection);throw error;}finally{restoring=false;pendingChange=false;syncUndo();}}
 document.addEventListener('clothroom-configuration-history',syncUndo);
 function step(delta){
  if(c.configurationHistory.status())return c.configurationHistory.step(delta);
  return task(()=>undo(delta),delta<0?'Undoing project change…':'Redoing project change…');
 }
 $('global-redo').onclick=()=>step(1);
 $('global-undo').onclick=()=>step(-1);
 document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&['z','y'].includes(e.key.toLowerCase())&&!e.target.closest('input,textarea,[contenteditable=true]')&&!$('paint-dialog').open){e.preventDefault();step(e.key.toLowerCase()==='y'||e.shiftKey?1:-1);}});
 const header=document.createElement('div');header.className='button-row';header.innerHTML='<button id="project-tools">Project tools</button><button id="project-history">History</button>';$('check-pack').before(header);
 const history=document.createElement('dialog');history.className='studio-dialog';history.id='history-dialog';history.innerHTML='<button class="dialog-close">×</button><h2>Go back to a saved version.</h2><p class="helper">Restore the project, selected garment or its selected colour. Assets stay on this computer.</p><div id="history-list"></div>';document.body.append(history);history.querySelector('.dialog-close').onclick=()=>history.close();
 $('project-history').onclick=()=>task(async()=>{const rows=await api('history/'+getProject().id);$('history-list').replaceChildren(...rows.map(row=>{const card=document.createElement('div');card.className='history-row';const label=document.createElement('p');label.textContent=new Date(row.time).toLocaleString()+' · '+row.label;card.append(label);for(const[kind,label]of [['project','Restore project'],['item','Restore garment'],['variation','Restore colour']]){const button=document.createElement('button');button.textContent=label;button.disabled=kind!=='project'&&!current();button.onclick=()=>task(async()=>{const result=await api('history-restore',{project:getProject(),restore:row.id,item:kind==='project'?null:current()?.id,variation:kind==='variation'?current()?.nativeTextureSource:null});setProject(result);await rebuild();changed();capture();history.close();toast('Saved version restored.');});card.append(button);}return card;}));history.showModal();});
 const tools=document.createElement('dialog');tools.className='studio-dialog';tools.id='workspace-tools';tools.innerHTML='<button class="dialog-close">×</button><h2>Organise your wardrobe.</h2><p class="helper">Choose garments below for bulk editing. Library checkboxes keep pieces equipped while trying on other clothing.</p><label class="field">Garments to edit<select id="bulk-selection" multiple size="7"></select></label><div class="button-row"><button id="bulk-all">Select all</button><button id="bulk-none">Clear selection</button><button id="bulk-undo">Undo</button><button id="bulk-redo">Redo</button></div><label class="field">Find in names<input id="bulk-find"></label><label class="field">Replace with<input id="bulk-replace"></label><button id="bulk-rename">Rename selection</button><label class="field">Tags, separated by commas<input id="bulk-tags" placeholder="Police, Summer, Favourite"></label><button id="bulk-tag">Set tags</button><label class="field">Clothing category<select id="bulk-component"></select></label><button id="bulk-retype">Change category</button><div class="button-row"><button id="bulk-duplicate">Duplicate selection</button><button id="bulk-delete">Remove selection</button></div><label class="field">Order<select id="bulk-sort"><option value="name">Name</option><option value="source">Original source number</option><option value="reverse">Reverse current order</option></select></label><button id="bulk-order">Apply order</button><h3>Preview layout</h3><label class="field">Workspace<select id="workspace-layout"><option value="standard">Library · preview · editor</option><option value="wide">Larger preview</option><option value="focus">Preview only</option></select></label><div class="button-row"><button id="export-images">Export clothing images</button><button id="texture-compare">Compare textures</button></div><div id="texture-comparison" hidden><label class="field">Left<select id="compare-left"></select></label><label class="field">Right<select id="compare-right"></select></label><div class="compare-images"><img id="compare-image-left"><img id="compare-image-right"></div><label class="slider-field">Zoom<input id="compare-zoom" type="range" min="1" max="5" step=".1" value="1"></label></div>';document.body.append(tools);tools.querySelector('.dialog-close').onclick=()=>tools.close();
 const categories={head:'Head',berd:'Mask',hair:'Hair',uppr:'Arms / torso',lowr:'Pants',hand:'Bag',feet:'Shoes',teef:'Neck',accs:'Accessory',task:'Vest',decl:'Decal',jbib:'Top',p_head:'Hat',p_eyes:'Glasses',p_ears:'Ear accessory',p_lwrist:'Left wrist',p_rwrist:'Right wrist'};for(const[key,value]of Object.entries(categories))$('bulk-component').add(new Option(value,key));
 const restoreDrawables=document.createElement('button');
 restoreDrawables.id='bulk-restore-drawables';
 restoreDrawables.type='button';
 restoreDrawables.textContent='Restore selected drawable slots';
 restoreDrawables.hidden=true;
 $('bulk-order').after(restoreDrawables);
 const canRestoreDrawable=item=>item.reserveDrawable&&item.nativeSource&&!item.isPedBody&&!isNativePlaceholder(item);
 const selectedActions=['bulk-rename','bulk-tag','bulk-retype','bulk-duplicate','bulk-delete'];
 function syncBulkActions(){
  for(const id of selectedActions)$(id).disabled=!picked.size;
  const project=getProject(),reserved=project.items.filter(canRestoreDrawable);
  restoreDrawables.hidden=!reserved.length;
  restoreDrawables.disabled=project.buildSettings?.mode==='replace-original'||!reserved.some(item=>picked.has(item.id));
 }
 function refreshBulkSelection(){
  const items=getProject().items;
  const ids=new Set(items.map(item=>item.id));
  for(const id of picked)if(!ids.has(id))picked.delete(id);
  $('bulk-selection').replaceChildren(...items.map(item=>new Option(item.name+(item.reserveDrawable?' · Reserved':''),item.id,false,picked.has(item.id))));
  syncBulkActions();
 }
 $('bulk-selection').onchange=()=>{picked.clear();for(const option of $('bulk-selection').selectedOptions)picked.add(option.value);syncBulkActions();};
 function targets(){return getProject().items.filter(i=>picked.has(i.id));}
 function refresh(){reset();for(const row of document.querySelectorAll('#item-list [data-item]')){if(row.querySelector('.bulk-pick'))continue;const item=getProject().items.find(i=>i.id===row.dataset.item);if(!item)continue;const input=document.createElement('input');input.type='checkbox';input.className='bulk-pick wear-pin';input.setAttribute('aria-label','Keep '+item.name+' equipped');input.title='Keep equipped when trying other clothing';input.checked=!!item.keepEquipped;input.addEventListener('click',e=>e.stopPropagation());input.onchange=()=>{if(!input.checked){unequip(item);return;}item.keepEquipped=true;select(item.id);changed();};(row.querySelector('.item-swatch')||row).append(input);}}
 document.addEventListener('clothroom-library',()=>{refresh();if(tools.open)refreshBulkSelection();});document.addEventListener('clothroom-window',refresh);
 $('project-tools').onclick=()=>{capture();refreshBulkSelection();tools.showModal();};$('bulk-all').onclick=()=>{getProject().items.forEach(i=>picked.add(i.id));for(const option of $('bulk-selection').options)option.selected=true;syncBulkActions();};$('bulk-none').onclick=()=>{picked.clear();for(const option of $('bulk-selection').options)option.selected=false;syncBulkActions();};$('bulk-undo').onclick=()=>task(()=>undo(-1));$('bulk-redo').onclick=()=>task(()=>undo(1));
 const mutate=(fn,allowWholeLibrary=false)=>task(async()=>{const items=allowWholeLibrary&&!picked.size?[...getProject().items]:targets();if(!items.length)return;capture();await fn(items);renderList();renderInspector();changed();capture();toast('Selection updated. Undo is available.');});
 restoreDrawables.onclick=()=>{
  if(!restoreDrawables.disabled&&!c.getBusy())return mutate(items=>{
   for(const item of items.filter(canRestoreDrawable))item.reserveDrawable=false;
  });
 };
 $('bulk-rename').onclick=()=>mutate(items=>{const find=$('bulk-find').value;if(!find)throw Error('Enter the text to replace.');items.forEach(i=>i.name=i.name.split(find).join($('bulk-replace').value));});
 $('bulk-tag').onclick=()=>mutate(items=>{const tags=$('bulk-tags').value.split(',').map(t=>t.trim()).filter(Boolean);items.forEach(i=>i.tags=tags);});
 $('bulk-retype').onclick=()=>mutate(items=>{items.forEach(i=>{i.component=$('bulk-component').value;i.slot={jbib:'tops',uppr:'tops',lowr:'legs',feet:'feet'}[i.component]||'accessories';i.forceNew=true;});});
 $('bulk-duplicate').onclick=()=>mutate(items=>{for(const item of items){const copy=structuredClone(item);copy.id=crypto.randomUUID();copy.name+=' copy';copy.visible=false;copy.forceNew=true;getProject().items.push(copy);}});
 $('bulk-delete').onclick=()=>mutate(items=>{const ids=new Set(items.map(i=>i.id));getProject().items=getProject().items.filter(i=>!ids.has(i.id));ids.forEach(id=>getRoom().removeItem(id));});
 $('bulk-order').onclick=()=>mutate(items=>{const mode=$('bulk-sort').value;if(mode==='reverse')items.reverse();else items.sort((a,b)=>mode==='name'?a.name.localeCompare(b.name,undefined,{numeric:true}):(a.sourceDrawable||0)-(b.sourceDrawable||0));items.forEach((item,index)=>item.order=index);},true);
 $('workspace-layout').onchange=()=>{const layout=$('workspace-layout').value;document.body.dataset.layout=layout;localStorage.setItem('clothroom-layout',layout);getRoom()?.resize();};document.body.dataset.layout=localStorage.getItem('clothroom-layout')||'standard';
 $('export-images').onclick=()=>task(async()=>{const images=[];for(const item of picked.size?targets():getProject().items){const data=await getRoom().thumbnail(item,getProject().assets);images.push({name:item.name+'.png',data:data.split(',')[1]});}download(await api('image-export',{images},true),'clothing-images.zip');});
 $('texture-compare').onclick=()=>{const assets=getProject().assets.filter(a=>/\.(png|jpe?g|webp|dds)$/i.test(a.name));for(const side of ['left','right'])$('compare-'+side).replaceChildren(...assets.map(a=>new Option(a.name,a.id)));$('texture-comparison').hidden=false;updateComparison();};
 async function updateComparison(){for(const side of ['left','right']){const id=$('compare-'+side).value;if(!id)continue;const record=await api('image-preview',{id});$('compare-image-'+side).src='/assets/'+record.id+'/'+encodeURIComponent(record.name);}}
 for(const side of ['left','right'])$('compare-'+side).onchange=()=>task(updateComparison);$('compare-zoom').oninput=()=>document.querySelectorAll('.compare-images img').forEach(i=>i.style.transform='scale('+$('compare-zoom').value+')');
 return{capture,undo,resetHistory};
}
