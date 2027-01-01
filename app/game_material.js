import {MeshStandardMaterial,MeshPhysicalMaterial,Vector3,Vector4,ShaderChunk} from 'three';
import {pedDirectLighting} from './ped_lighting.js';
import {installGameDisplay,updateGameDisplay} from './game_display.js';
import {installPedAmbient,updatePedAmbient} from './ped_ambient.js';
const activeUniforms=new WeakMap(),ambientMix=new WeakMap(),lightingState=new WeakMap(),renderState=new WeakMap();
// GTA Legacy normal maps encode the tangent-space X/Y in R/G. B can carry
// unrelated data; reconstruct Z before applying authored bump strength.
// See CodeWalker Common.hlsli NormalMap and native clothing shader parameters.
export function gameMaterial(material){
 const normal=material.userData.normalEncoding==='gta-rg'&&!!material.normalMap,spec=material.userData.specularEncoding==='gta-packed'&&!!(material.roughnessMap||material.userData.gameParameters?.specMapIntMask),detail=normal&&!!material.gtaDetailMap,parameters=material.userData.gameParameters||{},uv=!!(parameters.globalAnimUV0||parameters.globalAnimUV1);const secondary=!!material.gtaSecondaryMap;const ambient=!!material.userData.gtaAmbient;const emissive=!!material.userData.gtaEmissive,opacity=!!material.userData.gtaOpacity,vertexOpacity=!!material.userData.gtaVertexOpacity,maskDecal=!!material.userData.gtaMaskDecal;if(!maskDecal&&!opacity&&!vertexOpacity&&!normal&&!spec&&!uv&&!secondary&&!ambient&&!emissive&&!material.userData.native)return;
 const pedSpec=spec&&/^(?:ped|ped_alpha)(?:\.sps)?$/i.test(material.userData.shader||'');
 const gtaDirect=pedSpec||spec&&/^normal_spec(?:\.sps)?$/i.test(material.userData.shader||'');
 const pedAmbient=ambient&&/^(?:ped|ped_default|ped_alpha)(?:\.sps)?$/i.test(material.userData.shader||'');
 material.userData.gtaShaderInstalled=true;
 material.onBeforeCompile=shader=>{
  shader.uniforms.gtaSkinPass={value:0};shader.fragmentShader='uniform float gtaSkinPass;\n'+shader.fragmentShader;
  if(maskDecal){
   shader.uniforms.gtaMaskAlphaScale={value:Math.max(0,parameters.AlphaScale?.[0]??1)};shader.uniforms.gtaTextureAlphaMask={value:new Vector4(...(parameters.DirtDecalMask||parameters.TextureAlphaMask||[0,0,0,0]))};
   shader.fragmentShader='uniform vec4 gtaTextureAlphaMask;\nuniform float gtaMaskAlphaScale;\n'+shader.fragmentShader;
   shader.fragmentShader=shader.fragmentShader.replace('#include <alphamap_fragment>',`#include <alphamap_fragment>
vec4 gtaMaskSample=vec4(1.0);
#ifdef USE_MAP
 gtaMaskSample=sampledDiffuseColor;
#endif
diffuseColor.a=opacity*clamp(clamp(dot(gtaTextureAlphaMask,gtaMaskSample),0.0,1.0)*gtaMaskAlphaScale,0.0,1.0);
diffuseColor.rgb=vec3(0.0);`);
  }

  if((opacity&&!maskDecal)||vertexOpacity){
   shader.uniforms.gtaAlphaScale={value:opacity?Math.max(0,parameters.AlphaScale[0]):1};
   shader.fragmentShader='uniform float gtaAlphaScale;\n'+shader.fragmentShader;
   if(vertexOpacity){shader.vertexShader='attribute float gtaVertexOpacity;\nvarying float vGtaVertexOpacity;\n'+shader.vertexShader;shader.vertexShader=shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nvGtaVertexOpacity=gtaVertexOpacity;');shader.fragmentShader='varying float vGtaVertexOpacity;\n'+shader.fragmentShader;}
   shader.fragmentShader=shader.fragmentShader.replace('#include <alphamap_fragment>','#include <alphamap_fragment>\ndiffuseColor.a=clamp(diffuseColor.a*gtaAlphaScale'+(vertexOpacity?'*vGtaVertexOpacity':'')+',0.0,1.0);');
  }

  if(emissive)shader.fragmentShader=shader.fragmentShader.replace('#include <emissivemap_fragment>','#include <emissivemap_fragment>\ntotalEmissiveRadiance+=diffuseColor.rgb;');
  if(ambient){const reference=lightingState.get(material);shader.uniforms.gtaUseLighting={value:reference?1:0};for(const key of ['NaturalUp','NaturalDown','ArtificialUp','ArtificialDown','DirectionalAmbient'])shader.uniforms['gta'+key]={value:new Vector3(...(reference?.[key]||[0,0,0]))};shader.uniforms.gtaArtificialAmbient={value:ambientMix.get(material)||0};shader.vertexShader='attribute vec2 gtaAmbientMask;\nvarying vec2 vGtaAmbientMask;\n'+shader.vertexShader;shader.vertexShader=shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nvGtaAmbientMask=gtaAmbientMask;');shader.fragmentShader='uniform float gtaArtificialAmbient;\nuniform float gtaUseLighting;\nuniform vec3 gtaNaturalUp,gtaNaturalDown,gtaArtificialUp,gtaArtificialDown,gtaDirectionalAmbient;\nvarying vec2 vGtaAmbientMask;\n'+shader.fragmentShader;shader.fragmentShader=shader.fragmentShader.replace('#include <lights_fragment_end>',`#include <lights_fragment_end>
if(gtaUseLighting>0.5){
 vec3 gtaWorldNormal=inverseTransformDirection(normal,viewMatrix);
 float gtaHemisphere=clamp(gtaWorldNormal.y*0.5+0.5,0.0,1.0);
 vec3 gtaNatural=mix(gtaNaturalUp,gtaNaturalDown,gtaHemisphere)*clamp(vGtaAmbientMask.r,0.0,1.0);
 vec3 gtaArtificial=mix(gtaArtificialUp,gtaArtificialDown,gtaHemisphere)*clamp(vGtaAmbientMask.g,0.0,1.0);
 reflectedLight.indirectDiffuse=diffuseColor.rgb*(gtaDirectionalAmbient+gtaNatural+gtaArtificial);
}else{
 reflectedLight.indirectDiffuse*=mix(clamp(vGtaAmbientMask.r,0.0,1.0),clamp(vGtaAmbientMask.g,0.0,1.0),gtaArtificialAmbient);
}`);}

  if(secondary){shader.uniforms.gtaSecondaryMap={value:material.gtaSecondaryMap};shader.vertexShader='attribute vec2 gtaSecondaryUv;\nvarying vec2 vGtaSecondaryUv;\n'+shader.vertexShader;shader.vertexShader=shader.vertexShader.replace('#include <uv_vertex>','#include <uv_vertex>\nvGtaSecondaryUv=gtaSecondaryUv;');shader.fragmentShader='uniform sampler2D gtaSecondaryMap;\nvarying vec2 vGtaSecondaryUv;\n'+shader.fragmentShader;
   const map=ShaderChunk.map_fragment.replace('diffuseColor *= sampledDiffuseColor;', 'vec4 gtaLayer=texture2D(gtaSecondaryMap,vGtaSecondaryUv);\nsampledDiffuseColor=mix(sampledDiffuseColor,gtaLayer,gtaLayer.a);\ndiffuseColor *= sampledDiffuseColor;');shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>',map+'\n#ifndef USE_MAP\nvec4 gtaLayerOnly=texture2D(gtaSecondaryMap,vGtaSecondaryUv);\ndiffuseColor=mix(diffuseColor,gtaLayerOnly,gtaLayerOnly.a);\n#endif');
  }

  if(uv){shader.uniforms.gtaUvRow0={value:new Vector3(...(parameters.globalAnimUV0||[1,0,0]).slice(0,3))};shader.uniforms.gtaUvRow1={value:new Vector3(...(parameters.globalAnimUV1||[0,1,0]).slice(0,3))};
   shader.vertexShader='uniform vec3 gtaUvRow0;\nuniform vec3 gtaUvRow1;\nvec2 gtaAuthoredUv(vec2 value){vec3 p=vec3(value,1.0);return vec2(dot(gtaUvRow0,p),dot(gtaUvRow1,p));}\n'+shader.vertexShader;
   const chunk=ShaderChunk.uv_vertex.replace(/vec3\( (MAP_UV|NORMALMAP_UV|ROUGHNESSMAP_UV), 1 \)/g,'vec3( gtaAuthoredUv($1), 1 )');shader.vertexShader=shader.vertexShader.replace('#include <uv_vertex>',chunk);
  }
  if(normal)shader.fragmentShader=shader.fragmentShader.replace('#include <normal_fragment_maps>',`#ifdef USE_NORMALMAP_OBJECTSPACE
 normal = texture2D(normalMap, vNormalMapUv).xyz * 2.0 - 1.0;
 #ifdef FLIP_SIDED
 normal = -normal;
 #endif
 #ifdef DOUBLE_SIDED
 normal *= faceDirection;
 #endif
 normal = normalize(normalMatrix * normal);
#elif defined(USE_NORMALMAP_TANGENTSPACE)
 vec2 gtaNormalSample = texture2D(normalMap, vNormalMapUv).rg;
 ${detail?`vec2 gtaDetailUv=vNormalMapUv*gtaDetailSettings.zw;
 vec2 gtaFine=(texture2D(gtaDetailMap,gtaDetailUv).rg-.5)+(texture2D(gtaDetailMap,gtaDetailUv*3.17).rg-.5);
 float gtaDetailMask=1.0;
 #ifdef USE_ROUGHNESSMAP
 gtaDetailMask=texture2D(roughnessMap,vRoughnessMapUv).a;
 #endif
 gtaNormalSample+=gtaFine*gtaDetailSettings.y*gtaDetailMask;`:''}
 vec2 gtaNormalXY = gtaNormalSample*2.0-1.0;
 vec3 mapN = vec3(gtaNormalXY * normalScale, sqrt(abs(1.0-dot(gtaNormalXY,gtaNormalXY))));
 normal = normalize(tbn * mapN);
#elif defined(USE_BUMPMAP)
 normal = perturbNormalArb(-vViewPosition,normal,dHdxy_fwd(),faceDirection);
#endif`);
  if(detail){shader.uniforms.gtaDetailMap={value:material.gtaDetailMap};shader.uniforms.gtaDetailSettings={value:new Vector4(...(parameters.detailSettings||[0,0,1,1]))};shader.fragmentShader='uniform sampler2D gtaDetailMap;\nuniform vec4 gtaDetailSettings;\n'+shader.fragmentShader;}
  if(spec){
   // Legacy ped shaders store the complement of normal-incidence reflectance.
   // Preserve that authored value instead of forcing Three's dielectric 0.04.
   if(gtaDirect){shader.uniforms.gtaSpecFresnel={value:Math.min(1,Math.max(0,parameters.specularFresnel?.[0]??0.96))};shader.fragmentShader='uniform float gtaSpecFresnel;\n'+shader.fragmentShader;}
   if(pedSpec){
    shader.uniforms.gtaMetalPreview={value:material.userData.gtaMetalPreview?1:0};
    shader.fragmentShader='uniform float gtaMetalPreview;\n'+shader.fragmentShader;
   }
   shader.uniforms.gtaSpecMask={value:new Vector3(...(parameters.specMapIntMask||[0,0,0]).slice(0,3))};shader.uniforms.gtaSpecIntensity={value:Math.max(0,parameters.specularIntensityMult?.[0]??0)};shader.uniforms.gtaSpecFalloff={value:Math.max(0,parameters.specularFalloffMult?.[0]??0)};shader.uniforms.gtaUseAuthoredRoughness={value:material.userData.roughnessEdited?0:1};
   shader.fragmentShader='uniform vec3 gtaSpecMask;\nuniform float gtaSpecIntensity;\nuniform float gtaSpecFalloff;\nuniform float gtaUseAuthoredRoughness;\n'+shader.fragmentShader;
   shader.fragmentShader=shader.fragmentShader.replace('#include <roughnessmap_fragment>',`float roughnessFactor=roughness;vec4 gtaPackedSpec=vec4(0.1);
#ifdef USE_ROUGHNESSMAP
 gtaPackedSpec=texture2D(roughnessMap,vRoughnessMapUv);
#endif
 float gtaSpecStrength=0.0;
 gtaSpecStrength=clamp(${pedSpec?'gtaPackedSpec.r*gtaPackedSpec.r':'dot(vec3(gtaPackedSpec.rg*gtaPackedSpec.rg,gtaPackedSpec.b),gtaSpecMask)'}*gtaSpecIntensity,0.0,100.0);
 if(gtaUseAuthoredRoughness>0.5)roughnessFactor=clamp(pow(2.0/(max(${pedSpec?'gtaPackedSpec.g*gtaPackedSpec.g':'gtaPackedSpec.a'}*gtaSpecFalloff,1.0)+2.0),0.25),0.04,1.0);`);
   shader.fragmentShader=shader.fragmentShader.replace('#include <lights_physical_fragment>','#include <lights_physical_fragment>\n'+(pedSpec?'material.specularColor=vec3(1.0-gtaSpecFresnel)*gtaSpecStrength;material.specularColor*=mix(vec3(1.0),sqrt(clamp(diffuseColor.rgb,0.0,1.0)),0.75*gtaMetalPreview);':'material.specularColor*=gtaSpecStrength;')+'\nmaterial.specularF90*=clamp(gtaSpecStrength,0.0,1.0);');
  }
  if(gtaDirect)pedDirectLighting(shader,ambient,pedSpec);
  if(pedAmbient)installPedAmbient(shader);
  shader.fragmentShader=shader.fragmentShader.replace('#include <tonemapping_fragment>',`if(gtaSkinPass>0.5){
   ${pedSpec?'float gtaSkinMask=step(.8125,gtaPackedSpec.b)*step(gtaPackedSpec.b,.9375);gl_FragColor=vec4(totalDiffuse*gtaSkinMask,gtaSkinMask);':'gl_FragColor=vec4(0.0);'}
   if(gtaSkinPass>1.5)gl_FragColor=vec4(reflectedLight.indirectDiffuse,1.0);
  }
  #include <tonemapping_fragment>`);
  installGameDisplay(shader,ShaderChunk.map_fragment);
  const state=renderState.get(material);updateGameDisplay(shader.uniforms,state?.gtaDisplay);updatePedAmbient(shader.uniforms,state?.gtaLighting?.LegacyAmbient);shader.uniforms.gtaSkinPass.value=state?.gtaSkinPass||0;
  activeUniforms.set(material,shader.uniforms);
 };
 material.onBeforeRender=(renderer,scene)=>{renderState.set(material,scene?.userData);const mix=scene?.userData.gtaArtificialAmbient??0,reference=scene?.userData.gtaLighting;ambientMix.set(material,mix);lightingState.set(material,reference);const uniforms=activeUniforms.get(material);if(uniforms?.gtaSkinPass)uniforms.gtaSkinPass.value=scene?.userData.gtaSkinPass||0;updateGameDisplay(uniforms,scene?.userData.gtaDisplay);updatePedAmbient(uniforms,reference?.LegacyAmbient);if(uniforms?.gtaUseLighting){uniforms.gtaUseLighting.value=reference?1:0;if(reference)for(const key of ['NaturalUp','NaturalDown','ArtificialUp','ArtificialDown','DirectionalAmbient'])uniforms['gta'+key].value.fromArray(reference[key]||[0,0,0]);}if(uniforms?.gtaArtificialAmbient)uniforms.gtaArtificialAmbient.value=mix;if(uniforms?.gtaUseAuthoredRoughness)uniforms.gtaUseAuthoredRoughness.value=material.userData.roughnessEdited?0:1;};
 material.customProgramCacheKey=()=> 'gta-material-v17:'+Number(normal)+Number(spec)+Number(pedSpec)+Number(gtaDirect)+Number(pedAmbient)+Number(detail)+Number(uv)+Number(secondary)+Number(ambient)+Number(emissive)+Number(opacity)+Number(vertexOpacity)+Number(maskDecal);

}

export class NativeStandardMaterial extends MeshStandardMaterial {copy(source){super.copy(source);this.gtaDetailMap=source.gtaDetailMap||null;this.gtaSecondaryMap=source.gtaSecondaryMap||null;gameMaterial(this);return this;}}
export class NativePhysicalMaterial extends MeshPhysicalMaterial {copy(source){super.copy(source);this.gtaDetailMap=source.gtaDetailMap||null;this.gtaSecondaryMap=source.gtaSecondaryMap||null;gameMaterial(this);return this;}}
