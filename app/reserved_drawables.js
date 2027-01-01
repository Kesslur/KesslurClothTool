const audited = new Map();

export function isNativePlaceholder(item){
 return !!item?.nativePlaceholder&&item.nativePlaceholder===item.nativeSource;
}

export async function findNativePlaceholders(api,models,signal){
 const sources=[...new Set(models.filter(Boolean))];
 const unchecked=sources.filter(id=>!audited.has(id));
 if(unchecked.length){
  const results=await api('native-drawable-placeholders',{models:unchecked},false,{progress:false,signal});
  signal?.throwIfAborted();
  for(const [id,reserved] of Object.entries(results))audited.set(id,reserved);
 }
 return new Set(sources.filter(id=>audited.get(id)));
}

export function reserveNativePlaceholder(item){
 if(isNativePlaceholder(item)&&item.reserveDrawable&&!item.visible&&!item.keepEquipped)return false;
 Object.assign(item,{nativePlaceholder:item.nativeSource,reserveDrawable:true,visible:false,keepEquipped:false});
 for(const field of ['thumbnail','thumbnailKey','thumbnailAppearance','thumbnailVersion','thumbnailError'])delete item[field];
 return true;
}
