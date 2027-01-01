import {Vector3,Vector4} from 'three';
export function installPedAmbient(shader){
 shader.uniforms.gtaPedAmbient={value:new Vector4(0,1,0,0)};
 shader.uniforms.gtaAmbientBounceDirection={value:new Vector3()};
 shader.fragmentShader='uniform vec4 gtaPedAmbient;\nuniform vec3 gtaAmbientBounceDirection;\n'+shader.fragmentShader;
 shader.fragmentShader=shader.fragmentShader.replace('float gtaHemisphere=clamp(gtaWorldNormal.y*0.5+0.5,0.0,1.0);',`float gtaHemisphere=clamp(gtaWorldNormal.y*0.5+0.5,0.0,1.0);
 if(gtaPedAmbient.x>0.5)gtaHemisphere=max((gtaWorldNormal.y+gtaPedAmbient.y)/max(1.0+gtaPedAmbient.y,.001),0.0);`);
 shader.fragmentShader=shader.fragmentShader.replace('reflectedLight.indirectDiffuse=diffuseColor.rgb*(gtaDirectionalAmbient+gtaNatural+gtaArtificial);',`if(gtaPedAmbient.x>0.5){
  float naturalMask=clamp(vGtaAmbientMask.r,0.0,1.0);
  if(gtaPedAmbient.w>0.5)naturalMask*=naturalMask;
  gtaNatural=mix(gtaNaturalUp,gtaNaturalDown,gtaHemisphere)*naturalMask;
  float artificialMask=clamp(vGtaAmbientMask.r,0.0,1.0)*(gtaWorldNormal.y*.5+.8);
  gtaArtificial=mix(gtaArtificialUp,gtaArtificialDown,gtaHemisphere)*artificialMask*artificialMask;
  float bounce=clamp(dot(gtaWorldNormal,gtaAmbientBounceDirection),0.0,1.0);
  reflectedLight.indirectDiffuse=diffuseColor.rgb*(gtaDirectionalAmbient*mix(1.0,bounce,gtaPedAmbient.z)*naturalMask+gtaNatural+gtaArtificial);
 }else{reflectedLight.indirectDiffuse=diffuseColor.rgb*(gtaDirectionalAmbient+gtaNatural+gtaArtificial);}`);
}
export function updatePedAmbient(uniforms,settings){
 if(!uniforms?.gtaPedAmbient)return;
 uniforms.gtaPedAmbient.value.set(settings?1:0,settings?.wrap??1,settings?.bounce??0,settings?.squared?1:0);
 uniforms.gtaAmbientBounceDirection.value.fromArray(settings?.direction||[0,-1,0]);
}
