import {progressUI} from './work_progress.js';
const labels={character:'Character',clothing:'Clothing',lighting:'Lighting'};
export function loadingStage(stage,state='loading'){
 const label=labels[stage],row=document.getElementById('startup-'+stage);
 if(row){row.dataset.state=state;row.textContent=(stage==='clothing'?'Clothing library':label)+' · '+({waiting:'Waiting',loading:'Loading…',ready:'Ready',error:'Unavailable'}[state]||state);}
 const overlay=document.getElementById('loading-overlay');if(state==='loading'&&overlay&&!overlay.hidden)progressUI(overlay,'Loading '+label.toLowerCase()+'…',0,1);
 const startup=document.getElementById('startup-loading');
 if(!startup)return;
 let host=startup.querySelector('.startup-progress');
 if(!host){
  host=document.createElement('div');
  host.className='startup-progress';
  startup.append(host);
 }
 const rows=[...startup.querySelectorAll('.startup-stages li')];
 const done=rows.filter(row=>row.dataset.state==='ready').length;
 progressUI(host,'Studio stages complete',done,rows.length);
 const welcome=document.getElementById('help-dialog');
 if(welcome?.dataset.startup==='loading'){
  const status=document.getElementById('welcome-startup-progress');
  progressUI(status,done===rows.length?'Studio ready':state==='loading'?'Loading '+label.toLowerCase()+'…':'Preparing the studio…',done,rows.length);
 }
}

export function finishWelcomeStartup(error){
 const welcome=document.getElementById('help-dialog');
 if(welcome?.dataset.startup!=='loading')return;
 welcome.dataset.startup=error?'error':'ready';
 welcome.querySelector('.dialog-close').disabled=false;
 if(error){
  document.getElementById('welcome-startup-progress').textContent='Could not load the studio. '+error.message;
 }else{
  document.getElementById('welcome-continue').disabled=false;
 }
}
