const freemodePed=/^mp_[mf]_freemode_\d{2}$/i;
const gtaPed=/^(?:[agmsu]_[mf]_[moy]_[a-z0-9_]+|(?:ig|cs|csb|hc)_[a-z0-9_]+|mp_[mf]_[a-z0-9_]+_\d{2}|player_(?:one|two|zero))$/i;
const wearable=/\^|_p$|^(?:p_head|p_eyes|p_ears|p_lwrist|p_rwrist|head|berd|hair|uppr|lowr|hand|feet|teef|accs|task|decl|jbib)_\d/i;

export function nativePedProp(record){
 const name=stem(record.name);
 return /\.ydd$/i.test(record.name)&&name.endsWith('_p')&&gtaPed.test(name.slice(0,-2));
}

function stem(name){
 return name.replace(/\.(?:ydd|yft)$/i,'').toLowerCase();
}

function location(record,name){
 const path=(record.sourcePath||record.resourcePath||'').replaceAll('\\','/').toLowerCase();
 return JSON.stringify([record.resourceName?.toLowerCase()||null,path.split('/').slice(0,-1).join('/'),name]);
}

export function nativePedMatcher(records){
 const fragments=new Set(records.filter(record=>/\.yft$/i.test(record.name)).map(record=>location(record,stem(record.name))));
 return record=>{
  if(!/\.(?:ydd|yft)$/i.test(record.name))return false;
  const name=stem(record.name);
  if(nativePedProp(record))return true;
  if(wearable.test(name))return false;
  return freemodePed.test(name)||gtaPed.test(name)||(/\.ydd$/i.test(record.name)&&fragments.has(location(record,name)));
 };
}

export function removePedClothing(project){
 const isPed=nativePedMatcher(project.assets||[]);
 const sources=new Map((project.assets||[]).map(asset=>[JSON.stringify([asset.id,asset.name,asset.resourceName||null]),asset]));
 const removed=new Set();
 const items=project.items.filter(item=>{
  if(!item.nativeSource||!item.sourceName)return true;
  const record=sources.get(JSON.stringify([item.nativeSource,item.sourceName,item.sourceResource||null]));
  if(!isPed(record||{name:item.sourceName,resourceName:item.sourceResource}))return true;
  removed.add(item.id);
  return false;
 });
 if(!removed.size)return;
 project.items=items;
 for(const outfit of project.outfits||[])if(Array.isArray(outfit.items))outfit.items=outfit.items.filter(item=>!removed.has(item.id));
}
