export function setupOutfits(c){
 const {$,getProject,current,getRoom,changed,rebuild,task,wear,toast}=c;
 const panel=document.createElement('details');panel.id='outfit-settings';panel.innerHTML='<summary>Wear together & outfit presets</summary><p class="helper">Pair the selected garment with matching arms, an undershirt or other pieces. Pairings and alternatives are included in the exported KesslurClothTool dressing menu.</p><label class="field">Always wear these pieces together<select id="outfit-required" multiple size="5"></select></label><label class="field">Alternative versions<select id="outfit-variants" multiple size="4"></select></label><button id="outfit-pair-save" class="wide">Save pairing</button><h3>Complete outfits</h3><label class="field character-inline-field"><span>Outfit name:</span><input id="outfit-name" placeholder="Summer uniform"></label><button id="outfit-save" class="wide">Save visible outfit</button><select id="outfit-presets" class="wide"></select><div class="button-row"><button id="outfit-use">Wear outfit</button><button id="outfit-delete">Remove preset</button></div>';$('game-metadata').after(panel);
 function renderPairings(){
  const project=getProject(),item=current();
  if(!item||!$('item-advanced-tools')?.open)return;
  for(const [id,key]of [['outfit-required','requiredItems'],['outfit-variants','variantItems']]){
   const candidates=project.items.filter(candidate=>candidate.id!==item?.id&&candidate.gender===(item?.gender||project.gender)&&!candidate.isPedBody&&(key==='requiredItems'?candidate.component!==item?.component:candidate.component===item?.component));
   const selected=new Set(item?.metadata?.[key]||[]);
   $(id).replaceChildren(...candidates.map(candidate=>new Option(candidate.name,candidate.id,false,selected.has(candidate.id))));
  }
 }
 let presetStamp=null;
 function renderPresets(){
  const outfits=getProject().outfits||[],stamp=JSON.stringify(outfits.map(outfit=>[outfit.id,outfit.name]));
  if(stamp===presetStamp)return;
  presetStamp=stamp;
  const input=$('outfit-presets'),previous=input.value;
  input.replaceChildren(...outfits.map(outfit=>new Option(outfit.name,outfit.id)));
  if(outfits.some(outfit=>outfit.id===previous))input.value=previous;
 }
 function render(){renderPairings();renderPresets();}
 document.addEventListener('toggle',event=>{if(event.target.id==='item-advanced-tools')renderPairings();},true);
 for(const event of ['clothroom-inspector','clothroom-character','clothroom-changed'])document.addEventListener(event,render);
 $('outfit-pair-save').onclick=()=>{const item=current();if(!item)return;item.metadata={...(item.metadata||{}),requiredItems:[...$('outfit-required').selectedOptions].map(o=>o.value),variantItems:[...$('outfit-variants').selectedOptions].map(o=>o.value)};changed();toast('Pairing saved. Select the garment to wear its matching pieces.');};
 let pairing=false;
 document.addEventListener('clothroom-wear',event=>{if(pairing)return;pairing=true;let reload=false;try{for(const id of event.detail.metadata?.requiredItems||[]){const item=getProject().items.find(i=>i.id===id);if(item&&item.gender===event.detail.gender){wear(item);if(!getRoom().items.has(item.id))reload=true;}}}finally{pairing=false;}if(reload)requestAnimationFrame(()=>task(rebuild));});
 $('outfit-save').onclick=()=>{const p=getProject(),name=$('outfit-name').value.trim();if(!name){toast('Give this outfit a name.');return;}const items=p.items.filter(i=>i.visible&&!i.isPedBody&&i.gender===p.gender).map(i=>({id:i.id,variation:i.nativeTextureSource||null,texture:i.texture||null,colour:i.colour||'#ffffff'}));if(!items.length){toast('Wear some clothing first.');return;}(p.outfits||=[]).push({id:crypto.randomUUID(),name,gender:p.gender,items,parts:structuredClone(p.bodyParts?.[p.gender]||{})});changed();render();toast('Outfit saved.');};
 $('outfit-use').onclick=()=>task(async()=>{const p=getProject(),outfit=p.outfits?.find(o=>o.id===$('outfit-presets').value);if(!outfit)return;p.gender=outfit.gender;p.ped=null;(p.bodyParts||={})[p.gender]=structuredClone(outfit.parts||{});for(const item of p.items){const selected=outfit.items.find(i=>i.id===item.id);item.visible=!!selected;if(selected){item.texture=selected.texture||null;item.colour=selected.colour||'#ffffff';if(selected.variation)item.nativeTextureSource=selected.variation;}}await rebuild();changed();});
 $('outfit-delete').onclick=()=>{const p=getProject();p.outfits=(p.outfits||[]).filter(o=>o.id!==$('outfit-presets').value);changed();render();};
}
