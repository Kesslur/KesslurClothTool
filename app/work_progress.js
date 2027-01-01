
export function progressUI(host,label,done=0,total=1,showCounts=true){
 if(!host)return;let block=host.querySelector('.work-progress');if(!block){block=document.createElement('div');block.className='work-progress';block.innerHTML='<span class="work-progress-label"></span><progress max="1" value="0"></progress>';host.replaceChildren(block);}
 const percent=Math.min(100,Math.max(0,Math.floor(done/Math.max(1,total)*100)));
 block.querySelector('span').textContent=showCounts?label+' · '+Math.floor(done)+' / '+total+' · '+percent+'%':label;const bar=block.querySelector('progress');bar.max=Math.max(1,total);bar.value=done;
}
let scope=null;
function emitProgress(detail){
 document.dispatchEvent(new CustomEvent('clothroom-work-progress',{detail}));
}
function scopedProgress(stage,action=scope.action){
 const {label,done,total,percentFirst}=scope;
 const percent=Math.min(100,Math.max(0,Math.floor(done/total*100)));
 const heading=percentFirst?label+' · '+percent+'% done':label;
 emitProgress({label:heading+(stage?' · '+stage:''),done,total,action,showCounts:!percentFirst});
}
export function projectProgress(label,total,action,{percentFirst=false}={}){
 scope={label,total:Math.max(1,total),done:0,action,percentFirst};
 return {
  update(done,stage='',total=scope?.total){if(!scope)return;scope.total=Math.max(1,total);scope.done=done;scopedProgress(stage);},
  finish(){if(scope){scope.done=scope.total;scope.action=undefined;scopedProgress('');scope=null;}},
  close(){scope=null;},
 };
}
export function workProgress(label,done,total){
 if(scope)scopedProgress(label+' ('+done+'/'+total+')');
 else emitProgress({label,done,total});
}
export function setupWorkProgress(){document.addEventListener('clothroom-work-progress',event=>{const {label,done,total,action,showCounts}=event.detail,overlay=document.getElementById('loading-overlay');if(overlay&&!overlay.hidden)progressUI(overlay,label,done,total,showCounts);const dialog=[...document.querySelectorAll('dialog[open]')].at(-1);if(dialog&&overlay&&!overlay.hidden){let host=dialog.querySelector('.modal-work-progress');if(!host){host=document.createElement('div');host.className='modal-work-progress';dialog.insertBefore(host,dialog.querySelector(':scope > .export-dock'));}host.hidden=false;progressUI(host,label,done,total,showCounts);
 let button=host.querySelector('.progress-action');
 if(action){
  if(!button){button=document.createElement('button');button.type='button';button.className='progress-action';host.querySelector('.work-progress').append(button);}
  button.textContent=action.label;button.disabled=!!action.disabled;button.onclick=action.run;
 }else button?.remove();}});}

export const backgroundWorkers=Math.max(1,Math.min(6,Math.ceil((navigator.hardwareConcurrency||4)/3)));
