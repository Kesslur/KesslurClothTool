export function setupFacialOverlays(c){
 const {$,getProject,getRoom,api,task,remember,choose,upload,changed,download,toast}=c;
 const button=document.createElement('button');button.className='wide';button.id='facial-overlays';button.textContent='Edit original makeup / facial overlays';$('tattoo-advanced').querySelector('.settings-content').append(button);
 const dialog=document.createElement('dialog');dialog.className='studio-dialog';dialog.id='facial-overlay-dialog';dialog.innerHTML='<button class="dialog-close">×</button><h2>Makeup and facial overlays.</h2><p class="helper">Facial overlays replace an existing game texture. Choose the dictionary and style, paint or replace its image, then apply. Other styles in the dictionary stay intact.</p><label class="field">Original dictionary<select id="overlay-dictionaries"></select></label><label class="field">Original texture<select id="overlay-textures"></select></label><label class="field">Appearance category<select id="overlay-category"><option value="2">Eyebrows</option><option value="1">Facial hair</option><option value="4">Makeup</option><option value="8">Lipstick</option><option value="5">Blush</option><option value="0">Blemishes</option><option value="3">Ageing</option><option value="6">Complexion</option><option value="7">Sun damage</option><option value="9">Moles / freckles</option><option value="10">Chest hair</option><option value="11">Body blemishes</option></select></label><canvas id="overlay-canvas" width="512" height="512" style="width:420px;max-width:100%;height:auto;background:#ddd"></canvas><div class="button-row"><label>Paint<input type="color" id="overlay-colour" value="#151515"></label><label>Brush<input id="overlay-brush" type="range" min="1" max="80" value="12"></label><label class="check"><input type="checkbox" id="overlay-erase"> Erase</label></div><div class="button-row"><button id="overlay-original">Download original PNG</button><button id="overlay-replace">Replace with image</button><button id="overlay-apply" class="primary">Apply overlay replacement</button></div>';document.body.append(dialog);dialog.querySelector('.dialog-close').onclick=()=>dialog.close();let source,original,painting=false,entries=[];const canvas=$('overlay-canvas'),ctx=canvas.getContext('2d');
 async function loadImage(record){const img=new Image();img.src='/assets/'+record.id+'/'+encodeURIComponent(record.name);await img.decode();canvas.width=img.width;canvas.height=img.height;canvas.style.width=Math.min(420,420*img.width/img.height)+'px';ctx.clearRect(0,0,canvas.width,canvas.height);ctx.drawImage(img,0,0);}
 async function texture(){original=remember(await api('overlay-image',{id:source.id,texture:$('overlay-textures').value}));await loadImage(original);}
 async function dictionary(){const data=await api('overlay-extract',{id:$('overlay-dictionaries').value});source=remember(data.source);$('overlay-textures').replaceChildren(...data.textures.map(t=>new Option(t.name+' · '+t.width+' × '+t.height,t.name)));if(data.textures.length)await texture();}
 const activeOverlay=(project,category)=>(project.facialOverlays||[]).find(entry=>entry.gender===(project.gender||'male')&&entry.category===category&&entry.visible!==false);
 const wardrobe=document.createElement('div');
 wardrobe.className='character-appearance-overlays';
 const options=[[2,'Eyebrows'],[1,'Facial hair']].map(([category,label])=>{
  const row=document.createElement('div');
  row.className='button-row';
  const browse=document.createElement('button'),clear=document.createElement('button');
  browse.type=clear.type='button';
  browse.textContent=label;
  browse.onclick=()=>openEditor(category);
  clear.textContent='Clear';
  clear.setAttribute('aria-label','Clear '+label.toLowerCase());
  clear.onclick=()=>{
   const project=getProject(),entry=activeOverlay(project,category);
   if(!entry)return;
   document.dispatchEvent(new Event('clothroom-history-checkpoint'));
   entry.visible=false;
   changed();
   document.dispatchEvent(new Event('clothroom-character'));
  };
  row.append(browse,clear);
  wardrobe.append(row);
  return {category,label,browse,clear};
 });
 $('body-hair').closest('label').after(wardrobe);
 function updateWardrobe(){
  const project=getProject();
  for(const {category,label,browse,clear} of options){
   const entry=activeOverlay(project,category);
   browse.textContent=entry?label+' · '+entry.name:label+' · Browse';
   browse.disabled=!!project.ped; clear.disabled=!!project.ped||!entry;
  }
 }
 for(const event of ['clothroom-character','clothroom-ready','clothroom-tab'])document.addEventListener(event,updateWardrobe);
 updateWardrobe();
 function populate(strict=false){const patterns={0:/blem|acne/i,1:/beard/i,2:/eyebrow/i,3:/age/i,4:/make|eye/i,5:/blush/i,6:/complex/i,7:/sun/i,8:/lip/i,9:/mole|freck/i,10:/body_hair/i,11:/body.*blem/i};let list=entries.filter(e=>patterns[$('overlay-category').value]?.test(e.name));if(!list.length&&!strict)list=entries;if(Number($('overlay-category').value)===2&&getProject().gender==='female'){const female=list.filter(e=>/eyebrowf/i.test(e.name));if(female.length)list=female;}$('overlay-dictionaries').replaceChildren(...list.map(e=>new Option(e.name,e.id)));}
 function openEditor(category){
  return task(async()=>{
   entries=await api('overlay-catalog');
   if(category!==undefined)$('overlay-category').value=String(category);
   populate(category!==undefined);
   if(!$('overlay-dictionaries').options.length)throw Error('No matching facial overlay dictionaries were found in this game installation.');
   await dictionary();
   dialog.showModal();
  });
 }
 button.onclick=()=>openEditor();$('overlay-category').onchange=()=>task(async()=>{populate();await dictionary();});$('overlay-dictionaries').onchange=()=>task(dictionary);$('overlay-textures').onchange=()=>task(texture);
 $('overlay-original').onclick=async()=>{if(!original)return;const response=await fetch('/assets/'+original.id+'/'+encodeURIComponent(original.name));download(await response.blob(),original.name);};$('overlay-replace').onclick=()=>choose('.png,.jpg,.jpeg,.webp',async files=>loadImage(remember(await upload(files[0]))),false);
 function point(e){const r=canvas.getBoundingClientRect();return[(e.clientX-r.left)/r.width*canvas.width,(e.clientY-r.top)/r.height*canvas.height];}
 function stroke(e){const[x,y]=point(e);ctx.globalCompositeOperation=$('overlay-erase').checked?'destination-out':'source-over';ctx.fillStyle=$('overlay-colour').value;ctx.beginPath();ctx.arc(x,y,Number($('overlay-brush').value),0,Math.PI*2);ctx.fill();ctx.globalCompositeOperation='source-over';}
 canvas.onpointerdown=e=>{painting=true;canvas.setPointerCapture(e.pointerId);stroke(e);};canvas.onpointermove=e=>{if(painting)stroke(e);};canvas.onpointerup=()=>painting=false;
 $('overlay-apply').onclick=()=>task(async()=>{if(!source)return;const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png')),record=remember(await upload(new File([blob],$('overlay-textures').value+'.png',{type:'image/png'}))),project=getProject(),category=Number($('overlay-category').value);project.facialOverlays||=[];const gender=project.gender||'male',textureName=$('overlay-textures').value,index=project.facialOverlays.findIndex(o=>o.gender===gender&&o.category===category&&o.sourceName===source.name&&o.texture===textureName);for(const entry of project.facialOverlays)if(entry.gender===gender&&entry.category===category)entry.visible=false;const entry={id:crypto.randomUUID(),name:textureName,sourceName:source.name,source:source.id,texture:textureName,image:record.id,gender:project.gender||'male',category,visible:true};if(index>=0)project.facialOverlays[index]=entry;else project.facialOverlays.push(entry);changed();document.dispatchEvent(new Event('clothroom-character'));toast('Facial overlay replacement saved. Export the FiveM pack to compile its YTD.');dialog.close();});
}
