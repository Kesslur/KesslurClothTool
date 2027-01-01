import * as T from 'three';
import {matchingTattoos} from './catalog.js';

export function setupTattoos(c){
 const {$,getProject,getRoom,choose,upload,remember,task,changed,toast,rebuild}=c;
 const button=$('tattoo-studio');
 const dialog=document.createElement('div');dialog.hidden=true;dialog.className='tattoo-panel';dialog.id='tattoo-dialog';dialog.innerHTML=`
  <div id="tattoo-drop" class="import-drop-zone" role="group" aria-label="Drop tattoo images here">
   <button id="tattoo-add" class="primary">Import Designs</button>
  </div>
  <div id="tattoo-editor" hidden>
   <label class="field">Design<select id="tattoo-list" aria-label="Tattoo designs"></select></label>
   <label class="field">Name<input id="tattoo-name"></label>
   <label class="field">Body area<select id="tattoo-zone"><option value="ZONE_TORSO">Torso</option><option value="ZONE_HEAD">Head / face</option><option value="ZONE_LEFT_ARM">Left arm</option><option value="ZONE_RIGHT_ARM">Right arm</option><option value="ZONE_LEFT_LEG">Left leg</option><option value="ZONE_RIGHT_LEG">Right leg</option></select></label>
   <label class="field">Size<input id="tattoo-size" type="number" step=".01" min=".01" max="2" value=".2"></label>
   <button class="wide" id="tattoo-place">Place on body</button>
   <label class="check"><input id="tattoo-visible" type="checkbox" checked> Show in preview</label>
  </div>
  <details class="settings-group" id="tattoo-advanced">
   <summary>Advanced tools</summary>
   <div class="settings-content">
    <div id="tattoo-extra" hidden>
     <div class="axis-inputs"><label>Across<input id="tattoo-u" type="number" step=".01" value=".5"></label><label>Down<input id="tattoo-v" type="number" step=".01" value=".5"></label></div>
     <label class="slider-field">Turn<input id="tattoo-rotation" type="range" min="-180" max="180" value="0"></label>
     <div class="button-row"><button id="tattoo-left">↶ 90° left</button><button id="tattoo-right">90° right ↷</button></div>
     <label class="field">Shop price<input id="tattoo-price" type="number" min="0" value="0"></label>
     <div class="button-row"><button id="tattoo-other-gender">Copy to other gender</button><button id="tattoo-remove">Remove design</button></div>
    </div>
   </div>
  </details>`;document.querySelector('.inspector').append(dialog);let index=0,placing=null,originals=new WeakMap(),rendering=false,again=false;const imageCache=new Map(),ray=new T.Raycaster(),pointer=new T.Vector2();const current=()=>getProject().tattoos?.[index];document.addEventListener('clothroom-tab',event=>{if(event.detail==='tattoos')controls();else stopPlacement();});

 const tattooTab=document.createElement('button');tattooTab.id='library-tattoos';tattooTab.textContent='Tattoos';tattooTab.setAttribute('aria-pressed','false');
 const library=document.createElement('div');library.id='tattoo-library';library.hidden=true;library.className='tattoo-library';$('item-list').after(library);
 function tattooCard({tattoo:t,index:i}){
  const card=document.createElement('button');card.className='tattoo-library-card';
  const asset=getProject().assets.find(a=>a.id===t.image);
  if(asset){const img=new Image();img.src='/assets/'+asset.id+'/'+encodeURIComponent(asset.name);img.alt='';card.append(img);}
  const label=document.createElement('span');label.textContent=t.name+' · '+t.gender;card.append(label);
  card.onclick=()=>{stopPlacement();index=i;controls();c.tab('tattoos');};
  return card;
 }
 function showLibrary(){
  const rows=matchingTattoos(getProject().tattoos||[],$('gender-filter').value,$('search').value);
  library.replaceChildren(...rows.map(tattooCard));
  if(!rows.length)library.textContent=getProject().tattoos?.length?'No tattoos match these filters.':'Drop an image into the Tattoos tab to add a design.';
 }
 function toggleLibrary(show){library.hidden=!show;$('item-list').hidden=show;tattooTab.setAttribute('aria-pressed',String(show));if(show){showLibrary();c.tab('tattoos');}}
 document.addEventListener('clothroom-ready',()=>{$('library-shortcuts').append(tattooTab);$('library-shortcuts').addEventListener('click',event=>{if(event.target.closest('[data-category]'))toggleLibrary(false);});});
 document.addEventListener('clothroom-library',()=>{const selected=$('slot-filter').value==='tattoos';if(selected===library.hidden)toggleLibrary(selected);else if(selected)showLibrary();});
 tattooTab.onclick=event=>{event.stopPropagation();const filter=$('slot-filter');filter.value='tattoos';filter.dispatchEvent(new Event('change'));};
 let libraryDesigns='';
 document.addEventListener('clothroom-changed',()=>{
  if(!library.hidden)showLibrary();
  const key=JSON.stringify((getProject().tattoos||[]).map(t=>[t.id,t.name,t.gender,t.image]));
  if(key!==libraryDesigns){libraryDesigns=key;if($('slot-filter').value==='all')c.renderList(true);}
 });
 function controls(){const tattoos=getProject().tattoos||[];
  index=Math.max(0,Math.min(index,tattoos.length-1));
  dialog.classList.toggle('tattoo-empty',!tattoos.length);
  $('tattoo-editor').hidden=$('tattoo-extra').hidden=!tattoos.length;
  $('tattoo-list').replaceChildren(...tattoos.map((t,i)=>new Option(t.name+' · '+t.gender,i)));$('tattoo-list').value=String(index);const item=current();if(!item)return;$('tattoo-name').value=item.name;$('tattoo-zone').value=item.zone;$('tattoo-u').value=item.uv[0];$('tattoo-v').value=item.uv[1];$('tattoo-size').value=item.scale[0];$('tattoo-rotation').value=item.rotation||0;$('tattoo-price').value=item.price||0;$('tattoo-visible').checked=item.visible!==false;}
 async function picture(id){
  if(imageCache.has(id))return imageCache.get(id);
  const asset=getProject().assets.find(a=>a.id===id);
  if(!asset)return null;
  const image=new Image();
  image.src='/assets/'+id+'/'+encodeURIComponent(asset.name);
  try{await image.decode();}catch{return null;}
  imageCache.set(id,image);
  return image;
 }
 const relevant=(mesh,tattoo)=>{const component=mesh.userData.component;if(tattoo.facial&&Number(tattoo.category)===10)return component==='uppr';if(tattoo.zone==='ZONE_HEAD')return component==='head';if(tattoo.zone.includes('LEG'))return component==='lowr';return component==='uppr'||component==='hand';};
 async function render(){if(rendering){again=true;return;}rendering=true;try{const room=getRoom();if(!room?.character)return;const tattoos=[...(getProject().tattoos||[]),...(getProject().facialOverlays||[]).filter(o=>o.visible!==false).map(o=>({...o,facial:true,zone:Number(o.category)===10?'ZONE_TORSO':'ZONE_HEAD',uv:[.5,.5],scale:[1,1],rotation:0}))].filter(t=>t.gender===(getProject().gender||'male')&&t.visible!==false),meshes=[];room.character.traverse(m=>{if(m.isMesh&&m.userData.body)meshes.push(m);});for(const mesh of meshes){if(!originals.has(mesh))originals.set(mesh,mesh.material.map);const base=originals.get(mesh);if(!base?.image)continue;const designs=tattoos.filter(t=>relevant(mesh,t));if(!designs.length){if(mesh.material.map!==base)mesh.material.map?.dispose();mesh.material.map=base;mesh.material.needsUpdate=true;continue;}const canvas=document.createElement('canvas');canvas.width=canvas.height=1024;const g=canvas.getContext('2d');g.drawImage(base.image,0,0,1024,1024);const uv=mesh.geometry.attributes.uv,defaultDecoration=mesh.geometry.attributes.uv1||uv,triangles=mesh.geometry.index;if(!uv||!defaultDecoration||!triangles)continue;
   for(const tattoo of designs){const decoration=tattoo.facial?uv:defaultDecoration;const image=await picture(tattoo.rendered||tattoo.image);if(!image)continue;const stamp=document.createElement('canvas');stamp.width=stamp.height=256;const stampContext=stamp.getContext('2d');stampContext.drawImage(image,0,0,256,256);if(tattoo.facial&&[1,2,10].includes(Number(tattoo.category))){stampContext.globalCompositeOperation='source-in';stampContext.fillStyle=room.hairColour||'#3b2c23';stampContext.fillRect(0,0,256,256);}const pixels=stampContext.getImageData(0,0,256,256),output=g.getImageData(0,0,1024,1024),angle=-(tattoo.rotation||0)*Math.PI/180,cs=Math.cos(angle),sn=Math.sin(angle);for(let t=0;t<triangles.count;t+=3){const ids=[triangles.getX(t),triangles.getX(t+1),triangles.getX(t+2)],coords=ids.map(i=>[uv.getX(i)*1024,uv.getY(i)*1024]),[a,b,c]=coords,area=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1]);if(Math.abs(area)<1e-8)continue;for(let y=Math.max(0,Math.floor(Math.min(a[1],b[1],c[1])));y<Math.min(1024,Math.ceil(Math.max(a[1],b[1],c[1])));y++)for(let x=Math.max(0,Math.floor(Math.min(a[0],b[0],c[0])));x<Math.min(1024,Math.ceil(Math.max(a[0],b[0],c[0])));x++){const p=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/area,q=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/area,r=1-p-q;if(p<0||q<0||r<0)continue;const u=decoration.getX(ids[0])*p+decoration.getX(ids[1])*q+decoration.getX(ids[2])*r-tattoo.uv[0],v=decoration.getY(ids[0])*p+decoration.getY(ids[1])*q+decoration.getY(ids[2])*r-tattoo.uv[1],sx=Math.floor(((u*cs-v*sn)/tattoo.scale[0]+.5)*256),sy=Math.floor(((u*sn+v*cs)/tattoo.scale[1]+.5)*256);if(sx<0||sy<0||sx>=256||sy>=256)continue;const src=(sy*256+sx)*4,dest=(y*1024+x)*4,alpha=pixels.data[src+3]/255;for(let j=0;j<3;j++)output.data[dest+j]=Math.round(output.data[dest+j]*(1-alpha)+pixels.data[src+j]*alpha);}}g.putImageData(output,0,0);}
   const texture=new T.CanvasTexture(canvas);texture.flipY=false;texture.colorSpace=T.SRGBColorSpace;if(mesh.material.map!==base)mesh.material.map?.dispose();mesh.material.map=texture;mesh.material.needsUpdate=true;}room.frameDirty=true;}finally{rendering=false;if(again){again=false;render();}}}
 button.onclick=()=>{controls();c.tab('tattoos');};$('tattoo-list').onchange=()=>{const next=$('tattoo-list').value;stopPlacement();index=Number(next);controls();};
 const addDesigns=async files=>{
  const project=getProject(),uploads=[],unreadable=[];
  for(const file of files){
   try{(await createImageBitmap(file)).close();}
   catch{unreadable.push(file.name);continue;}
   uploads.push({file,asset:await upload(file)});
  }
  if(unreadable.length){
   const listed=unreadable.slice(0,3).join(', ')+(unreadable.length>3?' and '+(unreadable.length-3)+' more':'');
   toast('Could not read '+listed+'. Choose a valid PNG, JPEG or WebP image.');
  }
  if(!uploads.length||getProject()!==project)return;
  document.dispatchEvent(new Event('clothroom-history-checkpoint'));
  const tattoos=project.tattoos||=[];
  for(const {file,asset} of uploads){
   remember(asset);
   tattoos.push({id:crypto.randomUUID(),name:file.name.replace(/\.[^.]+$/,''),image:asset.id,gender:project.gender||'male',zone:'ZONE_TORSO',uv:[.5,.5],scale:[.2,.2],rotation:0,price:0,visible:true});
  }
  index=tattoos.length-1;controls();changed();
  await render();
 };
 $('tattoo-add').onclick=()=>choose('.png,.jpg,.jpeg,.webp',addDesigns,true);
 const dropZone=$('tattoo-drop');
 const hasFiles=event=>event.dataTransfer.types.includes('Files');
 for(const type of ['dragenter','dragover'])dialog.addEventListener(type,event=>{
  if(!hasFiles(event))return;
  event.preventDefault();event.stopPropagation();
  dropZone.classList.add('drag-active');
 });
 dialog.addEventListener('dragleave',event=>{
  event.stopPropagation();
  if(!dialog.contains(event.relatedTarget))dropZone.classList.remove('drag-active');
 });
 dialog.addEventListener('drop',event=>{
  if(!hasFiles(event))return;
  event.preventDefault();event.stopPropagation();
  dropZone.classList.remove('drag-active');
  const files=[...event.dataTransfer.files].filter(file=>/\.(png|jpe?g|webp)$/i.test(file.name));
  if(!files.length){toast('Choose PNG, JPEG or WebP images for tattoos.');return;}
  task(()=>addDesigns(files),'Saving artwork…');
 });
 for(const [id,angle]of [['tattoo-left',-90],['tattoo-right',90]])$(id).onclick=()=>{const t=current();if(!t)return;t.rotation=((Number(t.rotation||0)+angle+540)%360)-180;controls();changed();render();};
 for(const id of ['tattoo-name','tattoo-zone','tattoo-u','tattoo-v','tattoo-size','tattoo-rotation','tattoo-price','tattoo-visible'])$(id).onchange=()=>{const t=current();if(!t)return;t.name=$('tattoo-name').value;t.zone=$('tattoo-zone').value;t.uv=[Number($('tattoo-u').value),Number($('tattoo-v').value)];t.scale=[Number($('tattoo-size').value),Number($('tattoo-size').value)];t.rotation=Number($('tattoo-rotation').value);t.price=Number($('tattoo-price').value);t.visible=$('tattoo-visible').checked;changed();render();};
 $('tattoo-remove').onclick=()=>{stopPlacement();getProject().tattoos?.splice(index,1);index=Math.max(0,index-1);controls();changed();render();};$('tattoo-other-gender').onclick=()=>{if(!current())return;const copy=structuredClone(current());copy.id=crypto.randomUUID();copy.gender=copy.gender==='male'?'female':'male';getProject().tattoos.push(copy);controls();changed();toast('A separate placement was created for the other gender.');};$('tattoo-place').onclick=async()=>{
  const tattoo=current(),room=getRoom();
  if(!tattoo)return;
  stopPlacement();
  const placement=placing={tattoo,room,size:tattoo.scale[0],overlay:null,hit:null};
  room.texturePainting=true;room.playing=false;
  room.renderer.domElement.style.cursor='crosshair';
  c.tab('tattoos',false);
  toast('Move over bare skin to preview. Scroll to resize, click to place, or press Esc to cancel.');
  try{
   const image=await picture(tattoo.rendered||tattoo.image);
   if(placing!==placement)return;
   if(!image)throw Error('Tattoo artwork is missing.');
   placement.texture=new T.Texture(image);
   placement.texture.flipY=false;
   placement.texture.colorSpace=T.SRGBColorSpace;
   placement.texture.needsUpdate=true;
   if(placement.hit)showPlacement(placement.hit);
  }catch(error){if(placing===placement){stopPlacement();toast(error.message);}}
 };

 function stopPlacement(){
  if(!placing)return;
  const {room,overlay,texture}=placing;
  placing=null;
  overlay?.removeFromParent();overlay?.material.dispose();texture?.dispose();
  room.texturePainting=false;room.frameDirty=true;
  room.renderer.domElement.style.cursor='';
  controls();
 }

 function placementHit(event){
  const {room}=placing,rect=room.renderer.domElement.getBoundingClientRect();
  pointer.set((event.clientX-rect.left)/rect.width*2-1,1-(event.clientY-rect.top)/rect.height*2);
  room.world.updateMatrixWorld(true);
  ray.setFromCamera(pointer,room.camera);
  const meshes=[room.character,...Array.from(room.items.values()).filter(group=>group.visible)];
  const hit=ray.intersectObjects(meshes,true).find(({object})=>object.visible&&object!==placing.overlay&&!object.userData.normalsOnly);
  if(!hit?.object.userData.body||!['head','lowr','uppr','hand'].includes(hit.object.userData.component))return null;
  return hit.uv1||hit.uv ? hit : null;
 }

 function showPlacement(hit){
  const placement=placing;
  placement.hit=hit;
  const {room,texture,tattoo}=placement;
  if(placement.overlay){placement.overlay.visible=false;room.frameDirty=true;}
  if(!hit||!texture)return;
  if(placement.mesh!==hit.object){
   placement.overlay?.removeFromParent();placement.overlay?.material.dispose();
   const mesh=hit.object,secondUV=!!mesh.geometry.attributes.uv1;
   const material=new T.ShaderMaterial({
    uniforms:{art:{value:texture},center:{value:new T.Vector2()},size:{value:placement.size},
     rotation:{value:-(tattoo.rotation||0)*Math.PI/180}},
    vertexShader:`
     ${secondUV?'attribute vec2 uv1;':''}
     varying vec2 decorationUV;
     #include <skinning_pars_vertex>
     void main(){
      decorationUV=${secondUV?'uv1':'uv'};
      #include <skinbase_vertex>
      #include <begin_vertex>
      #include <skinning_vertex>
      #include <project_vertex>
     }`,
    fragmentShader:`
     uniform sampler2D art;
     uniform vec2 center;
     uniform float size;
     uniform float rotation;
     varying vec2 decorationUV;
     void main(){
      vec2 offset=decorationUV-center;
      float cs=cos(rotation),sn=sin(rotation);
      vec2 coord=mat2(cs,sn,-sn,cs)*offset/size+0.5;
      if(any(lessThan(coord,vec2(0.0)))||any(greaterThan(coord,vec2(1.0))))discard;
      gl_FragColor=texture2D(art,coord);
      if(gl_FragColor.a<0.002)discard;
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
     }`,
    transparent:true,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1,
    side:mesh.material.side
   });
   const overlay=mesh.clone(false);
   overlay.material=material;overlay.userData={};overlay.name='Tattoo placement preview';
   overlay.castShadow=false;overlay.receiveShadow=false;overlay.frustumCulled=false;
   mesh.parent.add(overlay);
   placement.mesh=mesh;placement.overlay=overlay;
  }
  const overlay=placement.overlay;
  overlay.material.uniforms.center.value.copy(hit.uv1||hit.uv);
  overlay.material.uniforms.size.value=placement.size;
  overlay.visible=true;room.frameDirty=true;
 }

 document.addEventListener('clothroom-ready',()=>{
  const surface=getRoom().renderer.domElement;
  surface.addEventListener('pointermove',event=>{if(placing)showPlacement(placementHit(event));});
  surface.addEventListener('pointerleave',()=>{if(placing)showPlacement(null);});
  surface.addEventListener('wheel',event=>{
   if(!placing||!event.deltaY)return;
   event.preventDefault();event.stopImmediatePropagation();
   placing.size=T.MathUtils.clamp(placing.size*(event.deltaY<0?1.1:1/1.1),.01,2);
   $('tattoo-size').value=Number(placing.size.toFixed(3));
   showPlacement(placementHit(event));
  },{capture:true,passive:false});
  surface.addEventListener('pointerdown',event=>{
   if(!placing||event.button!==0)return;
   event.preventDefault();event.stopImmediatePropagation();
   const hit=placementHit(event);
   if(!hit)return;
   const {tattoo,size,room}=placing,component=hit.object.userData.component;
   tattoo.uv=(hit.uv1||hit.uv).toArray();
   tattoo.scale=[size,size];
   tattoo.gender=getProject().gender||'male';
   tattoo.zone=component==='head'?'ZONE_HEAD':component==='lowr'?
    (room.world.worldToLocal(hit.point.clone()).x>0?'ZONE_LEFT_LEG':'ZONE_RIGHT_LEG'):'ZONE_TORSO';
   stopPlacement();changed();render();c.tab('tattoos');
  },true);
 });
 document.addEventListener('clothroom-hair-colour',render);
 document.addEventListener('clothroom-character',()=>{if(placing)stopPlacement();else controls();setTimeout(render,0);});
 document.addEventListener('keydown',event=>{if(event.key==='Escape'&&placing){stopPlacement();c.tab('tattoos');}});
 return tattooCard;
}
