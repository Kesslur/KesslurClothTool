// Index immutable manifest records once; append-only imports and thumbnail saves
// extend the index without rescanning an entire clothing pack.
const indexes=new WeakMap();
export function invalidatePreviewCompanions(assets){indexes.delete(assets);}
function indexFor(assets){
 let index=indexes.get(assets);
 if(index&&(assets.length<index.length||(index.length&&(assets[0]!==index.first||assets[index.length-1]!==index.last))))index=null;
 if(!index){index={length:0,resources:new Map(),byId:new Map(),positions:new WeakMap(),first:null,last:null};indexes.set(assets,index);}
 for(let i=index.length;i<assets.length;i++){
  const asset=assets[i],name=asset.name.toLowerCase();
  const entry={asset,index:i};
  if(!index.byId.has(asset.id))index.byId.set(asset.id,[]);
  index.byId.get(asset.id).push(entry);
  if(!index.positions.has(asset))index.positions.set(asset,[]);
  index.positions.get(asset).push(entry);
  if(!name.endsWith('.ytd')&&!name.endsWith('.yld')&&!name.endsWith('.ymt')&&!name.endsWith('.meta'))continue;
  const resource=asset.resourceName||null;let group=index.resources.get(resource);if(!group){group={textures:[],cloth:[],expressions:[],stems:new Map(),ids:new Map(),objects:new WeakMap()};index.resources.set(resource,group);}
  if(name.endsWith('.ymt')||name.endsWith('.meta')){group.expressions.push(entry);continue;}if(name.endsWith('.yld')){group.cloth.push(entry);continue;}
  group.textures.push(entry);if(!group.ids.has(asset.id))group.ids.set(asset.id,asset);
  const duplicates=group.objects.get(asset);if(duplicates)duplicates.push(entry);else group.objects.set(asset,[entry]);
  const split=name.lastIndexOf('^'),prefix=split<0?'':name.slice(0,split+1),match=name.slice(split+1).match(/^([a-z_]+)_diff_(\d{3,4})_/);
  if(match){const stem=prefix+match[1]+'_diff_'+match[2]+'_';if(!group.stems.has(stem))group.stems.set(stem,[]);group.stems.get(stem).push(entry);}
 }
 index.length=assets.length;index.first=assets[0];index.last=assets.at(-1);return index;
}
export function findPreviewAsset(assets,id,sourceName,sourceResource,matchResource=false){
 if(!id)return undefined;
 const matches=indexFor(assets).byId.get(id);
 if(!matches)return undefined;
 if(!sourceName&&!matchResource)return matches[0].asset;
 const inScope=({asset})=>(asset.resourceName||null)===(sourceResource||null);
 const exact=matches.find(entry=>(!sourceName||entry.asset.name===sourceName)&&(!matchResource||inScope(entry)));
 if(exact)return exact.asset;
 if(matchResource&&sourceResource)return matches.find(inScope)?.asset;
 return matches[0].asset;
}
function normalizedCompanionPath(value){
 const segments=[];
 for(const part of value.toLowerCase().split('/')){
  if(part==='..')segments.pop();
  else if(part&&part!=='.')segments.push(part);
 }
 return segments.join('/');
}
export function findLocalModelCompanion(assets,owner,reference,{preferOriginal=false}={}){
 const relative=reference.replaceAll('\\','/').replace(/^.*?\/assets\/[a-f0-9]{64}\//i,'');
 let decoded=relative;
 try{decoded=decodeURIComponent(relative);}catch{}
 const name=decoded.split('/').at(-1).toLowerCase();
 const ownerPath=owner.sourcePath||owner.resourcePath||owner.name;
 const folder=ownerPath.replaceAll('\\','/').split('/').slice(0,-1).join('/');
 const expected=normalizedCompanionPath(folder+'/'+decoded);
 const canConvert=/\.(tga|tiff?|exr|ktx2)$/i.test(name);
 const converted=canConvert&&!preferOriginal&&assets.find(asset=>asset.sourcePath?.replaceAll('\\','/').toLowerCase()===expected&&/\.png$/i.test(asset.name));
 if(converted)return converted;
 let sameFolder,sameResource,any;
 for(const asset of assets){
  const path=(asset.sourcePath||asset.resourcePath||asset.name).replaceAll('\\','/').toLowerCase();
  if(canConvert&&preferOriginal&&asset.name.toLowerCase()!==name)continue;
  if(asset.name.toLowerCase()!==name&&path.split('/').at(-1)!==name)continue;
  if(path===expected)return asset;
  if(path.split('/').slice(0,-1).join('/')===folder.toLowerCase())sameFolder??=asset;
  if((asset.resourceName||null)===(owner.resourceName||null))sameResource??=asset;
  any??=asset;
 }
 return sameFolder||sameResource||any;
}
export function hasLooseAsset(assets,record){
 return indexFor(assets).byId.get(record.id)?.some(({asset})=>
  asset.name===record.name&&(asset.resourceName||null)===(record.resourceName||null)&&!asset.resourcePath
 )??false;
}
export function replaceNativeAsset(project,index,a){
 const old=project.assets[index];
 if(old.id!==a.id||old.name!==a.name){
  for(const item of project.items){
   if(item.nativeTarget===old.id&&item.targetResource===old.resourceName&&item.targetName===old.name){
    item.nativeTarget=a.id;item.targetName=a.name;
   }
   if(item.sourceResource!==old.resourceName)continue;
   if(item.sourceName===old.name&&(item.model===old.id||item.nativeSource===old.id)){
    if(item.model===old.id)item.model=a.id;
    if(item.nativeSource===old.id)item.nativeSource=a.id;
    item.sourceName=a.name;item.meshEdits=null;
   }
   if(item.nativeTextureSource===old.id)item.nativeTextureSource=a.id;
   if(item.clothSource===old.id)item.clothSource=a.id;
   if(item.textureVariations?.[old.id]&&old.id!==a.id){
    item.textureVariations[a.id]=item.textureVariations[old.id];
    delete item.textureVariations[old.id];
   }
  }
 }
 project.assets[index]=a;
 invalidatePreviewCompanions(project.assets);
}

export function previewCompanions(asset,item,assets){
 const group=indexFor(assets).resources.get(asset.resourceName||null);if(!group)return [];
 const name=asset.name.toLowerCase(),split=name.lastIndexOf('^'),prefix=split<0?'':name.slice(0,split+1),short=name.slice(split+1),match=short.match(/^(p_head|p_eyes|p_ears|p_lwrist|p_rwrist|[a-z]+)_(\d{3,4})/),stem=match?prefix+match[1]+'_diff_'+match[2]+'_':null;
 const selected=item?.nativeTextureSource&&group.ids.get(item.nativeTextureSource),textures=selected?group.objects.get(selected):stem?(group.stems.get(stem)||[]):group.textures;
 // Both lists retain manifest order, including repeated record objects.
 const result=[];let a=0,b=0;while(a<textures.length||b<group.cloth.length){if(b>=group.cloth.length||a<textures.length&&textures[a].index<group.cloth[b].index)result.push(textures[a++].asset);else result.push(group.cloth[b++].asset);}if(match?.[1]==='feet'&&group.expressions.length)return [...result,...group.expressions.map(entry=>entry.asset)];return result;
}

const variationLists=new WeakMap();
export function previewTextureVariations(asset,assets){
 const group=indexFor(assets).resources.get(asset.resourceName||null);
 if(!group)return [];
 const cached=variationLists.get(asset);
 if(cached?.group===group&&cached.textureCount===group.textures.length)return cached.variations;
 const stem=asset.name.replace(/\.ydd$/i,'').toLowerCase();
 const canonical=/^(p_head|p_eyes|p_ears|p_lwrist|p_rwrist|[a-z]+)_\d{3,4}/i.test(stem.split('^').pop());
 const variations=previewCompanions(asset,null,assets).filter(record=>/\.ytd$/i.test(record.name)&&
  (canonical||record.name.slice(0,-4).toLowerCase()===stem)).sort((a,b)=>a.name.localeCompare(b.name));
 variationLists.set(asset,{group,textureCount:group.textures.length,variations});
 return variations;
}

// Inspection reads one model and all its texture slots, never the rest of the
// outfit. Avoid serializing an entire large project once for every item.
export function inspectionProject(project,item,{forTool=false}={}){
 const assets=project.assets,index=indexFor(assets);
 const source=index.byId.get(item.nativeSource||item.model)?.find(({asset})=>
  (!item.sourceName||asset.name===item.sourceName)&&(asset.resourceName||null)===(item.sourceResource||null)
 )?.asset;
 const ids=new Set(['model','texture','nativeSource','nativeTarget','nativeTextureSource','thumbnail','clothSource'].map(key=>item[key]).filter(Boolean));
 if(forTool)for(const variation of Object.values(item.textureVariations||{}))if(variation.texture)ids.add(variation.texture);
 const entries=new Set();
 for(const id of ids)for(const entry of index.byId.get(id)||[])entries.add(entry);
 if(source){
  for(const asset of previewCompanions(source,{...item,nativeTextureSource:null},assets)){
   for(const entry of index.positions.get(asset))entries.add(entry);
  }
 }
 const relevant=[...entries].sort((a,b)=>a.index-b.index).map(({asset})=>asset);
 const {nativeUndo,meshEdits,rigSource,rigPskSource,...record}=item;
 if(forTool){
  if(meshEdits)record.meshEdits=meshEdits;
  if(rigSource)record.rigSource=rigSource;
  if(rigPskSource)record.rigPskSource=rigPskSource;
 }
 return {format:project.format,id:project.id,name:project.name,gender:project.gender,assets:relevant,items:[record]};
}
