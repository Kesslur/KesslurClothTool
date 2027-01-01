// Legacy ped direct lighting reconstructed from the local directional and
// ped_alpha shader equations. No game bytecode or shader source is shipped.
export function pedDirectLighting(shader,ambient=false,ped=true){
 shader.fragmentShader='float gtaPedStrength;\nfloat gtaPedGloss;\n'+shader.fragmentShader;
 shader.fragmentShader=shader.fragmentShader.replace('#include <lights_physical_pars_fragment>',`#include <lights_physical_pars_fragment>
void RE_Direct_GtaPed(const in IncidentLight light,const in vec3 position,const in vec3 normal,const in vec3 viewDir,const in vec3 coatNormal,const in PhysicalMaterial material,inout ReflectedLight reflected){
 if(gtaUseAuthoredRoughness<0.5${ped?'':'||gtaDisplayEnabled<0.5'}){RE_Direct_Physical(light,position,normal,viewDir,coatNormal,material,reflected);return;}
 vec3 halfVector=light.direction+viewDir;
 vec3 halfDir=halfVector/max(length(halfVector),0.000001);
 float nl=saturate(dot(normal,light.direction));
 float nv=saturate(dot(normal,viewDir));
 float lh=saturate(dot(light.direction,halfDir));
 float nh=saturate(dot(normal,halfDir));
 float viewFresnel=1.0-gtaSpecFresnel+gtaSpecFresnel*pow(1.0-nv,5.0);
 float halfFresnel=1.0-gtaSpecFresnel+gtaSpecFresnel*pow(1.0-lh,5.0);
 float diffuseEnergy=1.0-gtaPedStrength*viewFresnel;
 // Retain the viewport's common Lambert energy normalization for its lights.
 vec3 energy=light.color*nl*RECIPROCAL_PI;
 reflected.directDiffuse+=energy*material.diffuseColor*diffuseEnergy;
 float highlight=(gtaPedGloss+2.0)*0.125*pow(max(nh,0.000001),gtaPedGloss)*halfFresnel*gtaPedStrength;
 ${ped?`vec3 tint=mix(vec3(1.0),sqrt(clamp(material.diffuseColor,0.0,1.0)),0.75*gtaMetalPreview);
 reflected.directSpecular+=energy*tint*mix(highlight,min(highlight,0.65),gtaMetalPreview);`:'reflected.directSpecular+=energy*highlight;'}
}
#undef RE_Direct
#define RE_Direct RE_Direct_GtaPed`);
 shader.fragmentShader=shader.fragmentShader.replace('float gtaSpecStrength=0.0;',`float gtaSpecStrength=0.0;
 float gtaRawGloss=${ped?'gtaPackedSpec.g*gtaPackedSpec.g':'gtaPackedSpec.a'}*gtaSpecFalloff;
 float gtaGlossOverflow=max(gtaRawGloss-500.0,0.0);
 gtaPedGloss=(gtaRawGloss-gtaGlossOverflow)*3.0+gtaGlossOverflow*558.0;`);
 shader.fragmentShader=shader.fragmentShader.replace('if(gtaUseAuthoredRoughness>0.5)roughnessFactor=', 'gtaPedStrength=clamp(gtaSpecStrength,0.0,1.0);\n if(gtaUseAuthoredRoughness>0.5)roughnessFactor=');
 shader.fragmentShader=shader.fragmentShader.replace('#include <aomap_fragment>',`#if defined(USE_ENVMAP) && defined(ENVMAP_TYPE_CUBE_UV)
 if(gtaDisplayEnabled>0.5&&gtaUseAuthoredRoughness>0.5){
  vec3 gtaReflection=inverseTransformDirection(reflect(-geometryViewDir,normal),viewMatrix);
  float gtaReflectionRoughness=clamp(1.0-gtaPedGloss/1500.0,0.0,1.0);
  vec3 gtaEnvironment=textureCubeUV(envMap,envMapRotation*gtaReflection,gtaReflectionRoughness).rgb*envMapIntensity;
  float gtaViewFresnel=1.0-gtaSpecFresnel+gtaSpecFresnel*pow(1.0-saturate(dot(normal,geometryViewDir)),5.0);
  float gtaReflectionOcclusion=${ambient?'clamp(vGtaAmbientMask.r,0.0,1.0)':'1.0'};
  gtaReflectionOcclusion*=gtaReflectionOcclusion;
  ${ped?'gtaEnvironment*=mix(vec3(1.0),sqrt(clamp(material.diffuseColor,0.0,1.0)),0.75*gtaMetalPreview);':''}
  reflectedLight.indirectSpecular=gtaEnvironment*gtaReflectionOcclusion*gtaPedStrength*gtaViewFresnel*(RECIPROCAL_PI+.681690*clamp(gtaPedGloss*.001776,0.0,1.0));
 }
#endif
#include <aomap_fragment>`);
}
