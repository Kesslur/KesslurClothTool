// Keep decoded pixels across model switches, never shared GPU texture objects.
// LRU eviction drops references; active textures can safely keep their images.
const cache=new Map();let bytes=0;
const limit=64*1024*1024;
async function pixels(uri){
 // Native normal/specular maps use alpha as data. HTML image decoding can
 // premultiply away RGB where that channel is zero or lose precision near zero.
 if(typeof createImageBitmap==='function'){
  const response=await fetch(uri);if(!response.ok)throw Error('Could not read model texture');
  return createImageBitmap(await response.blob(),{premultiplyAlpha:'none',colorSpaceConversion:'none',imageOrientation:'none'});
 }
 return new Promise((resolve,reject)=>{const image=new Image();image.onload=()=>resolve(image);image.onerror=()=>reject(Error('Could not decode model texture'));image.src=uri;});
}
export function decodedImage(uri){
 const found=cache.get(uri);if(found){cache.delete(uri);cache.set(uri,found);return found.promise;}
 const entry={bytes:0,promise:null};
 entry.promise=pixels(uri).then(image=>{entry.bytes=image.width*image.height*4+uri.length*2;if(cache.get(uri)===entry)bytes+=entry.bytes;while(bytes>limit&&cache.size){const key=cache.keys().next().value,old=cache.get(key);cache.delete(key);bytes-=old.bytes;}return image;}).catch(error=>{if(cache.get(uri)===entry)cache.delete(uri);throw error;});
 cache.set(uri,entry);return entry.promise;
}
