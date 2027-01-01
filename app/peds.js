import {nativePedProp} from './native_ped_import.js';
import * as T from 'three';

export function setupPedProjects(c){
 const {$,getProject,getRoom,current,choose,upload,remember,api,task,changed,rebuild,toast}=c;
 const section=document.createElement('details');section.id='ped-project-settings';section.innerHTML='<summary>Custom character project</summary><p class="helper">Create a native addon ped from a whole-body mesh, or import an existing ped’s YFT and companion files. Mesh-to-ped rigging and body-part partitioning are experimental.</p><label class="field character-inline-field"><span>New ped model name:</span><input id="custom-ped-name" value="my_character" pattern="[a-z][a-z0-9_]{2,39}"></label><div class="button-row"><button id="ped-from-mesh">Use selected whole-body mesh</button><button id="ped-from-native">Import native ped files</button></div><button id="ped-default-project" class="wide">Return to freemode clothing project</button><p id="ped-project-status" class="helper"></p><label class="field character-inline-field"><span>Reusable fitting bodies:</span><select id="body-presets" class="wide"></select></label><div class="button-row"><button id="body-preset-save">Save current body</button><button id="body-preset-use">Use body</button><button id="body-preset-link">Use for this garment</button></div>';$('body-controls').after(section);
 function name(){const value=$('custom-ped-name').value.trim();if(!/^[a-z][a-z0-9_]{2,39}$/.test(value))throw Error('Use 3–40 lowercase letters, numbers or underscores.');return value;}
 $('ped-from-mesh').onclick=()=>task(async()=>{const item=current();if(!item?.nativeSource)throw Error('Import a whole-body mesh and use Convert this mesh for GTA first.');const group=getRoom().items.get(item.id);if(!group||new T.Box3().setFromObject(group).getSize(new T.Vector3()).y<1)throw Error('Choose an entire body model, rather than one garment.');getProject().customPed={name:name(),body:item.nativeSource,bodyItemId:item.id,gender:item.gender||getProject().gender||'male'};getProject().ped=item.nativeSource;item.isPedBody=true;item.component='pedBody';await rebuild();changed();toast('Native character project created. Build a FiveM pack to export its ped files.');});
 async function loadNativePed(source,records,modelName){
  const preview=remember(await api('ped-preview',{source,assets:records}));
  const project=getProject();
  project.customPed={name:modelName,sourceYft:source.id,sourceName:source.name,files:records,gender:project.gender||'male'};
  project.ped=preview.id;
  await rebuild();
  changed();
  toast('Native ped and its original skeleton loaded.');
 }
 $('ped-from-native').onclick=()=>choose('.yft,.ydd,.ytd,.ymt,.yld,.yed,.ycd',async files=>{
  const records=[];
  for(const file of files)records.push(remember(await upload(file)));
  const source=records.find(asset=>/\.yft$/i.test(asset.name));
  if(!source)throw Error('Select the ped’s YFT together with its companion files.');
  await loadNativePed(source,records,name());
 },true);
 const imported=document.createElement('section');
 imported.innerHTML='<h3>Imported characters and props</h3><div></div>';
 section.querySelector('#ped-project-status').after(imported);
 function renderImportedProps(){
  const assets=getProject().assets,rows=imported.lastElementChild;
  const groups=new Map();
  for(const asset of assets){
   const name=asset.name.toLowerCase();
   if(!/\.(yft|ydd|ymt|ytd|yld|yed|ycd)$/.test(name))continue;
   const model=name.replace(/(?:_p)?\.[^.]+$/,'');
   const folders=(asset.sourcePath||asset.resourcePath||'').replaceAll('\\','/').toLowerCase().split('/').slice(0,-1);
   if(folders.at(-1)?.endsWith('.rpf'))folders.pop();
   const scope=folders.join('/'),key=JSON.stringify([scope,model]);
   if(!groups.has(key))groups.set(key,{model,scope,records:[]});
   groups.get(key).records.push(asset);
  }
  const characters=[...groups.values()].filter(group=>group.records.some(asset=>/\.yft$/i.test(asset.name)||nativePedProp(asset)));
  imported.hidden=!characters.length;
  rows.replaceChildren();
  for(const {model,scope,records} of characters){
   const source=records.find(record=>record.name.toLowerCase()===model+'.yft');
   const edition=scope.split('/').find(folder=>['legacy','enhanced'].includes(folder));
   const row=document.createElement('p');
   row.className='helper';
   row.textContent=model+(edition?' · '+edition:'')+(source?'':' · Needs '+model+'.yft and its companion files');
   if(source){
    const load=document.createElement('button');
    load.type='button';load.textContent='Load character';
    load.onclick=()=>task(()=>loadNativePed(source,records,model));
    row.append(' ',load);
   }
   rows.append(row);
  }
 }
 for(const event of ['clothroom-import-finished','clothroom-character'])document.addEventListener(event,renderImportedProps);
 $('ped-default-project').onclick=()=>task(async()=>{getProject().ped=null;delete getProject().customPed;for(const item of getProject().items)if(item.isPedBody)item.visible=false;await rebuild();changed();});
 function render(){const project=getProject();$('ped-project-status').textContent=project.customPed?'Native ped build target: '+project.customPed.name:'Freemode clothing project.';if(project.customPed)$('custom-ped-name').value=project.customPed.name;$('body-presets').replaceChildren(...(project.bodyPresets||[]).map(p=>new Option(p.name,p.id)));}
 $('body-preset-save').onclick=()=>{const project=getProject(),label=prompt('Name for this fitting body','My fitting body');if(!label)return;(project.bodyPresets||=[]).push({id:crypto.randomUUID(),name:label,gender:project.gender||'male',parts:structuredClone(project.bodyParts?.[project.gender||'male']||{}),pose:structuredClone(project.bodyPose?.[project.gender||'male']||{})});changed();render();};
 $('body-preset-use').onclick=()=>task(async()=>{const project=getProject(),preset=project.bodyPresets?.find(p=>p.id===$('body-presets').value);if(!preset)return;project.ped=null;project.gender=preset.gender;(project.bodyParts||={})[preset.gender]=structuredClone(preset.parts);(project.bodyPose||={})[preset.gender]=structuredClone(preset.pose);project.activeBodyProfile=preset.id;await rebuild();changed();});
 $('body-preset-link').onclick=()=>{const item=current(),preset=getProject().bodyPresets?.find(p=>p.id===$('body-presets').value);if(!item||!preset){toast('Select a garment and save a fitting body first.');return;}item.bodyProfile=structuredClone(preset);changed();toast('This body will load when you select the garment.');};
 document.addEventListener('clothroom-character',render);document.addEventListener('clothroom-changed',()=>{const definition=getProject().customPed;if(!definition?.bodyItemId)return;const item=getProject().items.find(i=>i.id===definition.bodyItemId);if(item?.nativeSource){definition.body=item.nativeSource;item.component='pedBody';getProject().ped=item.nativeSource;}});
}
