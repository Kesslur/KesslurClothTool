import {headAccessoryCategory,propAttachmentBone,rigCategory} from './catalog.js';
import {findPreviewAsset} from './preview_companions.js';
import {fitLimbsForRig} from './limb_fit.js';
import {findAuthoredOrientation,findAuthoredTorsoFit,findMetricScale,findStaticUpAxis,isUntouchedFit} from './rig_basis.js';
import {compatibleSourceSkin,pskArmSupport} from './limb_skeleton.js';
import {workProgress} from './work_progress.js';
import {fitAuthoredUnityUpper,unityRigRecords} from './unity_upper_fit.js';
import {fitPskGloves,isPskGlovePair} from './psk_glove_fit.js';
import {fitPskFootwear} from './psk_footwear_fit.js';
import {fitLocalPskHeadAccessory,fitPskHelmet,fitPskHood,helmetHeadFrame,isRigidPskHeadAccessory} from './psk_helmet_fit.js';
import * as T from 'three';

function rigFitMessage(report){
 const fit=report?.fitDistance;
 if(!fit?.sampleVertices)return '';
 const far=Math.round(100*fit.farVertices/fit.sampleVertices);
 return far>=20?'Check placement and motion. '+far+'% of vertices are over 13 cm from the reference body.':'';
}

const alignmentKind={jbib:'arm',uppr:'arm',task:'arm',lowr:'leg'};
const unityUpperComponents=['jbib','uppr'];
const importedMesh=/\.(glb|gltf|vrm|obj|fbx|dae|pskx?|stl|ply|3mf)$/i;
const rigInput=(item,fit=item.fit,meshEdits=item.meshEdits)=>({
 name:item.name,model:item.model,sourceName:item.sourceName,sourceResource:item.sourceResource,
 fit,meshEdits,pskForward:item.pskForward,pskTextureOverrides:item.pskTextureOverrides,
 colour:item.colour,texture:item.texture,roughness:item.roughness,weighted:item.weighted,
});

function surfaceNormals(geometry){
 const sample=new T.BufferGeometry();
 sample.setAttribute('position',geometry.attributes.position);
 sample.setIndex(geometry.index);
 sample.computeVertexNormals();
 const normals=sample.attributes.normal;
 sample.dispose();
 return normals;
}

export function carrySurfaceNormals(source,fitted){
 fitted.deleteAttribute('normal');
 fitted.computeVertexNormals();
 const authored=source.attributes.normal;
 if(!authored)return;
 const previous=surfaceNormals(source),next=fitted.attributes.normal;
 const normal=new T.Vector3(),previousNormal=new T.Vector3(),surfaceNormal=new T.Vector3(),rotation=new T.Quaternion();
 for(let i=0;i<authored.count;i++){
  normal.fromBufferAttribute(authored,i);
  previousNormal.fromBufferAttribute(previous,i);
  surfaceNormal.fromBufferAttribute(next,i);
  // Rotate authored bevel normals with the local surface when a sleeve is
  // swung through a large angle. Keep their angle to the deformed surface.
  const magnitude=normal.lengthSq();
  if(!Number.isFinite(magnitude)||magnitude<1e-6||!(previousNormal.lengthSq()>1e-6))normal.copy(surfaceNormal);
  else if(surfaceNormal.lengthSq()>1e-6)normal.applyQuaternion(rotation.setFromUnitVectors(previousNormal,surfaceNormal));
  normal.normalize();
  next.setXYZ(i,normal.x,normal.y,normal.z);
 }
}

