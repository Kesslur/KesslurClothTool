import {gameMaterial} from './game_material.js';
import * as T from 'three';

// Local, procedural reflection lighting. No HDR downloads or accounts are needed.
export function studioEnvironment(renderer){
 const scene=new T.Scene();scene.background=new T.Color('#b7c2ce');
 const room=new T.Mesh(new T.BoxGeometry(12,10,12),new T.MeshBasicMaterial({color:'#738498',side:T.BackSide}));scene.add(room);
 for(const [position,scale,intensity]of [[[-3,3,0],[1,5,5],5],[[3,1,0],[1,4,4],3],[[0,4,-2],[5,1,4],4],[[0,1,4],[4,3,1],2]]){const panel=new T.Mesh(new T.BoxGeometry(...scale),new T.MeshBasicMaterial({color:new T.Color().setScalar(intensity)}));panel.position.fromArray(position);scene.add(panel);}
 const generator=new T.PMREMGenerator(renderer),target=generator.fromScene(scene,.08);generator.dispose();scene.traverse(m=>{m.geometry?.dispose();m.material?.dispose();});return target;
}

export function surfaceSettings(material,source){
 const shader=(source.shaderName||'').toLowerCase(),hair=['hair','berd','teef'].includes(source.component)&&shader.startsWith('ped_hair_'),glass=/glass|see.?through/.test(shader);
 material.userData.stockGloveSkin=source.component==='uppr'&&/^cr_glove_body_skin_/i.test(source.diffuseName||'');
 const lens=source.component==='p_eyes'&&(glass||source.alphaSemantic==='opacity'&&source.alphaMode==='blend');
 // Ped decals can have zero vertex alpha even where the diffuse texture is opaque.
 const pedDecal=/^ped_decal(?:_|\.|$)/.test(shader);
 const hardCutout=/^default(?:\.sps)?$/.test(shader)&&(source.gameParameters?.HardAlphaBlend?.[0]??0)>0;
 const cutout=hardCutout||hair||/alpha|cutout|decal|lace/.test(shader)||source.alphaSemantic==='opacity'&&source.alphaMode==='cutout';
 material.userData.native=true;material.userData.shader=shader;material.userData.gtaEmissive=/emissive/.test(shader)&&!/night/.test(shader);material.userData.gtaAmbient=!!source.gtaColour0?.length;material.userData.normalEncoding=source.normalEncoding||null;material.userData.specularEncoding=source.specularEncoding||null;material.userData.gameParameters=source.gameParameters||{};material.userData.gtaOpacity=source.alphaSemantic==='opacity'&&Number.isFinite(source.gameParameters?.AlphaScale?.[0]);material.userData.gtaMaskDecal=/^decal_dirt(?:\.sps)?$/.test(shader);material.userData.gtaVertexOpacity=/decal/.test(shader)&&!pedDecal&&!material.userData.gtaMaskDecal&&!!source.gtaColour0?.length;if(material.normalMap&&source.normalEncoding==='gta-rg'){const strength=Math.max(.001,source.gameParameters?.bumpiness?.[0]??1);material.normalScale.set(strength,-strength);}const fresnel=source.gameParameters?.specularFresnel?.[0];
 material.userData.gtaMetalPreview=!!material.roughnessMap&&source.specularEncoding==='gta-packed'&&
  /^ped(?:[.]sps)?$/.test(shader)&&Number.isFinite(fresnel)&&fresnel<=.8;
 gameMaterial(material);material.userData.hair=hair;
 material.roughness=source.roughness??(hair?.65:glass?.12:/spec|reflect|metal/.test(shader)?.38:.82);
 material.metalness=/metal|chrome|reflect/.test(shader)? .75:0;
 material.envMapIntensity=glass ? 1.4 : material.userData.gtaMetalPreview ? .65 : 1;
 material.transparent=glass||material.userData.gtaMaskDecal||source.alphaSemantic==='opacity'&&source.alphaMode==='blend';material.opacity=material.userData.gtaOpacity?1:glass?(source.opacity??.32):(source.opacity??1);material.depthWrite=!material.transparent;
 if(lens){
  material.opacity=Math.min(material.opacity,.5);
  material.forceSinglePass=true;
  material.envMapIntensity=Math.max(material.envMapIntensity,1.4);
 }
 material.alphaTest=hair||hardCutout?128/255:material.transparent?0:cutout?.32:0;material.alphaToCoverage=cutout&&!material.transparent;
 material.side=T.DoubleSide;if(/decal/.test(shader)){material.polygonOffset=true;material.polygonOffsetFactor=-1;material.polygonOffsetUnits=-1;}
 if(hair){material.transparent=false;material.opacity=1;material.depthWrite=true;if(source.specularEncoding!=='gta-packed')material.roughnessMap=null;material.roughness=.78;material.envMapIntensity=.3;}
 if(['head','uppr'].includes(source.component)&&/^ped(?:_default)?(?:_palette)?$/.test(shader)){material.roughness=.88;if(source.specularEncoding!=='gta-packed')material.roughnessMap=null;material.envMapIntensity=.3;}
 material.userData.originalSurface={transparent:material.transparent,opacity:material.opacity,depthWrite:material.depthWrite,alphaTest:material.alphaTest,roughness:material.roughness};
 return material;
}

export function previewSurface(material,item){
 gameMaterial(material);
 material.userData.previewSurface=item.previewSurface||null;material.userData.roughnessEdited=!!item.roughnessEdited||item.roughness!=null&&item.roughness!==.8;
 const original=material.userData.originalSurface||=(Object.fromEntries(['transparent','opacity','depthWrite','alphaTest','roughness'].map(key=>[key,material[key]])));
 if(original)for(const key of ['transparent','opacity','depthWrite','alphaTest'])material[key]=original[key];
 if(item.previewSurface==='cutout'){material.transparent=false;material.depthWrite=true;material.opacity=1;material.alphaTest=.32;}
 if(item.previewSurface==='glass'){material.transparent=true;material.depthWrite=false;material.opacity=.35;material.alphaTest=.01;}
 if(item.previewSurface==='opaque'){material.transparent=false;material.depthWrite=true;material.opacity=1;material.alphaTest=0;}
 if(item.roughnessEdited||item.roughness!=null&&item.roughness!==.8)material.roughness=item.roughness;
 material.needsUpdate=true;
}
