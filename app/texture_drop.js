import {textureExtensions} from './import_formats.js';
export const isTextureImage=file=>textureExtensions.includes(file.name.split('.').at(-1).toLowerCase());

function nativeTextureBytes(file){
 const bridge=window.kesslurDesktop&&window.chrome?.webview;
 if(!bridge?.postMessageWithAdditionalObjects)return Promise.resolve(null);
 const request=crypto.randomUUID();
 return new Promise(resolve=>{
  const finish=bytes=>{clearTimeout(timeout);bridge.removeEventListener('message',receive);resolve(bytes);};
  const receive=({data})=>{
   if(data?.type!=='dropped-texture-bytes'||data.request!==request)return;
   try{finish(data.data?Uint8Array.from(atob(data.data),byte=>byte.charCodeAt(0)):null);}
   catch{finish(null);}
  };
  const timeout=setTimeout(()=>finish(null),4000);
  bridge.addEventListener('message',receive);
  try{bridge.postMessageWithAdditionalObjects({type:'read-dropped-texture',request},[file]);}
  catch{finish(null);}
 });
}

function recoverWinRarDrop(files,folders=[]){
 const bridge=window.kesslurDesktop&&window.chrome?.webview;
 if(!bridge?.postMessage)return Promise.resolve(null);
 const request=crypto.randomUUID();
 const restored=[];
 return new Promise((resolve,reject)=>{
  const finish=(value,error)=>{clearTimeout(timeout);bridge.removeEventListener('message',receive);if(error)reject(Error(error));else resolve(value);};
  const receive=({data})=>{
   if(data?.request!==request)return;
   if(data.type==='winrar-drop-file'){
    const file=files[data.index];
    if(file||folders.length)try{
     const bytes=Uint8Array.from(atob(data.data),byte=>byte.charCodeAt(0));
     restored[data.index]=new File([bytes],file?.name||data.name,{type:file?.type||'',lastModified:file?.lastModified});
    }catch{finish(null);}
   }else if(data.type==='winrar-drop-finished'){
    const done=restored.length&&(folders.length||restored.length===files.length)&&[...restored].every(file=>file?.size);
    finish(data.ok&&done?restored:null,data.error);
   }
  };
  const timeout=setTimeout(()=>finish(null),8000);
  bridge.addEventListener('message',receive);
  try{bridge.postMessage({type:'recover-winrar-drop',request,files:files.map(({name,size})=>({name,size})),folders});}
  catch{finish(null);}
 });
}

const archiveFile=file=>/\.(zip|7z|rar)$/i.test(file.name);

async function texturesInDirectory(directory){
 const result=[];
 async function visit(folder){
  const reader=folder.createReader();
  while(true){
   const entries=await new Promise((resolve,reject)=>reader.readEntries(resolve,reject));
   if(!entries.length)return;
   for(const entry of entries){
    if(entry.isDirectory)await visit(entry);
    else if(entry.isFile&&isTextureImage(entry)){
     result.push(await new Promise((resolve,reject)=>entry.file(resolve,reject)));
    }
   }
  }
 }
 await visit(directory);
 return result.sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}));
}

export function collectTextureDrop(transfer){
 const files=[...transfer.files];
 const directories=[...transfer.items].map(item=>item.webkitGetAsEntry?.()).filter(entry=>entry?.isDirectory);
 const names=new Set(directories.map(entry=>entry.name));
 const placeholders=files.filter(file=>!names.has(file.name)&&!isTextureImage(file)&&!archiveFile(file)&&!file.type&&file.size===0);
 const direct=files.filter(file=>!names.has(file.name)&&!placeholders.includes(file));
 if(!directories.length&&!placeholders.length){
  if(!files.length||!files.every(file=>isTextureImage(file)||archiveFile(file)))return null;
  return {files,snapshot:snapshotDroppedTextures(files)};
 }
 const snapshot=(async()=>{
  if(!direct.every(file=>isTextureImage(file)||archiveFile(file)))throw Error('Drop texture images, folders, or ZIP, RAR and 7z archives.');
  const groups=await Promise.all([
   snapshotDroppedTextures(direct),
   ...directories.map(async entry=>{
    try{
     const images=await texturesInDirectory(entry);
     if(images.length)return await snapshotDroppedTextures(images);
    }catch{}
    const recovered=await recoverWinRarDrop([],[entry.name]);
    if(recovered)return recovered;
    throw Error('No readable texture images were found in '+entry.name+'.');
   }),
   ...placeholders.map(async file=>{
    const recovered=await recoverWinRarDrop([],[file.name]);
    if(recovered)return recovered;
    throw Error('Could not read '+file.name+' as a texture folder. Drop the archive itself or an extracted folder.');
   })
  ]);
  return groups.flat();
 })();
 snapshot.catch(()=>{});
 return {files:[],snapshot};
}

