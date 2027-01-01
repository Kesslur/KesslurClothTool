import {measure,startTiming} from './loading_metrics.js';
import {PreviewCache} from './preview_cache.js';
const assets=new PreviewCache();
export const packetType='application/vnd.kesslur.preview';
function decodePacket(buffer){
 if(buffer.byteLength<16)throw Error('Truncated preview packet');const view=new DataView(buffer);if(view.getUint32(0,true)!==0x5054434b||view.getUint32(4,true)!==1)throw Error('Unsupported preview packet');
 const length=view.getUint32(8,true),size=view.getUint32(12,true),start=16+length+(4-length%4)%4;if(start+size!==buffer.byteLength)throw Error('Truncated preview packet');
 const header=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,16,length))),types={f32:Float32Array,u16:Uint16Array,u32:Uint32Array};
 function restore(value){if(!value||typeof value!=='object')return value;if(Object.hasOwn(value,'$buffer')){const d=header.buffers[value.$buffer],Type=types[d?.type];if(!Type||!Number.isSafeInteger(d.offset)||!Number.isSafeInteger(d.count)||d.offset%4!==0||d.offset<0||d.count<0||d.offset+d.count*Type.BYTES_PER_ELEMENT>size)throw Error('Invalid preview buffer');return new Type(buffer,start+d.offset,d.count);}if(Array.isArray(value))return value.map(restore);for(const key of Object.keys(value))value[key]=restore(value[key]);return value;}
 return restore(header.document);
}
export function decodePreview(buffer){const done=startTiming('preview.decode');try{return decodePacket(buffer);}catch(error){done('error');throw error;}finally{done();}}
export async function previewResponse(response){if(!response.ok){let message;try{message=(await response.json()).error;}catch{message='Could not load preview';}throw Error(message);}return response.headers.get('content-type')?.includes(packetType)?decodePreview(await response.arrayBuffer()):response.json();}
export async function loadNativeAsset(asset){return assets.get(asset.id,()=>measure('preview.asset-load',async()=>previewResponse(await fetch('/api/preview-assets/'+asset.id+'?packet=2',{headers:{Accept:packetType}}))));}