export function setupWorkflows(c){
 const {$,getProject,getRoom,current,api,task,remember,changed,rebuild,select,upload,choose,download,toast,chooseGloveBodyStyle}=c;
 const button=document.createElement('button');button.id='live-editor';button.className='wide';button.textContent='Edit in another app · live folder';$('texture-studio').after(button);document.addEventListener('clothroom-ready',()=>$('settings-textures').querySelector('.settings-content').append(button));
 const convert=document.createElement('button');convert.id='convert-native';convert.className='wide';convert.textContent='Rig imported mesh for GTA';$('model-studio').after(convert);
 const rigDialog=document.createElement('dialog');rigDialog.className='studio-dialog';rigDialog.id='mesh-rig-dialog';
 rigDialog.innerHTML=`<button class="dialog-close" aria-label="Close">×</button><h2>Rig imported mesh</h2>
 <p class="helper">Fit the mesh on the ped using the viewport handles first. Its placement is baked into the GTA model.</p>
 <div id="mesh-rig-fields"><label class="field">GTA category<select id="mesh-rig-category"><option value="jbib">Top / jacket</option><option value="uppr">Torso / arms / gloves</option><option value="lowr">Pants / skirt</option><option value="feet">Shoes</option><option value="hand">Bag / backpack</option><option value="task">Vest / armor</option><option value="berd">Mask</option><option value="accs">Accessory</option><option value="p_head">Hat / helmet</option><option value="p_eyes">Glasses</option></select></label>
 <label class="field">Rigging<select id="mesh-rig-method"><option value="auto">Automatic weights from current body</option><option value="armor" hidden>Rigid PSK armor</option><option value="manual">Manual weight painting</option></select></label>
 <label id="mesh-rig-original-field" hidden><input id="mesh-rig-original" type="checkbox"> Rebuild from original imported mesh</label>
 <div id="mesh-rig-glove-style-field" class="field" hidden><span id="mesh-rig-glove-style-label">Glove arms &amp; torso style</span>
 <button type="button" id="mesh-rig-glove-style" aria-haspopup="dialog" aria-labelledby="mesh-rig-glove-style-label mesh-rig-glove-style">Automatic</button></div>
 <label id="mesh-rig-placement-field" hidden><input id="mesh-rig-placement" type="checkbox" checked> Fit source placement and scale to the ped</label>
 <label id="mesh-rig-sleeves-field"><input id="mesh-rig-sleeves" type="checkbox" checked> <span id="mesh-rig-limb-label">Align sleeves automatically</span></label>
 <label id="mesh-rig-source-weights-field" hidden><input id="mesh-rig-source-weights" type="checkbox" checked> Keep compatible source weights</label>
 <label class="field" id="mesh-rig-bone-field">Starting bone<select id="mesh-rig-bone"></select></label>
 <p class="helper" id="mesh-rig-source" hidden>Rigid PSK armor uses the original PSK geometry and its saved placement.</p>
 <p class="helper" id="mesh-rig-prop" hidden>This prop will attach rigidly to its character bone.</p>
 <p class="helper" id="mesh-rig-fit-report" role="status" hidden></p></div>
 <button class="primary" id="mesh-rig-apply">Compile rig</button>`;
 document.body.append(rigDialog);
 rigDialog.querySelector('.dialog-close').onclick=()=>rigDialog.close();
 let rebuildFromOriginal,gloveStyleChoice,rigEditorItem;
 function displayGloveStyle(item){
  const actual=item?.rigSettings?.gloveBodyStyle==null?item?.toolReport?.gloveBodyStyleLabel:null;
  $('mesh-rig-glove-style').textContent=gloveStyleChoice?.label||(actual?'Automatic ('+actual+')':'Automatic');
 }
 function rigFields(item=current()){
  const component=$('mesh-rig-category').value,prop=component.startsWith('p_');
  const method=$('mesh-rig-method'), armor=method.querySelector('[value="armor"]');
  const model=pskSource(item);
  armor.hidden=armor.disabled=!(model&&$('mesh-rig-category').value==='task'&&!getProject().customPed);
  if(armor.disabled&&method.value==='armor')method.value='auto';
  const original=item?.nativeSource?originalRigInput(item):null;
  const useOriginal=$('mesh-rig-original');
  useOriginal.closest('label').hidden=!original||method.value==='armor';
  useOriginal.checked=rebuildFromOriginal??(!!original&&(prop||method.value==='auto'));
  method.closest('label').hidden=prop;
  $('mesh-rig-bone-field').hidden=prop||$('mesh-rig-method').value!=='manual';
  $('mesh-rig-prop').hidden=!prop;
  const fitsOriginal=!item?.nativeSource||!useOriginal.closest('label').hidden&&useOriginal.checked;
  const room=getRoom(),project=getProject(),meshes=[];
  const stockFootwear=component==='feet'&&room.isNative&&!project.ped&&!project.customPed;
  method.querySelector('[value="auto"]').textContent=stockFootwear?'Automatic shoe weights':'Automatic weights from current body';
  room.items.get(item?.id)?.traverse(mesh=>{if(mesh.isMesh)meshes.push(mesh);});
  const legacyGloves=item?.nativeSource&&/\bgloves?\b/i.test(model?.name.replaceAll('_',' ')||'');
  const gloveSource=item?.toolReport?.gloveReplacement||legacyGloves||isPskGlovePair(meshes);
  $('mesh-rig-glove-style-field').hidden=!(gloveSource&&fitsOriginal&&method.value==='auto'&&
   unityUpperComponents.includes(component)&&room.isNative&&!project.ped&&!project.customPed);
  displayGloveStyle(item);
  const canPlace=!!alignmentKind[component]||component==='feet'||!!model&&
   (component==='p_head'||component===headAccessoryCategory(item));
  const snapshot=original?.snapshot;
  const weighted=snapshot?(snapshot.weighted??/\.(glb|gltf|fbx|dae|psk)$/i.test(snapshot.sourceName||'')):
   !!getRoom().items.get(item?.id)?.userData.weighted;
  $('mesh-rig-source-weights-field').hidden=method.value!=='auto'||prop||stockFootwear||!fitsOriginal||!weighted||!room.isNative;
  $('mesh-rig-placement-field').hidden=method.value!=='auto'||!canPlace||!fitsOriginal||!getRoom().isNative||!!getProject().customPed;
  $('mesh-rig-sleeves-field').hidden=method.value!=='auto'||!alignmentKind[component]||!fitsOriginal||!getRoom().isNative;
  $('mesh-rig-limb-label').textContent=alignmentKind[component]==='leg'?'Align pant legs automatically':'Align sleeves automatically';
  $('mesh-rig-source').hidden=method.value!=='armor'||!item?.nativeSource;
 }
 $('mesh-rig-category').onchange=$('mesh-rig-method').onchange=()=>rigFields();
 $('mesh-rig-original').onchange=event=>{
  rebuildFromOriginal=event.target.checked;
  rigFields();
 };
 $('mesh-rig-glove-style').onclick=async event=>{
  const item=rigEditorItem,project=getProject();
  const choice=await chooseGloveBodyStyle({gender:project.gender||'male',value:gloveStyleChoice?.value??null,trigger:event.currentTarget});
  if(!choice||rigEditorItem!==item||project!==getProject())return;
  gloveStyleChoice=choice.value==null?null:choice;
  displayGloveStyle(item);
 };
 document.addEventListener('clothroom-inspector',()=>{convert.hidden=!!current()?.nativeSource||!current()?.model;});
 const dialog=document.createElement('dialog');dialog.className='studio-dialog';dialog.id='live-editor-dialog';dialog.innerHTML='<button class="dialog-close">×</button><h2>Your editor, live on the character.</h2><p>Start a local edit folder, open its file in your image editor or Blender, and save back to that same file. KesslurClothTool refreshes after each complete save.</p><label class="field">Edit<select id="live-channel"><option value="diffuse">Colour image · any image editor</option><option value="normal">Normal map</option><option value="specular">Shine map</option><option value="model">Model · Blender / GLB editor</option></select></label><button id="live-start" class="primary">Start local edit session</button><p id="live-status" class="helper"></p><input id="live-file" class="wide" readonly aria-label="Local edit file"><div class="button-row"><button id="live-copy">Copy file path</button><button id="live-stop">Stop watching</button><button id="blender-plugin">Get Blender link plugin</button></div><p class="helper">PNG saves work with Photoshop, GIMP, Krita, Photopea and other image editors. Export a texture from Substance Painter to this file. The Blender plugin writes directly into the local folder; no account or network service is used.</p>';document.body.append(dialog);dialog.querySelector('.dialog-close').onclick=()=>dialog.close();let live=null,watchBusy=false;
 const identity=()=>live?.item||current()?.id;
 async function apply(result,keepConfiguration=false){result.assets.forEach(remember);getProject().items[getProject().items.findIndex(i=>i.id===result.item.id)]=result.item;if(keepConfiguration)await rebuild(null,result.item.id,{preservePreview:true});else{await rebuild();select(result.item.id);}changed();}
 async function canvasAsset(image,name){
  const width=image.width||1024,height=image.height||1024,scale=Math.min(1,4096/Math.max(width,height));
  const canvas=document.createElement('canvas');
  canvas.width=Math.max(1,Math.round(width*scale));canvas.height=Math.max(1,Math.round(height*scale));
  const context=canvas.getContext('2d');
  if(image.data instanceof Uint8Array||image.data instanceof Uint8ClampedArray){
   const channels=image.data.length/(width*height);
   if(![3,4].includes(channels))throw Error('This material texture has an unsupported pixel layout.');
   const pixels=context.createImageData(canvas.width,canvas.height);
   for(let y=0;y<canvas.height;y++)for(let x=0;x<canvas.width;x++){
    const from=(Math.floor(y*height/canvas.height)*width+Math.floor(x*width/canvas.width))*channels;
    const to=(y*canvas.width+x)*4;
    pixels.data[to]=image.data[from];
    pixels.data[to+1]=image.data[from+1];
    pixels.data[to+2]=image.data[from+2];
    pixels.data[to+3]=channels===4?image.data[from+3]:255;
   }
   context.putImageData(pixels,0,0);
  }else context.drawImage(image,0,0,canvas.width,canvas.height);
  const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
  return remember(await upload(new File([blob],name,{type:'image/png'})));
 }
 async function convertMesh(item,{alignLimbs=false,normalizePlacement=false,keepSourceWeights=false,gloveBodyStyle=null,...rigOptions}={},preparedGroup=null){const room=getRoom(),group=preparedGroup||room.items.get(item.id);if(!group)throw Error('Show the model on the character first.');room.playing=false;room.world.updateMatrixWorld(true);const offset=room.isNative?(room.characterBaseY??.97):.97,worldInverse=room.world.matrixWorld.clone().invert(),packet=[];const anchor=item.component?.startsWith('p_')?propAttachmentBone(room.bones,item.component):null;
  const transform=anchor?anchor.matrixWorld.clone().invert():new T.Matrix4().makeRotationX(Math.PI/2).multiply(new T.Matrix4().makeTranslation(0,-offset,0));
  if(!anchor){
   if(rigOptions.rig==='armor'&&group.userData.pskPreviewYaw){
    // The rigid PSK fitting profile works in its original authored basis.
    transform.multiply(new T.Matrix4().makeRotationY(-group.userData.pskPreviewYaw));
   }else if(room.isNative&&!group.children[0]?.userData.native){
    const rootBind=room.rest.get(room.boneMap.SKEL_ROOT);
    const previewRotation=room.character.userData.restRootQuaternion;
    if(rootBind&&previewRotation){
     // Foreign formats show their fitted placement in the preview basis.
     // The compiled drawable starts in the GTA skeleton's bind basis.
     const inverseFacing=rootBind.q.clone().multiply(new T.Quaternion().fromArray(previewRotation).normalize().invert());
     const facingToBind=new T.Matrix4().makeRotationFromQuaternion(inverseFacing);
     facingToBind.setPosition(rootBind.p.clone().sub(rootBind.p.clone().applyQuaternion(inverseFacing)));
     transform.premultiply(facingToBind);
    }
   }
   transform.multiply(worldInverse);
  }
  const input=[];group.traverse(mesh=>{if(mesh.isMesh)input.push(mesh);});
  const fitOriginalPlacement=normalizePlacement&&rigOptions.rig==='auto'&&room.isNative&&!getProject().customPed&&!group.children[0]?.userData.native&&
   group.userData.metricScaleAllowed!==false&&isUntouchedFit(room.getTransform(item.id));
  const autoPlacement=fitOriginalPlacement&&!anchor;
  const authoredOrientation=autoPlacement?findAuthoredOrientation(room,input,worldInverse,item.component):null;
  const orientation=authoredOrientation||(autoPlacement?findStaticUpAxis(input,worldInverse,item.component):null);
  const oriented=orientation?orientation.rotation.clone().multiply(worldInverse):worldInverse;
  const metric=orientation?.metric.unit?orientation.metric:autoPlacement?findMetricScale(input,oriented,item.component):null;
  let normalization=orientation?.rotation.clone()||(metric?new T.Matrix4():null);
  if(metric)normalization.multiply(new T.Matrix4().makeScale(metric.scale,metric.scale,metric.scale));
  const bindToRoom=transform.clone().invert().premultiply(worldInverse);
  const torsoFit=autoPlacement?findAuthoredTorsoFit(room,input,
   normalization?normalization.clone().multiply(worldInverse):worldInverse,bindToRoom,item.component):null;
  if(torsoFit)normalization=torsoFit.multiply(normalization||new T.Matrix4());
  const sourceToRoom=normalization?normalization.clone().multiply(worldInverse):worldInverse;
  const headCategory=headAccessoryCategory(item);
  const headFrame=fitOriginalPlacement&&anchor&&(item.component==='p_head'||headCategory===item.component)?helmetHeadFrame(room,anchor):null;
  const helmetFit=headFrame&&item.component==='p_head'?
   fitPskHelmet(room,input,worldInverse)||fitPskHood(room,input,worldInverse,headFrame):null;
  const rigidSourceHead=!!headCategory&&(headCategory===item.component||item.component==='p_head')&&isRigidPskHeadAccessory(input);
  const localHeadFit=fitOriginalPlacement&&rigidSourceHead?
   fitLocalPskHeadAccessory(room,input,worldInverse):null;
  const rigidHeadMask=rigOptions.rig==='auto'&&rigidSourceHead&&item.component==='berd';
  const headFit=helmetFit||localHeadFit;
  const captureTransform=headFit&&headFrame?headFrame.clone().invert().multiply(headFit).multiply(worldInverse):
   localHeadFit&&rigidHeadMask?transform.clone().multiply(room.world.matrixWorld).multiply(localHeadFit).multiply(worldInverse):
   normalization?transform.clone().multiply(room.world.matrixWorld).multiply(sourceToRoom):transform;
  if(helmetFit)workProgress('Fitting the helmet to the head',0,1);
  if(localHeadFit)workProgress('Fitting the accessory to the head',0,1);
  if(alignLimbs)workProgress(alignmentKind[item.component]==='leg'?'Checking pant leg alignment':'Checking sleeve alignment',0,1);
  let unityFit=null;
  if(alignLimbs&&rigOptions.rig==='auto'&&room.isNative&&unityUpperComponents.includes(item.component)&&
     group.children[0]?.userData.clothToolUnityBundle&&input.length){
   const assets=getProject().assets;
   const asset=preparedGroup?originalRigInput(item)?.asset:findPreviewAsset(assets,item.model,item.sourceName,item.sourceResource,true);
   const records=unityRigRecords(assets,asset);
   if(records){
    workProgress('Reading original Unity skin and bind pose',0,1);
    const reference=await api('unity-bundle-rig',records);
    if(reference)unityFit=fitAuthoredUnityUpper(room,input,sourceToRoom,bindToRoom,reference,autoPlacement);
   }
  }
  const glovePair=rigOptions.rig==='auto'&&room.isNative&&!getProject().ped&&
   !getProject().customPed&&unityUpperComponents.includes(item.component)&&isPskGlovePair(input);
  const gloveFit=glovePair&&(alignLimbs||item.component==='uppr'||gloveBodyStyle!=null)?
   fitPskGloves(room,input,sourceToRoom,bindToRoom):null;
  if(!gloveFit&&(gloveBodyStyle!=null||glovePair&&item.component==='uppr')){
   throw Error('The original glove joints could not be fitted to the stock arms.');
  }
  const footwearFit=autoPlacement&&item.component==='feet'&&!getProject().ped?
   fitPskFootwear(room,input,sourceToRoom,bindToRoom):null;
  if(footwearFit)workProgress('Fitting the shoes to the feet and ankles',0,1);
  const authoredFit=gloveFit||unityFit||footwearFit;
  const aligned=!authoredFit&&alignLimbs?fitLimbsForRig(room,input,bindToRoom,alignmentKind[item.component],sourceToRoom):null;
  const integratedFootwear=rigOptions.rig==='auto'&&item.component==='lowr'&&
   (aligned?.some(fit=>fit.integratedFootwear)||!!(item.integratedFootwear&&group.children[0]?.userData.native));
  const materialImages=new Map();
  async function materialImage(texture,name){
   if(texture?.isCompressedTexture){
    // A DDS already imported into the project can go straight to the native
    // compiler. Its GPU mipmaps cannot be drawn into a 2D canvas.
    const id=/^\/assets\/([0-9a-f]{64})\//i.exec(texture.userData.assetURL||'')?.[1];
    return id&&getProject().assets.some(asset=>asset.id===id&&/\.dds$/i.test(asset.name))?id:null;
   }
   const image=texture?.image;
   if(!image)return null;
   if(!materialImages.has(image))materialImages.set(image,(await canvasAsset(image,name)).id);
   return materialImages.get(image);
  }
  for(const [meshIndex,mesh] of input.entries()){
   workProgress('Preparing mesh and texture data',meshIndex,input.length);
   const changes=(authoredFit?[authoredFit.changes[meshIndex]]:aligned?.map(fit=>fit.changes[meshIndex]))?.filter(part=>part.length);
   const edited=changes?.length>0;
   const geo=edited?mesh.geometry.clone():mesh.geometry;
   const sourceSkin=authoredFit?.skins?.[meshIndex]||authoredFit?.skin||(keepSourceWeights?compatibleSourceSkin(room,mesh):null);
   const sourceArm=!authoredFit&&alignLimbs&&rigOptions.rig==='auto'&&room.isNative&&unityUpperComponents.includes(item.component)?pskArmSupport(mesh):null;
   try{
    if(edited){
     const newPosition=geo.attributes.position;
     for(const part of changes){
      for(let i=0;i<part.length;i+=4){
       const vertex=part[i]/3;
       newPosition.setXYZ(vertex,newPosition.getX(vertex)+part[i+1],newPosition.getY(vertex)+part[i+2],newPosition.getZ(vertex)+part[i+3]);
      }
     }
     carrySurfaceNormals(mesh.geometry,geo);
    }
    const {position,normal,uv,pskSourcePoint}=geo.attributes,index=geo.index;
    const groups=geo.groups.length?geo.groups:[{start:0,count:index?.count||position.count,materialIndex:0}];
    const toBind=captureTransform.clone().multiply(mesh.matrixWorld);
    const mirrored=toBind.determinant()<0;
    const normalToBind=new T.Matrix3().getNormalMatrix(toBind),vertex=new T.Vector3();
    let derivedNormals;
    for(const draw of groups){
     if(gloveFit&&!gloveFit.gloveGroups[meshIndex]?.has(draw.materialIndex))continue;
     const material=Array.isArray(mesh.material)?mesh.material[draw.materialIndex]:mesh.material;
     const selectedFaces=gloveFit?.drawIndices?.get(draw.materialIndex);
     const sourceIds=selectedFaces||[];
     if(!selectedFaces)for(let i=draw.start;i<draw.start+draw.count;i++)sourceIds.push(index?index.getX(i):i);
     if(sourceIds.length%3)throw Error('This model part is not made of triangles.');
     const gloveSkin=gloveFit?.skinGroups?.has(draw.materialIndex);
     const image=gloveSkin?null:await materialImage(material.map,'mesh-material.png');
     const normalImage=gloveSkin||material.normalMapType===T.ObjectSpaceNormalMap?null:await materialImage(material.normalMap,'mesh-normal.png');
     let cursor=0;
     while(cursor<sourceIds.length){
      const map=new Map(),indices=[],positions=[],normals=[],uvs=[],pskPoints=[];
      const joints=[],weights=[],armSupport=[];
      let end=cursor;
      while(end+2<sourceIds.length){
       const tri=sourceIds.slice(end,end+3),newCount=tri.filter(i=>!map.has(i)).length;
       if(mirrored)[tri[1],tri[2]]=[tri[2],tri[1]];
       if(map.size+newCount>65535)break;
       for(const original of tri){
        if(!map.has(original)){
         map.set(original,map.size);
         positions.push(...vertex.fromBufferAttribute(position,original).applyMatrix4(toBind).toArray());
         if(rigOptions.rig==='armor')pskPoints.push(pskSourcePoint.getX(original));
         if(sourceArm)armSupport.push(sourceArm(original));
         if(sourceSkin)for(let slot=0;slot<4;slot++){
          const weight=sourceSkin.skinWeight.getComponent(original,slot);
          joints.push(weight>0?sourceSkin.skinIndex.getComponent(original,slot):0);
          weights.push(weight);
         }
         if(normal)vertex.fromBufferAttribute(normal,original);
         if(!normal||!Number.isFinite(vertex.lengthSq())||vertex.lengthSq()<1e-9){
          derivedNormals||=surfaceNormals(geo);
          vertex.fromBufferAttribute(derivedNormals,original);
         }
         if(!Number.isFinite(vertex.lengthSq())||vertex.lengthSq()<1e-9)vertex.set(0,1,0);
         vertex.applyNormalMatrix(normalToBind);
         normals.push(...vertex.toArray());
         uvs.push(uv?.getX(original)||0,uv?.getY(original)||0);
        }
        indices.push(map.get(original));
       }
       end+=3;
      }
      const colour=material.color?material.color.clone().convertLinearToSRGB().toArray().map(v=>Math.round(T.MathUtils.clamp(v,0,1)*255)):[255,255,255];
      const armor=rigOptions.rig==='armor'?{pskPoints,pskDiffuse:material.map?.userData.pskDiffuse}:{};
      const skin=sourceSkin?{sourceSkin:{names:sourceSkin.names,joints,weights}}:{};
      if(sourceArm)skin.armSupport=armSupport;
      const visor=(item.component==='p_head'||rigidHeadMask)&&material.userData.pskGlass;
      const alpha=visor?Math.round(T.MathUtils.clamp(material.opacity,0,1)*255):255;
      packet.push({positions,normals,uvs,indices,image,normalImage,colour:[...colour,alpha],
       ...(visor?{visor:true}:{}),...(gloveSkin?{gloveSkin:true}:{}),...armor,...skin});
      cursor=end;
     }
    }
   }finally{
    if(edited)geo.dispose();
   }
  }
  if(item.component?.startsWith('p_')&&!anchor)throw Error('The current character has no matching prop attachment bone.');
  const component=gloveFit||unityFit?.replacesUpper?'uppr':item.component;
  const result=await api('convert-mesh',{project:getProject(),item:item.id,meshes:packet,component,
   fitImportedTop:!gloveFit&&!!torsoFit,integratedFootwear,gloveReplacement:!!gloveFit,
   ...(gloveFit&&gloveBodyStyle!=null?{gloveBodyStyle}:{}),
   fittedHelmet:!!helmetFit,rigidHeadMask,fittedFootwear:!!footwearFit,...rigOptions});
  return {...result,alignedLimbs:gloveFit||unityFit?['left','right']:aligned?.map(fit=>fit.side)||[],metric,alignedTorso:!gloveFit&&!!torsoFit,correctedOrientation:!!authoredOrientation,upAxis:orientation?.upAxis};
 }
 function pskSource(item){
  const source=item?.rigPskSource||(item?.nativeSource?originalRigInput(item)?.snapshot:item);
  const model=findPreviewAsset(getProject().assets,source?.model,source?.sourceName,source?.sourceResource,true);
  return model&&/\.pskx?$/i.test(model.name)?model:null;
 }
 function originalRigInput(item){
  const fromTarget=item.nativeTarget&&item.targetName?{
   model:item.nativeTarget,sourceName:item.targetName,sourceResource:item.targetResource,
   pskForward:/\.pskx?$/i.test(item.targetName),
  }:null;
  for(const source of [item.rigSource,item.nativeUndo,fromTarget]){
   if(!source)continue;
   const asset=findPreviewAsset(getProject().assets,source.model,source.sourceName,source.sourceResource,true);
   if(asset&&importedMesh.test(asset.name))return {snapshot:rigInput(source),asset};
  }
  return null;
 }
 function fitMatrix(fit={}){
  const position=new T.Vector3().fromArray(fit.position||[0,0,0]);
  const rotation=new T.Quaternion().setFromEuler(new T.Euler(...(fit.rotation||[0,0,0])));
  const scale=new T.Vector3().fromArray(fit.scale||[1,1,1]);
  return new T.Matrix4().compose(position,rotation,scale);
 }
 async function compileFromSource(item,{useOriginal=false,...options}){
  const fromPsk=options.rig==='armor'&&item.nativeSource;
  if(!useOriginal&&!fromPsk)return convertMesh(item,options);
  const original=originalRigInput(item);
  const asset=fromPsk?pskSource(item):original?.asset;
  const snapshot=(fromPsk&&item.rigPskSource)||original?.snapshot;
  if(!asset||!snapshot)throw Error(fromPsk?'The original PSK mesh is unavailable.':'The original imported mesh is unavailable.');
  const room=getRoom(),model=await room.loadModel(asset,getProject().assets,snapshot);
  const group=new T.Group();
  if(room.isNative&&snapshot.pskForward&&/\.pskx?$/i.test(asset.name)){
   model.rotation.y=Math.PI;
   group.userData.pskPreviewYaw=Math.PI;
  }else if(room.isNative&&model.userData.clothToolUnityBundle){
   model.rotateY(Math.PI);
  }
  let meshIndex=0;
  if(useOriginal&&snapshot.meshEdits)model.traverse(mesh=>{
   if(!mesh.isMesh)return;
   const edited=snapshot.meshEdits[meshIndex++];
   const {position,normal}=mesh.geometry.attributes;
   if(!edited||edited.length!==position.count*3)return;
   mesh.geometry.setAttribute('position',new T.Float32BufferAttribute(edited,3));
   carrySurfaceNormals({attributes:{position,normal},index:mesh.geometry.index},mesh.geometry);
  });
  group.add(model);
  group.visible=false;
  group.matrixAutoUpdate=false;
  group.userData.metricScaleAllowed=isUntouchedFit(snapshot.fit);
  group.matrix.copy(fitMatrix(room.getTransform(item.id))).multiply(fitMatrix(snapshot.fit));
  room.world.add(group);
  if(fromPsk)options.sourcePsk=asset.id;
  try{
   if(useOriginal){
    room.setMaterial(item.id,snapshot,group);
    const texture=getProject().assets.find(asset=>asset.id===snapshot.texture);
    if(texture)await room.setTexture(item.id,texture,group);
   }
   return await convertMesh(item,options,group);
  }
  finally{group.removeFromParent();room.dispose(group);}
 }
 const rigForm=$('mesh-rig-fields');
 function prepareRig(item){
  const category=$('mesh-rig-category');
  category.value=rigCategory(item,[...category.options].map(option=>option.value));
  $('mesh-rig-method').value=item.rigSettings?.method||'auto';
  rebuildFromOriginal=undefined;
  rigEditorItem=item;
  const gloveStyle=item.rigSettings?.gloveBodyStyle;
  gloveStyleChoice=gloveStyle==null?null:{value:gloveStyle,label:item.rigSettings.gloveBodyStyleLabel||item.toolReport?.gloveBodyStyleLabel||
   (Number.isInteger(gloveStyle)?'Base game · '+gloveStyle:'Selected GTA style')};
  $('mesh-rig-placement').checked=item.rigSettings?.normalizePlacement!==false;
  $('mesh-rig-sleeves').checked=item.rigSettings?.alignLimbs!==false;
  $('mesh-rig-source-weights').checked=item.rigSettings?.keepSourceWeights!==false;
  const message=rigFitMessage(item.toolReport);
  $('mesh-rig-fit-report').textContent=message;
  $('mesh-rig-fit-report').hidden=!message;
  const bone=$('mesh-rig-bone');
  bone.replaceChildren(...getRoom().bones.map(b=>new Option(b.name,b.name)));
  const startingBone=item.rigSettings?.bone||'SKEL_Spine2';
  if([...bone.options].some(option=>option.value===startingBone))bone.value=startingBone;
  rigFields(item);
 }
 let rigItem;
 convert.onclick=async()=>{
  const item=current();
  if(!item?.model||item.nativeSource)return;
  if(!item.visible||!getRoom().items.has(item.id))await c.toggleEquip(item.id);
  if(current()?.id!==item.id||!getRoom().items.has(item.id))return;
  rigItem=item.id;
  prepareRig(item);rigDialog.showModal();
 };
 async function compileRig(item,keepConfiguration=false,draftMeshEdits=null){
  if(!item)return false;
  const component=$('mesh-rig-category').value;
  const rig=component.startsWith('p_')?'auto':$('mesh-rig-method').value;
  const result=await task(async()=>{
   const options={};
   const remembered={...item.rigSettings};
   for(const [key,id] of Object.entries({alignLimbs:'sleeves',normalizePlacement:'placement',keepSourceWeights:'source-weights'})){
    const visible=!$('mesh-rig-'+id+'-field').hidden;
    options[key]=visible&&$('mesh-rig-'+id).checked;
    if(visible)remembered[key]=options[key];
   }
   const useOriginal=!$('mesh-rig-original-field').hidden&&$('mesh-rig-original').checked;
   if(!$('mesh-rig-glove-style-field').hidden)options.gloveBodyStyle=gloveStyleChoice?.value??null;
   const original=item.nativeSource?originalRigInput(item)?.snapshot:
    rigInput({...item,weighted:!!getRoom().items.get(item.id)?.userData.weighted},getRoom().getTransform(item.id),draftMeshEdits||item.meshEdits);
   const result=await compileFromSource({...item,component},{rig,bone:$('mesh-rig-bone').value,...options,useOriginal});
   if(original)result.item.rigSource=original;
   if(result.alignedLimbs.length)result.item.toolReport.alignedLimbs=result.alignedLimbs;
   if(result.alignedTorso)result.item.toolReport.alignedTorso=true;
   if(result.metric)result.item.toolReport.metricScale=result.metric;
   if(result.correctedOrientation)result.item.toolReport.authoredOrientation=true;
   if(result.upAxis)result.item.toolReport.correctedUpAxis=result.upAxis;
   if(result.item.toolReport.gloveReplacement){
    delete remembered.gloveBodyStyle;
    delete remembered.gloveBodyStyleLabel;
   }
   result.item.rigSettings={...remembered,...result.item.rigSettings};
   const source=pskSource(item);
   if(source){
    const psk=item.rigPskSource||(item.nativeSource?original:item);
    const fit=item.nativeSource?psk.fit:getRoom().getTransform(item.id);
    result.item.rigPskSource={model:source.id,sourceName:source.name,sourceResource:source.resourceName||null,fit,pskForward:psk.pskForward,pskTextureOverrides:psk.pskTextureOverrides};
   }
   await apply(result,keepConfiguration);
   if(rigDialog.open)rigDialog.close();
   const [side,otherSide]=result.alignedLimbs;
   const leg=alignmentKind[component]==='leg';
   const gloves=result.item.toolReport.gloveReplacement;
   const {fittedHelmet,fittedFootwear,footwearVertices}=result.item.toolReport;
   const shoeMessage=fittedFootwear?'Shoes aligned to the ankles with firm sole weights.':'Shoe weights applied to keep the sole and heel stable.';
   const adjustment=fittedHelmet?'Helmet fitted and attached to the head.':footwearVertices?shoeMessage:
    gloves?'Gloves fitted to the wrists and fingers.':otherSide?(leg?'Pant legs aligned before rigging.':'Sleeves aligned before rigging.'):
    side?'Aligned the '+side+(leg?' pant leg':' sleeve')+' before rigging.':'GTA model compiled.';
   const fitMessage=rigFitMessage(result.item.toolReport)||'Check the fit in motion.';
   const metricMessage=result.metric?'Converted '+result.metric.unit+' to meters. ':'';
   const orientationMessage=result.correctedOrientation?'Aligned the source skeleton’s orientation. ':result.upAxis?'Corrected the source up axis. ':'';
   const weightsMessage=result.item.toolReport?.authoredVertices?' Kept compatible source weights.':'';
   const upperMessage=!gloves&&component==='jbib'&&result.item.component==='uppr'?' Uses the torso and arms slot for the built-in hands.':'';
   toast(rig==='manual'?'Starting weights are ready. Paint the remaining weights in Model studio.':metricMessage+orientationMessage+adjustment+weightsMessage+upperMessage+' '+fitMessage);
   return true;
  },'Rigging imported mesh…');
  if(result&&rig==='manual'&&!keepConfiguration){
   $('model-studio').click();
   $('model-selection').value='weight';
  }
  return !!result;
 }
 $('mesh-rig-apply').onclick=()=>compileRig(getProject().items.find(piece=>piece.id===rigItem));
 c.configureRig.mount=(host,item)=>{host.append(rigForm);prepareRig(item);};
 c.configureRig.unmount=()=>rigDialog.insertBefore(rigForm,$('mesh-rig-apply'));
 c.configureRig.compile=compileRig;
 button.onclick=()=>dialog.showModal();$('live-start').onclick=()=>task(async()=>{const item=current();if(!item)throw Error('Choose clothing first.');const channel=$('live-channel').value;let record,index=null,drawable=null;
  if(channel==='model'){const bytes=await getRoom().exportItem(item.id);record=remember(await upload(new File([bytes],'edit.glb',{type:'model/gltf-binary'})));}
  else if(channel==='diffuse'){let image;getRoom().items.get(item.id)?.traverse(m=>{if(!image&&m.isMesh)image=m.material.map?.image;});if(!image)throw Error('Apply an image texture first.');record=await canvasAsset(image,'edit.png');}
  else{const info=await api('native-tool',{project:getProject(),item:item.id,action:'inspect-materials'});const texture=info.embedded.find(t=>t.usage===(channel==='normal'?'NORMAL':'SPECULAR'));if(!texture)throw Error('Generate this surface map in Materials first.');index=texture.index;drawable=texture.drawable;const result=await api('native-tool',{project:getProject(),item:item.id,action:'embedded-export',index,drawable,format:'png'});record=result.export;}
  const result=await api('live-start',{id:record.id,kind:channel});live={...result,item:item.id,project:getProject().id,index,drawable};$('live-file').value=result.file;$('live-status').textContent='Watching locally. Save changes to this file to refresh the character.';
 });$('live-copy').onclick=()=>navigator.clipboard.writeText($('live-file').value);$('live-stop').onclick=()=>task(async()=>{if(live)await api('live-stop',{session:live.session});live=null;$('live-status').textContent='Watching stopped. Your edit files remain on disk.';});
 setInterval(async()=>{if(!live||watchBusy||getProject().id!==live.project||document.querySelector('dialog[open]')||!$('loading-overlay').hidden)return;watchBusy=true;try{const result=await api('live-poll',{session:live.session});if(!result.changed)return;await task(async()=>{const item=getProject().items.find(i=>i.id===live.item);if(!item)return;const record=remember(result.asset);if(live.kind==='diffuse'){item.texture=record.id;await getRoom().setTexture(item.id,record);changed();}else if(live.kind==='model'){item.model=record.id;item.fit={position:[0,0,0],rotation:[0,0,0],scale:[1,1,1]};await getRoom().addItem(item,getProject().assets);await apply(await convertMesh(item));}else{const result=await api('native-tool',{project:getProject(),item:item.id,action:'embedded-replace',drawable:live.drawable,index:live.index,image:record.id});await apply(result);}toast('Updated from your local editor.');});}catch(error){$('live-status').textContent=error.message;}finally{watchBusy=false;}},2000);
 $('blender-plugin').onclick=async()=>{const response=await fetch('/app/integrations/clothroom_blender.py');download(await response.blob(),'clothroom_blender.py');};
 // Recovery and project-wide texture maintenance live together in Project tools.
 const extras=document.createElement('div');extras.innerHTML='<h3>Texture maintenance</h3><label class="field">Largest texture side<select id="texture-budget"><option>512</option><option>1024</option><option selected>2048</option><option>4096</option></select></label><div class="button-row"><button id="textures-scan">Analyse all native clothing</button><button id="textures-optimize">Optimize all native clothing</button></div><pre id="texture-maintenance-report" class="helper"></pre><h3>Find missing project files</h3><input id="recovery-folder" class="wide" placeholder="Folder containing the original files"><button id="recovery-run">Recover exact matching files</button><h3>Saved library filters</h3><select id="filter-presets" class="wide"></select><div class="button-row"><button id="filter-save">Save current filters</button><button id="filter-load">Use filters</button></div>';$('workspace-tools').append(extras);
 $('textures-scan').onclick=()=>task(async()=>{const report=[];for(const item of getProject().items.filter(i=>i.nativeSource)){const info=await api('native-tool',{project:getProject(),item:item.id,action:'inspect-textures'});report.push({name:item.name,...info});}$('texture-maintenance-report').textContent=JSON.stringify(report,null,2);});
 $('textures-optimize').onclick=()=>task(async()=>{const targets=getProject().items.filter(i=>i.nativeSource).map(i=>i.id);for(const id of targets){const result=await api('native-tool',{project:getProject(),item:id,action:'texture-optimize',maxSize:Number($('texture-budget').value),removeUnused:true});result.assets.forEach(remember);getProject().items[getProject().items.findIndex(i=>i.id===id)]=result.item;}await rebuild();changed();$('texture-maintenance-report').textContent='Optimized '+targets.length+' native garments. Each operation is recoverable through History.';});
 $('recovery-run').onclick=()=>task(async()=>{const result=await api('recover-files',{project:getProject(),folder:$('recovery-folder').value});await rebuild();changed();toast('Recovered '+result.recovered.length+' exact matching files.');});
 function filterOptions(){$('filter-presets').replaceChildren(...(getProject().filterPresets||[]).map((p,i)=>new Option(p.name,i)));}document.addEventListener('clothroom-character',filterOptions);
 $('filter-save').onclick=()=>{const name=prompt('Name for these filters','My filters');if(!name)return;(getProject().filterPresets||=[]).push({name,values:Object.fromEntries(['search','slot-filter','gender-filter'].map(id=>[id,$(id).value]))});filterOptions();changed();};$('filter-load').onclick=()=>{const preset=getProject().filterPresets?.[Number($('filter-presets').value)];if(!preset)return;for(const[id,value]of Object.entries(preset.values))if($(id)&&id!=='tag-filter')$(id).value=value;c.renderList();};
 const editorSettings=document.createElement('details');editorSettings.innerHTML='<summary>Optional local model importer</summary><p class="helper">FBX, PSK, DAE, STL and PLY load directly. Import PSK base-color images alongside the mesh. A local Blender installation also enables BLEND, USD and Alembic files. Model files are converted headlessly, with embedded scripts disabled.</p><input id="blender-path" class="wide" placeholder="C:\\Program Files\\Blender Foundation\\Blender 4.5\\blender.exe"><button id="blender-configure">Use this Blender</button>';$('workspace-tools').append(editorSettings);$('blender-configure').onclick=()=>task(async()=>{await api('blender-configure',{path:$('blender-path').value});toast('Local Blender importer configured.');});
 const pakSettings=document.createElement('div');
 pakSettings.innerHTML='<p class="helper">Import folder detects the Unreal version and finds or generates mappings. The first import may download Oodle. Use these settings if a game needs specific files. For IoStore mods, include matching .utoc and .ucas files and the game’s global pair if required.</p><label class="field">Custom decoder (optional)<input id="unreal-path" placeholder="Path to cue4parse.exe or umodel.exe"></label><label class="field">Unreal version or UE Viewer game tag<input id="unreal-game" placeholder="UE5.3"></label><label class="field">Game mappings (.usmap)<input id="unreal-mappings" placeholder="Path to the game’s .usmap file"></label><label class="field">Local Oodle DLL (optional)<input id="unreal-oodle" placeholder="Path to oo2core_9_win64.dll or oodle-data-shared.dll"></label><label class="field">Game folder asset paths (optional)<textarea id="unreal-packages" rows="2" placeholder="One path or wildcard per line, e.g. */Clothing/*.uasset"></textarea></label><button id="unreal-configure" type="button">Save Unreal import settings</button>';
 editorSettings.append(pakSettings);
 $('unreal-configure').onclick=()=>task(async()=>{
  await api('unreal-configure',{path:$('unreal-path').value,game:$('unreal-game').value,mappings:$('unreal-mappings').value,oodle:$('unreal-oodle').value,packages:$('unreal-packages').value});
  toast('Local Unreal importer configured.');
 });
 const viewTools=document.createElement('div');viewTools.innerHTML='<h3>Inspect and arrange</h3><div class="button-row"><button id="quick-look">Quick Look files</button><button id="detach-preview">Separate preview window</button></div><p class="helper">Drag either side panel edge to resize it. The preview window stays linked to this local project.</p>';$('workspace-tools').append(viewTools);
 let previewChannel=null,previewWindow=null,quickPayload=null;
 function openViewer(mode){if(mode!=='quick')quickPayload=null;const name='clothroom-viewer-'+crypto.randomUUID();if(previewChannel)previewChannel.close();previewChannel=new BroadcastChannel(name);previewWindow=window.open('/app/viewer.html?channel='+encodeURIComponent(name),'_blank','width=1000,height=800');if(!previewWindow)throw Error('Allow local preview windows for this app.');previewChannel.onmessage=e=>{if(e.data?.mode==='ready'&&(mode!=='quick'||quickPayload))previewChannel.postMessage(mode==='quick'?quickPayload:{mode:'project',project:getProject()});};}
 $('detach-preview').onclick=()=>openViewer('project');document.addEventListener('clothroom-changed',()=>{if(previewChannel&&previewWindow&&!previewWindow.closed&&!quickPayload)previewChannel.postMessage({mode:'project',project:getProject()});});
 $('quick-look').onclick=()=>choose('.ydd,.ytd,.fbx,.psk,.dae,.stl,.ply,.glb,.gltf,.bin,.obj,.mtl,.png,.jpg,.jpeg,.webp',async files=>{quickPayload=null;openViewer('quick');const assets=[];try{for(const file of files)assets.push(await upload(file));const model=assets.find(a=>/\.(ydd|glb|gltf|obj|fbx|psk|dae|stl|ply)$/i.test(a.name));if(!model)throw Error('Choose a model and its accompanying textures.');quickPayload={mode:'quick',model,assets};previewChannel.postMessage(quickPayload);}catch(error){previewWindow?.close();throw error;}},true);
 const reset=document.createElement('button');reset.id='workspace-reset';reset.textContent='Show panels';reset.onclick=()=>{document.body.dataset.layout='standard';localStorage.setItem('clothroom-layout','standard');getRoom().resize();};document.body.append(reset);
 for(const selector of ['.library','.inspector']){const panel=document.querySelector(selector),handle=document.createElement('div');handle.className='panel-resize';handle.setAttribute('role','separator');handle.setAttribute('aria-label','Resize '+(selector==='.library'?'library':'editor'));panel.append(handle);let start=null;handle.onpointerdown=e=>{start={x:e.clientX,width:panel.getBoundingClientRect().width};handle.setPointerCapture(e.pointerId);};handle.onpointermove=e=>{if(!start)return;const width=Math.max(selector==='.library'?300:240,Math.min(selector==='.library'?Math.min(innerWidth*.68,1000):480,start.width+(e.clientX-start.x)*(selector==='.library'?1:-1)));document.documentElement.style.setProperty(selector==='.library'?'--library-width':'--editor-width',width+'px');getRoom().resize();};handle.onpointerup=()=>{start=null;localStorage.setItem('clothroom-panel-widths',JSON.stringify([document.documentElement.style.getPropertyValue('--library-width'),document.documentElement.style.getPropertyValue('--editor-width')]));};}
 try{const widths=JSON.parse(localStorage.getItem('clothroom-panel-widths')||'null');if(widths){document.documentElement.style.setProperty('--library-width',widths[0]);document.documentElement.style.setProperty('--editor-width',widths[1]);}}catch{}
 return{convertMesh};
}
