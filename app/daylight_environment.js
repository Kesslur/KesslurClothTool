import * as T from 'three';

// A local outdoor reflection environment replaces studio softboxes in Daylight.
// Only timecycle colors are used; no downloaded HDR or user assets are bundled.
export function daylightEnvironment(renderer,reference){
 const sky=reference?.sky;if(!sky)return null;
 const width=256,height=128,pixels=new Float32Array(width*height*4);
 const horizon=sky.horizon,zenith=sky.zenith,ground=reference.naturalUp.linearRGB;
 const scale=3/Math.max(...reference.sun.linearRGB);
 for(let y=0;y<height;y++){
  const up=Math.sin(((y+.5)/height-.5)*Math.PI);
  const blend=Math.pow(Math.abs(up),.6);
  for(let x=0;x<width;x++)for(let c=0;c<4;c++){
   const offset=(y*width+x)*4+c;
   pixels[offset]=c===3?1:up>=0?((1-blend)*horizon[c]+blend*zenith[c])*sky.hdr*scale:((1-blend)*horizon[c]*sky.hdr+blend*ground[c])*scale;
  }
 }
 const texture=new T.DataTexture(pixels,width,height,T.RGBAFormat,T.FloatType);texture.mapping=T.EquirectangularReflectionMapping;texture.needsUpdate=true;
 const generator=new T.PMREMGenerator(renderer);
 try{return generator.fromEquirectangular(texture);}finally{texture.dispose();generator.dispose();}
}
