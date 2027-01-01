export function setupCatalogLayout(c){
 const {$,getRoom,tab}=c;
 document.body.classList.add('catalog-layout');
 const library=document.querySelector('.library'),heading=library.querySelector('.library-heading'),studioBar=document.querySelector('.studio-bar'),inspector=document.querySelector('.inspector');
 heading.querySelector('h2').textContent='Clothing library';heading.querySelector('h2').append($('item-count'),$('thumbnail-count'),$('variation-preview-count'));
 const tools=document.createElement('details');
 tools.id='advanced-library-actions';
 tools.className='settings-group';
 tools.innerHTML='<summary>Advanced library actions</summary>';
 tools.append(library.querySelector('.library-bottom'));
 const importer=$('add-dialog');
 importer.append(tools);
 $('import-resource').hidden=true;
 tools.addEventListener('click',event=>{if(event.target.closest('button'))importer.close();});
 importer.addEventListener('close',()=>{tools.open=false;});
 const filters=document.createElement('div');filters.className='catalog-filters';$('save-state').after(filters);
 const searchRow=document.createElement('div');searchRow.className='catalog-search-row';searchRow.append($('save-state'),$('search'));
 const filterRow=document.createElement('div');filterRow.className='catalog-filter-row';
 const views=document.createElement('div');views.className='catalog-views';views.innerHTML='<button id="catalog-grid" aria-label="Thumbnail grid" aria-pressed="true">▦ Grid</button><button id="catalog-list" aria-label="Compact list" aria-pressed="false">☷ List</button>';
 filterRow.append($('gender-filter'),$('slot-filter'),views);
 filters.innerHTML='<button type="button" id="import-issue-scope" aria-label="Clear import filter and show all clothing issues" title="Show all clothing issues" hidden>Last import ×</button>';
 filters.prepend(searchRow,filterRow);filters.after($('library-shortcuts'));
 $('import-issue-scope').onclick=c.clearImportIssueScope;
 library.querySelector('.filter-row').remove();
 const tabs=document.querySelector('.inspector-tabs');studioBar.querySelector('div').remove();inspector.prepend(tabs);
 const actions=studioBar.querySelector('.view-actions');studioBar.insertBefore(document.querySelector('.animation-bar'),actions);
 const speed=$('speed-presets'),playback=document.createElement('div');playback.className='playback-controls';playback.setAttribute('role','group');playback.setAttribute('aria-label','Animation playback');playback.append($('play-pause'),speed);studioBar.prepend(playback);actions.before(document.querySelector('.motion-tabs'));document.querySelector('.animation-bar').remove();
 const info=$('scene-info');info.classList.add('scene-counter');$('viewport').append(info);document.querySelector('.studio-footer').remove();
 if($('workspace-reset'))actions.append($('workspace-reset'));
 const card=document.querySelector('.character-card'),status=document.createElement('div');status.hidden=true;status.append($('character-name'),$('character-detail'));card.replaceWith(status);
 const selection=document.querySelector('.library-ped-switch');
 heading.querySelector('h2').after(selection);
 $('import-ped').textContent='Import custom ped (.glb / .gltf)';
 $('import-ped').classList.remove('primary');
 $('reset-ped').textContent='Return the ped to default';
 const pedDetails=$('ped-from-native')?.closest('details');if(pedDetails?.querySelector('summary'))pedDetails.querySelector('summary').textContent='Advanced ped project';

 const drawerHeader=document.createElement('div');drawerHeader.className='editor-header';drawerHeader.innerHTML='<h2 id="editor-title">Character settings</h2>';drawerHeader.prepend(tabs);inspector.prepend(drawerHeader);
 document.body.classList.add('static-inspector');document.documentElement.style.setProperty('--drawer-space','0px');
 document.addEventListener('clothroom-editor',event=>{$('editor-title').textContent=({character:'Character settings',item:'Clothing settings',tattoos:'Tattoos & body artwork'})[event.detail.name]||'Settings';getRoom()?.setEditorWidth(0);});
 function updateImportScope(){$('import-issue-scope').hidden=!c.hasImportIssueScope();}
 document.addEventListener('clothroom-library',updateImportScope);
 document.addEventListener('clothroom-changed',updateImportScope);
 function view(mode){library.dataset.view=mode;for(const name of ['grid','list'])$('catalog-'+name).setAttribute('aria-pressed',String(mode===name));localStorage.setItem('clothroom-catalog-view',mode);c.catalog.schedule();}
 if(!localStorage.getItem('kesslur-grid-default-v1')){localStorage.setItem('clothroom-catalog-view','grid');localStorage.setItem('kesslur-grid-default-v1','1');}
 for(const mode of ['grid','list'])$('catalog-'+mode).onclick=()=>view(mode);view(localStorage.getItem('clothroom-catalog-view')==='list'?'list':'grid');
 // Widths from the old three-column layout should not shrink the new catalog.
 document.documentElement.style.removeProperty('--library-width');document.documentElement.style.removeProperty('--editor-width');
 const choices=$('workspace-layout');choices.options[0].textContent='Large library + model preview';choices.options[1].textContent='Larger model preview';choices.options[2].textContent='Model preview only';
 tab('character',true);updateImportScope();
}

export function layoutAdvancedImportActions($){
 const tools=$('add-dialog').querySelector('.library-bottom');
 const privacy=$('local-storage-privacy');
 for(const pair of [
  ['refresh-thumbnails','import-report-open'],
  ['workspace-preferences-reset','app-status'],
 ]){
  const row=document.createElement('div');
  row.className='button-row';
  for(const id of pair){
   const button=$(id);
   button.classList.remove('wide');
   row.append(button);
  }
  tools.append(row);
 }
 if(privacy)tools.parentElement.append(privacy);
 const footer=tools.querySelector(':scope > p');
 if(footer)tools.parentElement.append(footer);
}
