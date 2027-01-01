// Cache immutable preview data, never editable scene objects or GPU resources.
export function previewBytes(value,seen=new Set()){
 if(value==null)return 0;
 if(typeof value==='string')return value.length*2;
 if(typeof value!=='object')return 8;
 if(seen.has(value))return 0;seen.add(value);
 if(ArrayBuffer.isView(value))return 32+previewBytes(value.buffer,seen);
 if(value instanceof ArrayBuffer)return value.byteLength;
 return 64+Object.entries(value).reduce((size,[key,child])=>size+key.length*2+previewBytes(child,seen),0);
}
export class PreviewCache{
 constructor(limit=64*1024*1024,maxEntries=32){this.limit=limit;this.maxEntries=maxEntries;this.entries=new Map();this.pending=new Map();this.bytes=0;}
 get(key,load){
  const hit=this.entries.get(key);
  if(hit){this.entries.delete(key);this.entries.set(key,hit);return Promise.resolve(hit.value);}
  if(this.pending.has(key))return this.pending.get(key);
  const request=Promise.resolve().then(load).then(value=>{
   const size=previewBytes(value);
   if(size<=this.limit){
    this.entries.set(key,{value,size});this.bytes+=size;
    while(this.bytes>this.limit||this.entries.size>this.maxEntries){const oldest=this.entries.keys().next().value;this.bytes-=this.entries.get(oldest).size;this.entries.delete(oldest);}
   }
   return value;
  }).finally(()=>this.pending.delete(key));
  this.pending.set(key,request);return request;
 }
}
