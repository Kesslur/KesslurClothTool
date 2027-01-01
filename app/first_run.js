import {createWorkflowGuide} from './workflow_guide.js';
// First-time guidance uses the existing import, edit, save and export actions.
export function setupFirstRun(c){
 const {$,getProject,current,getBusy}=c;let preparingItem=null;document.body.classList.add('guided-ui');
 const flow=createWorkflowGuide();
 flow.id='workflow-guide';
 flow.insertAdjacentHTML('beforeend','<span id="workflow-tip">Start by importing a clothing pack.</span>');
 document.querySelector('.project-name').append(flow);
 const header=document.querySelector('.app-header'),studio=document.querySelector('.studio');
 const start=header.querySelector('.header-start'),actions=header.querySelector('.header-actions');
 const alignWorkflow=()=>{
  const bar=header.getBoundingClientRect(),pane=studio.getBoundingClientRect();
  const left=start.getBoundingClientRect().right+8;
  const right=actions.getBoundingClientRect().left-16;
  const width=flow.offsetWidth||1;
  const scale=Math.max(0,Math.min(1,(right-left)/width));
  const half=width*scale/2;
  const center=Math.max(left+half,Math.min(pane.left+pane.width/2,right-half));
  header.style.setProperty('--workflow-center',`${center-bar.left}px`);
  header.style.setProperty('--workflow-scale',scale);
 };
 const headerObserver=new ResizeObserver(alignWorkflow);
 for(const element of [header,studio,start,actions,flow])headerObserver.observe(element);
 const welcome=document.createElement('section');welcome.id='welcome-import';welcome.classList.add('import-drop-zone');welcome.setAttribute('aria-labelledby','welcome-title');welcome.innerHTML='<h2 id="welcome-title">Drop a clothing pack or folder here.</h2><button id="welcome-import-files" class="primary">Import clothing</button>';$('item-list').before(welcome);
 $('welcome-import-files').onclick=()=>$('add-button').click();
 $('add-button').textContent='＋ Import';$('add-button').title='Import clothing';$('add-button').setAttribute('aria-label','Import clothing options');
 const shortcuts=$('library-shortcuts');shortcuts.hidden=true;
 const categories=$('slot-filter');categories.hidden=false;categories.removeAttribute('aria-hidden');categories.setAttribute('aria-label','Clothing category');categories.add(new Option('Favorites','favorites'),1);categories.options[0].textContent='All clothing';categories.value='all';categories.add(new Option('Tattoos','tattoos'));categories.add(new Option('Issues','issues'),2);
 $('search').placeholder='Search clothing or notes…';
 const controls=$('item-controls'),basic=document.createElement('section');basic.id='item-basic-fields';
 for(const field of ['item-name','item-gender','item-component'].map(id=>$(id).closest('label'))){
  const caption=document.createElement('span');
  const control=field.querySelector('input,select');
  const label=field.textContent.trim();
  const text=field.firstChild;
  caption.textContent=text.nodeType===Node.TEXT_NODE?text.textContent.trim():label;
  caption.textContent+=':';
  field.replaceChildren(caption,control);
  basic.append(field);
 }
 const drawable=document.createElement('div');
 drawable.className='field';
 drawable.innerHTML='<label for="item-drawable">Drawable number:</label><input id="item-drawable" type="number" min="0" step="1" disabled><div class="drawable-stepper"><button id="drawable-earlier" type="button" aria-label="Move drawable earlier" title="Move earlier in the pack" disabled>↑</button><button id="drawable-later" type="button" aria-label="Move drawable later" title="Move later in the pack" disabled>↓</button></div>';
 basic.append(drawable);
 const advanced=document.createElement('details');
 advanced.id='item-advanced-tools';
 advanced.className='settings-group';
 advanced.innerHTML='<summary>Advanced tools</summary><div class="settings-content clothing-tool-sections"></div>';
 const toolSections=advanced.lastElementChild;
 controls.append(advanced);
 const textureTools=$('settings-textures');
 const textureQuick=document.createElement('section');
 textureQuick.id='texture-quick';
 textureQuick.setAttribute('aria-label','Texture variations');
 textureQuick.append($('texture-variation').closest('label'),$('texture-drop-zone'),$('variation-count'),$('texture-swatches'));
 const details=document.createElement('div');
 details.id='clothing-details-preview';
 const preview=document.createElement('div');
 preview.className='texture-preview-frame';
 preview.append($('texture-preview'),$('texture-preview-export'));
 details.append(basic,preview);
 controls.prepend(details,textureQuick);
 const modelTools=$('clothing-advanced');
 const exports=document.createElement('section');
 exports.className='clothing-tool-section clothing-tool-actions';
 exports.innerHTML='<h3>Export item</h3>';
 exports.append($('export-model'));
 const textures=textureTools.querySelector('.settings-content');
 textures.prepend($('material-editor'),$('texture-studio'),$('tool-atlas'));
 const clothTools=$('cloth-link').closest('details');
 const gameTools=$('game-metadata');
 toolSections.append($('settings-quick-fit'),$('settings-placement'),modelTools,textureTools,clothTools,$('settings-piece'),gameTools,$('outfit-settings'),exports);
 for(const disclosure of toolSections.querySelectorAll('details')){
  const section=document.createElement('section');
  section.className=disclosure===modelTools?'clothing-tool-section clothing-tool-actions':'clothing-tool-section';
  section.id=disclosure.id;
  section.hidden=disclosure.hidden;
  const summary=disclosure.querySelector(':scope > summary');
  const title=document.createElement('h3');
  title.textContent={'settings-quick-fit':'Fit','clothing-advanced':'Model tools','settings-textures':'Textures & materials'}[section.id]||summary.textContent;
  summary.remove();
  section.append(title,...disclosure.childNodes);
  disclosure.replaceWith(section);
 }
 // Keep the existing label associations and editor controls when styling the fields.
 for(const label of toolSections.querySelectorAll('label')){
  const field=label.querySelector(':scope > :is(select, textarea, input:not([type=checkbox], [type=radio], [type=hidden]))');
  if(!field)continue;
  const text=[...label.childNodes].filter(node=>node.nodeType===Node.TEXT_NODE&&node.textContent.trim());
  if(text.length){
   const caption=document.createElement('span');
   caption.textContent=text.map(node=>node.textContent.trim()).join(' ').replace(/:$/,'')+':';
   text.forEach(node=>node.remove());
   label.prepend(caption);
  }
  label.classList.add('clothing-inline-field');
 }
 $('quick-wear').hidden=true;$('quick-hide').hidden=true;for(const option of $('quick-body').options){if(option.value==='sleeves')option.textContent='Reduce visible skin';if(option.value==='bare')option.textContent='Full arms';}
 const toolbar=document.createElement('section');toolbar.id='selected-item-actions';toolbar.innerHTML='<div class="button-row"><button id="selected-equip" class="primary" type="button">Equip</button><button id="selected-favorite" type="button" aria-pressed="false"><span aria-hidden="true">☆</span> Favorite</button></div>';controls.before(toolbar);$('selected-equip').onclick=()=>{if(current())c.toggleEquip(current().id);};
 const favorite=$('selected-favorite');
 favorite.onclick=()=>{const item=current();if(!item)return;item.favourite=!item.favourite;c.changed();c.renderList();};
 const preparation=document.createElement('span');preparation.id='preview-preparation';preparation.className='visually-hidden';preparation.setAttribute('role','status');preparation.setAttribute('aria-live','polite');document.querySelector('.catalog-filters').append(preparation);
 document.addEventListener('clothroom-preview-progress',event=>{const {ready,total,unavailable}=event.detail;preparation.textContent=total?ready+' of '+total+' previews ready'+(unavailable?' · '+unavailable+' unavailable':''):'';});
 let updatePending=false;
 function update(){updatePending=false;const project=getProject(),empty=!project.items.length&&!project.tattoos?.length,item=current(),dialog=$('export-dialog');welcome.hidden=!empty;
  const libraryProgress=document.querySelector('.library-import-progress');
  if(libraryProgress){
   if(empty&&!welcome.contains(libraryProgress))$('welcome-import-files').after(libraryProgress);
   else if(!empty&&welcome.contains(libraryProgress))document.querySelector('.library-heading').after(libraryProgress);
  }
  $('add-button').hidden=empty;document.body.classList.toggle('library-empty',empty);toolbar.hidden=!item;
  if(item){const preparing=preparingItem===item.id;
   $('selected-equip').textContent=preparing?'Preparing…':item.visible?'Unequip':'Equip';
   favorite.disabled=getBusy();
   $('selected-equip').disabled=getBusy()||!!item.reserveDrawable;
   favorite.setAttribute('aria-pressed',String(!!item.favourite));
   favorite.firstElementChild.textContent=item.favourite?'★':'☆';
   $('selected-equip').setAttribute('aria-busy',String(preparing));$('selected-equip').setAttribute('aria-label',(item.visible?'Unequip ':'Equip ')+item.name);}
  const phase=dialog.open?($('export-final').hidden?'review':'export'):empty?'import':'edit';for(const step of flow.querySelectorAll('[data-workflow]')){if(step.dataset.workflow===phase)step.setAttribute('aria-current','step');else step.removeAttribute('aria-current');}
  $('workflow-tip').textContent=({import:'Start by importing a clothing pack.',edit:'Select to edit · Equip to try on.',review:'Review issues before choosing your export format.',export:'Choose FiveM resources or an editable project ZIP.'})[phase];
 }
 function schedule(){if(!updatePending){updatePending=true;requestAnimationFrame(update);}}
 for(const event of ['clothroom-ready','clothroom-library','clothroom-inspector','clothroom-character','clothroom-busy','clothroom-idle','clothroom-tab'])document.addEventListener(event,schedule);
 document.addEventListener('clothroom-equip-progress',event=>{preparingItem=event.detail.id;schedule();});
 new MutationObserver(schedule).observe($('export-dialog'),{subtree:true,attributes:true,attributeFilter:['open','hidden']});update();
}
