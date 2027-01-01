const sizeFormat=new Intl.NumberFormat(undefined,{maximumFractionDigits:1});

const pngSizeFormat=new Intl.NumberFormat(undefined,{maximumFractionDigits:2});

export function textureSize(bytes,format=sizeFormat){
 if(!Number.isFinite(bytes)||bytes<0)return '';
 if(bytes<1024)return format.format(bytes)+' B';
 if(bytes<1024**2)return format.format(bytes/1024)+' KB';
 return format.format(bytes/1024**2)+' MB';
}

export function enableTextureDrag(image,name){
 image.draggable=true;
 image.title='Drag to share this texture';
 image.ondragstart=event=>{
  const url=new URL(image.src,location.href);
  const extension=/\.(png|jpe?g|webp|dds)$/i.exec(url.pathname)?.[1].toLowerCase()||'png';
  const mime=extension==='jpg'||extension==='jpeg'?'image/jpeg':'image/'+extension;
  const filename=name.replace(/[^a-z0-9 ._-]/gi,'-')+'.'+extension;
  event.dataTransfer.effectAllowed='copy';
  event.dataTransfer.setData('DownloadURL',mime+':'+filename+':'+url.href);
  const bridge=window.kesslurDesktop&&window.chrome?.webview;
  if(bridge&&url.origin===location.origin&&url.pathname.startsWith('/assets/')){
   event.preventDefault();
   bridge.postMessage({type:'drag-texture',path:url.pathname,name:filename});
  }
 };
}

export function previewPngSize(record){
 return record?.name.toLowerCase().endsWith('.png')&&Number.isFinite(record.size)
  ?'PNG '+textureSize(record.size,pngSizeFormat):'';
}

export function showPreviewPngSize(image,record,source){
 const png=previewPngSize(record);
 const sourceSize=textureSize(source?.size);
 const format=source?.name.split('.').at(-1).toUpperCase();
 const label=[png,sourceSize&&format?format+' '+sourceSize:''].filter(Boolean).join(' · ');
 if(!label)return;
 const show=()=>{
  const host=image.parentElement;
  if(!host||host.querySelector('img')!==image||!image.naturalWidth)return;
  let badge=host.querySelector('.texture-preview-size');
  if(!badge){
   badge=document.createElement('span');
   badge.className='texture-preview-size';
   host.append(badge);
  }
  badge.textContent=label;
  badge.title=[png?'PNG '+record.size.toLocaleString()+' bytes':'',sourceSize&&format?format+' '+source.size.toLocaleString()+' bytes':''].filter(Boolean).join(' · ');
 };
 if(image.complete)show();
 else image.addEventListener('load',show,{once:true});
}

export function textureSlotLabel(index){
 return 'Slot '+(index<26?String.fromCharCode(65+index):String(index+1));
}

export function setTexturePreviewCaption(host,{label,status,percent}){
 const frame=host.closest('.texture-preview-frame');
 if(!frame)return;
 for(const [kind,text] of [['label',label],['status',status]]){
  if(text===undefined)continue;
  let badge=frame.querySelector('.texture-preview-'+kind);
  if(!badge&&text){
   badge=document.createElement('span');
   badge.className='texture-preview-'+kind;
   if(kind==='status')badge.setAttribute('role','status');
   frame.append(badge);
  }
  if(badge){
   badge.textContent=text;
   badge.hidden=!text;
   if(kind==='status'&&text&&Number.isFinite(percent)){
    const value=document.createElement('span');
    value.className='texture-preview-percent';
    value.textContent=percent+'%';
    badge.append(value);
   }
  }
 }
}
