import {setupImportIssues} from './clothing_issues.js';

export function setupImportFeedback(c){
 const {$,getProject,toast}=c;let latest=null;
 const button=document.createElement('button');button.id='import-report-open';button.className='wide';button.textContent='Last import report';button.disabled=true;$('import-resource').before(button);
 const dialog=document.createElement('dialog');dialog.id='import-report';dialog.className='studio-dialog';dialog.innerHTML='<button class="dialog-close" aria-label="Close import report">×</button><h2>Import results.</h2><p id="import-report-summary"></p><section id="import-report-rows" class="import-issues"></section><div class="button-row"><button id="import-report-finish" class="primary">Done</button></div>';document.body.append(dialog);dialog.querySelector('.dialog-close').onclick=()=>dialog.close();$('import-report-finish').onclick=()=>dialog.close();
 const rows=$('import-report-rows');
 const drawIssues=setupImportIssues(c,rows,()=>dialog.close());
 button.onclick=()=>{
  draw();
  for(const section of rows.querySelectorAll('details[open]'))section.open=false;
  $('add-dialog').close();
  dialog.showModal();
  rows.scrollTop=0;
 };
 function draw(){
  if(!latest)return;
  const project=getProject(),ids=new Set(latest.ids);
  $('import-report-summary').textContent=(latest.cancelled?'Import cancelled. ':'')+latest.models+' models added · '+latest.uploaded+' files uploaded · '+latest.skipped.length+' skipped · '+latest.failures.length+' failed.'+(latest.rolledBack?' The previous project was restored.':'');
  drawIssues(project.id===latest.projectId?project.items.filter(item=>ids.has(item.id)):[],latest);
 }
 for(const event of ['clothroom-issues','clothroom-changed'])document.addEventListener(event,()=>{if(dialog.open)draw();});
 document.addEventListener('clothroom-import-report',event=>{
  latest={...event.detail,projectId:getProject().id};button.disabled=false;
  const count=latest.failures.length;
  if(count){
   const prefix=latest.models||latest.rolledBack?'':'No clothing items added. ';
   toast(prefix+count+(count===1?' file needs attention.':' files need attention.'),{label:'View import report',run:()=>button.click()});
  }
  else if(latest.skipped.some(entry=>entry.kind==='ped'))toast('Native character files were skipped. Import peds from the Character tab.',{label:'Open',run:()=>button.click()});
 });

}
