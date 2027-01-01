// Legacy's filmic rational curve and final color correction. Parameters come
// from the user's local timecycle, not a fitted screenshot color filter.
export function validGameDisplay(display){
 if(!display||!['abcd','efwg','high','low'].every(key=>Array.isArray(display[key])&&display[key].length===4&&display[key].every(value=>Number.isFinite(value)&&value>=0))||!Number.isFinite(display.saturation)||display.saturation<0)return false;
 const [a,b,c,d]=display.abcd,[e,f,w,gamma]=display.efwg;
 if(f<=0||w<=0||gamma<=0)return false;
 const denominator=w*(a*w+b)+d*f;
 return denominator>0&&(w*(a*w+c*b)+d*e)/denominator-e/f>0;
}
export function installGameDisplay(shader,mapChunk){
 Object.assign(shader.uniforms,{gtaDisplayEnabled:{value:0},gtaFilmicABCD:{value:[.22,.3,.1,.2]},gtaFilmicEFWG:{value:[.01,.3,4,.5]},gtaDisplayHigh:{value:[1,1,1,0]},gtaDisplayLow:{value:[1,1,1,.3]},gtaDisplaySaturation:{value:1}});
 shader.fragmentShader=`uniform float gtaDisplayEnabled,gtaDisplaySaturation;
uniform vec4 gtaFilmicABCD,gtaFilmicEFWG,gtaDisplayHigh,gtaDisplayLow;
vec3 gtaFilmic(vec3 x){
 float a=gtaFilmicABCD.x,b=gtaFilmicABCD.y,c=gtaFilmicABCD.z,d=gtaFilmicABCD.w,e=gtaFilmicEFWG.x,f=gtaFilmicEFWG.y;
 return ((x*(a*x+c*b)+d*e)/(x*(a*x+b)+d*f))-e/f;
}
`+shader.fragmentShader;
 shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>',mapChunk.replace('diffuseColor *= sampledDiffuseColor;',`if(gtaDisplayEnabled>0.5)sampledDiffuseColor.rgb=pow(sRGBTransferOETF(sampledDiffuseColor).rgb,vec3(2.0));
 diffuseColor *= sampledDiffuseColor;`));
 shader.fragmentShader=shader.fragmentShader.replace('#include <tonemapping_fragment>',`#if defined(TONE_MAPPING)
 if(gtaDisplayEnabled>0.5){
  vec3 color=max(gl_FragColor.rgb*toneMappingExposure,vec3(0.0));
  color=clamp(gtaFilmic(color)/max(gtaFilmic(vec3(gtaFilmicEFWG.z)),vec3(0.000001)),0.0,1.0);
  float luminance=dot(color,vec3(.2125,.7154,.0721));
  color=mix(vec3(luminance),color,gtaDisplaySaturation);
  float lowMix=clamp(luminance/max(gtaDisplayLow.w,0.000001),0.0,1.0);
  vec3 correction=mix(gtaDisplayLow.rgb,gtaDisplayHigh.rgb,lowMix);
  float threshold=1.0-gtaDisplayHigh.w;
  float highMix=clamp((luminance-threshold)/max(1.0-threshold,.01),0.0,1.0);
  color=clamp(mix(color*correction,color,highMix),0.0,1.0);
  color=pow(color,vec3(gtaFilmicEFWG.w));
  // GTA's composite writes encoded display values. The viewport's output stage
  // performs sRGB encoding afterwards, so cancel that extra encoding here.
  gl_FragColor.rgb=sRGBTransferEOTF(vec4(color,1.0)).rgb;
 }else{gl_FragColor.rgb=toneMapping(gl_FragColor.rgb);}
#endif`);
}

export function updateGameDisplay(uniforms,display){
 if(!uniforms?.gtaDisplayEnabled)return;
 uniforms.gtaDisplayEnabled.value=display?1:0;
 if(!display)return;
 uniforms.gtaFilmicABCD.value=display.abcd;
 uniforms.gtaFilmicEFWG.value=display.efwg;
 uniforms.gtaDisplayHigh.value=display.high;
 uniforms.gtaDisplayLow.value=display.low;
 uniforms.gtaDisplaySaturation.value=display.saturation;
}
