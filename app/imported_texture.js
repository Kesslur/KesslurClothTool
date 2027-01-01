import {FloatType,HalfFloatType,RGBAFormat,RGFormat,RedFormat,DataUtils} from 'three';

export const needsTextureConversion=name=>/\.(tga|tiff?|exr|ktx2)$/i.test(name);

export async function texturePNG(record,url,api){
 const name=record.name.replace(/\.[^.]+$/,'.png');
 if(/\.(?:tga|tiff?)$/i.test(record.name))return api('texture-import',{id:record.id,name:record.name});
 const response=await fetch(url);
 if(!response.ok)throw Error('Could not read '+record.name+'.');
 const bytes=await response.arrayBuffer();
 let data,width,height,format,type,flip=false;
 if(/\.exr$/i.test(record.name)){
  const {EXRLoader}=await import('three/addons/loaders/EXRLoader.js');
  ({data,width,height,format,type}=new EXRLoader().setDataType(FloatType).parse(bytes));
  flip=true;
 }else{
  const {KTX2Loader}=await import('three/addons/loaders/KTX2Loader.js');
  const view=new DataView(bytes);
  if(view.byteLength<48)throw Error('Incomplete KTX2 header.');
  if(!view.getUint32(20,true)||!view.getUint32(24,true)||view.getUint32(20,true)>8192||view.getUint32(24,true)>8192)throw Error('Textures may be at most 8,192 pixels per side.');
  if(view.getUint32(28,true)>0||view.getUint32(32,true)>1||view.getUint32(36,true)!==1)throw Error('Choose a single 2D KTX2 texture.');
  const loader=new KTX2Loader().setTranscoderPath('/vendor/addons/libs/basis/').setWorkerLimit(1);
  loader.detectSupport({extensions:{has:()=>false}});
  let texture;
  try{
   texture=await new Promise((resolve,reject)=>loader.parse(bytes,resolve,reject));
   ({format,type}=texture);
   ({data,width,height}=texture.mipmaps[0]||texture.image);
  }finally{texture?.dispose();loader.dispose();}
 }
 const channels=new Map([[RGBAFormat,4],[RGFormat,2],[RedFormat,1]]).get(format);
 if(!channels||!data||data.length!==width*height*channels)throw Error('Unsupported KTX2 pixel encoding. Export as Basis Universal, uncompressed KTX2, or PNG.');
 if(!width||!height||width>8192||height>8192)throw Error('Textures may be at most 8,192 pixels per side.');
 const canvas=document.createElement('canvas');
 canvas.width=width;
 canvas.height=height;
 const context=canvas.getContext('2d'),image=context.createImageData(width,height);
 const floating=type===FloatType||type===HalfFloatType;
 const encode=(value,alpha)=>{
  if(!floating)return value;
  const linear=Math.max(0,Math.min(1,type===HalfFloatType?DataUtils.fromHalfFloat(value):value));
  return 255*(alpha?linear:linear<=.0031308?linear*12.92:1.055*linear**(1/2.4)-.055);
 };
 for(let y=0;y<height;y++)for(let x=0;x<width;x++){
  const from=((flip?height-1-y:y)*width+x)*channels,to=(y*width+x)*4;
  image.data[to]=encode(data[from],false);
  image.data[to+1]=encode(data[from+(channels>1?1:0)],false);
  image.data[to+2]=channels===2?0:encode(data[from+(channels>2?2:0)],false);
  image.data[to+3]=channels===4?encode(data[from+3],true):255;
 }
 context.putImageData(image,0,0);
 const blob=await new Promise((resolve,reject)=>canvas.toBlob(value=>value?resolve(value):reject(Error('Could not encode the texture.')),'image/png'));
 return new File([blob],name,{type:'image/png'});
}