class UnreadableTextureDrop extends Error {}

export function snapshotDroppedTextures(files){
 // Keep multi-file drops on the browser path. Passing several archive-backed
 // File handles through the WebView2 host bridge can terminate the renderer.
 const useNativeFallback=files.length===1;
 const result=Promise.all(files.map(async file=>{
  if(!isTextureImage(file))return file;
  const native=useNativeFallback?nativeTextureBytes(file):null;
  let bytes=await file.arrayBuffer().catch(()=>null);
  if(!bytes?.byteLength||bytes.byteLength!==file.size)bytes=await native;
  if(!bytes?.byteLength||file.size&&bytes.byteLength!==file.size)
   throw new UnreadableTextureDrop('Windows could not read '+file.name+' from the drop.');
  return new File([bytes],file.name,{type:file.type,lastModified:file.lastModified});
 })).catch(async error=>{
  if(error instanceof UnreadableTextureDrop&&files.every(isTextureImage)){
   const recovered=await recoverWinRarDrop(files);
   if(recovered)return recovered;
  }
  throw error;
 });
 // A busy workspace can decline the task after the read has already started.
 result.catch(()=>{});
 return result;
}

export async function readTextureDrop(files,snapshot,{choose,upload,api},applyFiles,applyRecords){
 let loaded;
 try{loaded=await snapshot;}
 catch(error){
  if(!(error instanceof UnreadableTextureDrop)||!applyRecords||!files.length||!files.every(isTextureImage))throw error;
  const names=files.map(file=>file.name);
  const dialog=document.createElement('dialog');
  dialog.innerHTML='<h2>Open the source archive</h2><p>Choose the archive these textures came from. Only the textures you dragged will be used.</p><p role="status" class="helper"></p><div class="button-row"><button type="button">Cancel</button><button type="button" class="primary">Choose archive</button></div>';
  const [cancel,open]=dialog.querySelectorAll('button'),status=dialog.querySelector('[role=status]');
  cancel.onclick=()=>dialog.close();
  dialog.addEventListener('close',()=>dialog.remove(),{once:true});
  open.onclick=()=>choose('.zip,.7z,.rar',async ([file])=>{
   open.disabled=true;cancel.disabled=true;
   status.textContent='Finding '+names.length+' selected '+(names.length===1?'texture…':'textures…');
   try{
    const archive=await upload(file);
    const result=await api('import-archive',{id:archive.id,name:archive.name});
    const records=matchArchiveTextures(names,result.assets||[]);
    await applyRecords(records);
    dialog.close();
   }catch(error){status.textContent=error.message;}
   finally{open.disabled=false;cancel.disabled=false;}
  },false);
  dialog.addEventListener('cancel',event=>{if(open.disabled)event.preventDefault();});
  document.body.append(dialog);
  dialog.showModal();
  return;
 }
 return applyFiles(loaded);
}

export function matchArchiveTextures(names,assets){
 const byName=new Map();
 for(const asset of assets.filter(isTextureImage)){
  const key=asset.name.toLowerCase();
  if(!byName.has(key))byName.set(key,[]);
  byName.get(key).push(asset);
 }
 return names.map(name=>{
  const matches=byName.get(name.toLowerCase())||[];
  if(matches.length!==1)throw Error(matches.length?'The archive has more than one file named '+name+'. Choose an archive with unique texture names.':'The archive does not contain '+name+'. Choose the original archive.');
  return matches[0];
 });
}
