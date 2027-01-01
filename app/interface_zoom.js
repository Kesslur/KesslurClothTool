export function setupInterfaceZoom(){
 const bridge=window.kesslurDesktop&&window.chrome?.webview;
 if(!bridge)return;
 const indicator=document.createElement('output');indicator.id='interface-zoom';indicator.className='interface-zoom';indicator.hidden=true;indicator.setAttribute('role','status');indicator.setAttribute('aria-live','polite');document.body.append(indicator);
 let hideTimer,finishTimer;
 bridge.addEventListener('message',event=>{
  const message=event.data;
  if(message?.type!=='interface-zoom'||!Number.isFinite(message.percent)||message.percent<=0)return;
  clearTimeout(hideTimer);clearTimeout(finishTimer);
  indicator.textContent='UI zoom '+Math.round(message.percent)+'%';indicator.hidden=false;indicator.classList.add('visible');
  hideTimer=setTimeout(()=>{indicator.classList.remove('visible');finishTimer=setTimeout(()=>indicator.hidden=true,180);},1200);
 });
}
