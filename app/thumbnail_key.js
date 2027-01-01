export const THUMBNAIL_VERSION=40;
export const THUMBNAIL_WIDTH=320,THUMBNAIL_HEIGHT=384;

export function thumbnailItem(item,variations){
 const variant=variations[0];
 if(!variant)return item;
 if(!item.nativeTextureSource)return {...item,nativeTextureSource:variant.id,nativeTextureSlot:0};
 const selected=variations[item.nativeTextureSlot];
 const active=selected?.id===item.nativeTextureSource?selected:variations.find(asset=>asset.id===item.nativeTextureSource);
 if(variant===active)return item;
 const first=item.textureVariations?.[variant.name]??item.textureVariations?.[variant.id];
 return {...item,nativeTextureSource:variant.id,nativeTextureSlot:0,texture:first?.texture||null,colour:first?.colour||'#ffffff'};
}

export function thumbnailAppearance(item,hairColour){
  const appearance=[THUMBNAIL_VERSION,item.component,item.thumbnailView,item.previewSurface,item.roughnessEdited,item.model,item.sourceName,item.sourceResource,item.gender,item.nativeTextureSource,item.texture,item.colour,item.roughness,item.fit,item.meshEdits];
  if(item.nativeSource)appearance.push('native-variation-binding-v2');
  if(['hair','berd','teef'].includes(item.component))appearance.push(hairColour||'#3b2c23');if(item.component==='berd')appearance.push('beard-cutout-v1');if(item.component==='decl')appearance.push('ped-decal-opacity-v2');if(['p_eyes','p_lwrist','p_rwrist'].includes(item.component))appearance.push('prop-surface-and-anchor-v1');if(/\.pskx?$/i.test(item.sourceName||'')){appearance.push('psk-companion-maps-v2');if(item.pskTextureOverrides)appearance.push(item.pskTextureOverrides);}if(/\.(obj|fbx|dae|gltf|glb|vrm)$/i.test(item.sourceName||''))appearance.push('relative-model-companions-v1');return JSON.stringify(appearance);
}
export const thumbnailStamp=(item,hairColour)=>hashThumbnailAppearance(thumbnailAppearance(item,hairColour));
export async function hashThumbnailAppearance(values){
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(values));
  return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
 }
