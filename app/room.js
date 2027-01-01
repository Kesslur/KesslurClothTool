import * as T from 'three';
import {daylightEnvironment} from './daylight_environment.js';
import {validGameDisplay} from './game_display.js';
import {restoreBodySkin} from './skin_matching.js';

let daylightReference;
function localDaylight(){return daylightReference||=(fetch('/api/game-lighting-reference/morning').then(response=>{if(!response.ok)throw Error('Local lighting reference unavailable');return response.json();}));}

export function applyDaylightReference(view,reference){
 if(reference?.display&&!validGameDisplay(reference.display))return false;
 const fields=['sun','naturalUp','naturalDown','directionalAmbient'];
 if(!fields.every(key=>Array.isArray(reference?.[key]?.linearRGB)&&reference[key].linearRGB.length===3&&reference[key].linearRGB.every(v=>Number.isFinite(v)&&v>=0)))return false;
 const peak=Math.max(...reference.sun.linearRGB);if(!peak)return false;
 // Keep GTA's linear color/energy ratios, with one common exposure scale.
 // CodeWalker AmbientLight assigns Down to upward-facing normals (the sky).
 const scale=3/peak;view.key.color.setRGB(...reference.sun.linearRGB.map(v=>v/peak));view.key.intensity=3;
 // Preserve the GTA sample's elevation and aim the sun just off the preview's front axis.
 const direction=reference.sun.directionGTA;
 const front=view.isNative?-1:1;
 if(Array.isArray(direction)&&direction.length===3&&direction.every(Number.isFinite)&&Math.hypot(...direction)>.001){
  const horizontal=Math.hypot(direction[0],direction[1]);
  view.key.position.set(-horizontal*.35,direction[2],front*horizontal*Math.sqrt(1-.35**2)).normalize().multiplyScalar(6);
 }
 view.hemi.color.setRGB(...reference.naturalDown.linearRGB.map(v=>v*scale));view.hemi.groundColor.setRGB(...reference.naturalUp.linearRGB.map(v=>v*scale));view.hemi.intensity=1;
 if(!view.referenceAmbient){view.referenceAmbient=new T.AmbientLight();view.scene.add(view.referenceAmbient);}
 view.referenceAmbient.color.setRGB(...reference.directionalAmbient.linearRGB.map(v=>v*scale));view.referenceAmbient.intensity=1;view.referenceAmbient.visible=true;
 // Native diffuse already contains the Lambert response. Match Three's
 // direct-light exposure once, rather than applying its hemisphere BRDF twice.
 const nativeScale=scale/Math.PI;view.scene.userData.gtaLighting={};view.scene.userData.gtaDisplay=reference.display||null;
 if(reference.display)restoreBodySkin(view);if(Number.isFinite(reference.ambientOcclusion))view.scene.userData.gtaAoStrength=T.MathUtils.clamp(reference.ambientOcclusion,0,1);
 if(Number.isFinite(reference.ambientWrap))view.scene.userData.gtaLighting.LegacyAmbient={wrap:reference.ambientWrap,squared:true,bounce:0};
 if(reference.sky&&view.renderer){const stamp=JSON.stringify([reference.sky,reference.naturalUp,reference.sun.linearRGB]);if(view.daylightReflectionStamp!==stamp){view.daylightReflection?.dispose();view.daylightReflection=daylightEnvironment(view.renderer,reference);view.daylightReflectionStamp=stamp;}if(view.daylightReflection)view.scene.environment=view.daylightReflection.texture;}
 for(const [field,key]of [['naturalUp','NaturalUp'],['naturalDown','NaturalDown'],['artificialUp','ArtificialUp'],['artificialDown','ArtificialDown'],['directionalAmbient','DirectionalAmbient']])view.scene.userData.gtaLighting[key]=(reference[field]?.linearRGB||[0,0,0]).map(v=>v*nativeScale);
 // CLEAR/noon display exposure calibrated with the native-size Legacy 3889
 // cloth reference. This is a fixed inspection condition, not game auto-exposure.
 if(view.renderer)view.renderer.toneMappingExposure=reference.display?6:3.4;
 view.frameDirty=true;return true;
}

// Local lighting and PBR approximations of the original GTA material maps.
export async function loadWardrobe(view,data){
 if(data.format!=='clothroom-room/1')throw Error('Unsupported room file');
 const environment=new T.Group();if(data.coordinateSystem!=='wardrobe-world'){environment.rotation.x=-Math.PI/2;
 environment.quaternion.premultiply(new T.Quaternion().setFromAxisAngle(new T.Vector3(0,1,0),-Math.PI/2));}
 const origin=new T.Vector3().fromArray(data.origin),textures=new Map();
 const texture=async(id,colour=false)=>{if(!id)return null;const key=id+String(colour);if(!textures.has(key))textures.set(key,(async()=>{const map=await new T.TextureLoader().loadAsync(data.textures?.[id]||id);map.colorSpace=colour?T.SRGBColorSpace:T.NoColorSpace;map.flipY=false;map.wrapS=map.wrapT=T.RepeatWrapping;map.anisotropy=Math.min(16,view.renderer.capabilities.getMaxAnisotropy());return map;})());return textures.get(key);};
 const jobs=[...new Map(data.objects.flatMap(o=>o.meshes.flatMap(m=>[[m.image,true],[m.normalMap,false],[m.roughnessMap,false]])).filter(([id])=>id).map(job=>[JSON.stringify(job),job])).values()];let next=0;await Promise.all(Array.from({length:6},async()=>{while(next<jobs.length){const [id,colour]=jobs[next++];await texture(id,colour);}}));
 for(const object of data.objects){
  if(object.name==='v_ilev_mm_doorw.ydr')continue;
  const group=new T.Group();group.name=object.name;group.position.fromArray(object.position).sub(origin);group.quaternion.fromArray(object.rotation).invert();group.scale.fromArray(object.scale);
  for(const source of object.meshes){
   const geometry=new T.BufferGeometry();geometry.setAttribute('position',new T.Float32BufferAttribute(source.positions,3));
   if(source.normals?.length)geometry.setAttribute('normal',new T.Float32BufferAttribute(source.normals,3));else geometry.computeVertexNormals();
   if(source.uvs?.length)geometry.setAttribute('uv',new T.Float32BufferAttribute(source.uvs,2));geometry.setIndex(ArrayBuffer.isView(source.indices)?new T.BufferAttribute(source.indices.slice(),1):source.indices);
   if(source.vertexLight?.length){const colours=[];for(let i=0;i<source.vertexLight.length;i+=4){const light=.62+Math.min(1,source.vertexLight[i+1]/180)*.38;colours.push(light,light,light);}geometry.setAttribute('color',new T.Float32BufferAttribute(colours,3));}
   const name=(source.diffuseName||'').toLowerCase(),fabric=/cloth|carpet|rug|dress|suit|shirt|robe|towel/.test(name),metal=/metal|iron|rail|lamp/.test(name),wood=/wood|door|floor/.test(name);
   const material=new T.MeshStandardMaterial({color:source.image?'#ffffff':'#c3b8a2',roughness:fabric?.95:metal?.34:wood?.57:.68,metalness:metal?.45:0,side:T.DoubleSide,vertexColors:!!source.vertexLight?.length,envMapIntensity:fabric?.18:.55});
   material.map=await texture(source.image,true);material.normalMap=await texture(source.normalMap);material.roughnessMap=await texture(source.roughnessMap);material.normalScale.set(fabric?.22:.45,fabric?-.22:-.45);material.alphaTest=.35;
   const mesh=new T.Mesh(geometry,material);mesh.name=source.name;mesh.receiveShadow=true;mesh.castShadow=!/shadow|deca|refl/.test(object.name);group.add(mesh);
  }
  environment.add(group);
 }
 if(view.environment){view.scene.remove(view.environment);view.dispose(view.environment);}
 view.environment=environment;view.scene.add(environment);environment.updateMatrixWorld(true);view.floor.visible=view.podium.visible=view.ring.visible=false;view.scene.fog=null;view.gameLights=data.lights||[];view.roomName=data.name;view.roomBounds=data.roomBounds;view.roomGeometryStats=data.geometryStats;
 if(!view.roomLights){
  const lights=new T.Group();const spot=new T.SpotLight(0xffe5c1,14,7,1.05,.7,2);spot.position.set(-.65,2.65,-.35);spot.target.position.set(0,.25,.15);spot.castShadow=true;spot.shadow.mapSize.set(1024,1024);spot.shadow.bias=-.0002;spot.shadow.normalBias=.009;spot.shadow.radius=3;spot.shadow.camera.near=.1;lights.add(spot,spot.target);
  const front=new T.PointLight(0xfff1df,5.2,5,2);front.position.set(-.35,1.8,-1.55);lights.add(front);
  const bounce=new T.PointLight(0xd5b292,2.5,4,2);bounce.position.set(.5,.6,.5);lights.add(bounce);view.roomLights=lights;view.scene.add(lights);
  const reflections=new T.Scene();reflections.background=new T.Color('#796b59');const shell=new T.Mesh(new T.BoxGeometry(8,5,8),new T.MeshBasicMaterial({color:'#8c8070',side:T.BackSide}));reflections.add(shell);
  for(const [position,scale,colour]of[[[0,2.3,0],[3,1,2],'#fff0d5'],[[-3,1,-1],[1,3,2],'#d7e4ea'],[[1,1,-3],[3,2,1],'#f2e4cf']]){const panel=new T.Mesh(new T.BoxGeometry(...scale),new T.MeshBasicMaterial({color:colour}));panel.position.fromArray(position);reflections.add(panel);}
  const generator=new T.PMREMGenerator(view.renderer);view.roomReflection=generator.fromScene(reflections,.025,.1,20);generator.dispose();view.dispose(reflections);
 }
 setRoomLighting(view,view.lightingMode||'warm');
}

export function setRoomLighting(view,mode='warm'){
 view.lightingMode=mode;
 const daylight=mode==='daylight';
 if(daylight&&!view.daylightReference&&!view.daylightUnavailable){
  view.daylightPending||=localDaylight().then(reference=>{if(reference)view.daylightReference=reference;else view.daylightUnavailable=true;})
   .catch(()=>{view.daylightUnavailable=true;})
   .finally(()=>{view.daylightPending=null;if(view.lightingMode==='daylight')setRoomLighting(view,'daylight');});
  return;
 }
 view.frameDirty=true;const warm=mode==='warm';const wardrobeVisible=view.environment?.visible===true;view.element.classList.toggle('warm-lighting',warm);view.scene.userData.gtaArtificialAmbient=warm?.8:0;
 view.key.castShadow=view.environment?.visible===false;view.hemi.color.set(warm?0xfff3e4:0xffffff);view.hemi.groundColor.set(warm?0x8a8179:0x929ca7);view.key.color.set(warm?0xfff2e0:0xffffff);view.rim.color.set(warm?0xe0ebff:0xffffff);view.hemi.intensity=warm?.95:1.5;view.key.intensity=warm?.85:2.25;view.rim.intensity=warm?1.15:1.3;view.key.position.set(-2,3.5,-3);view.rim.position.set(1.2,2.4,1.25);
 if(warm&&view.scene.background===view.studioBackdrop){
  const front=view.isNative?-1:1;
  view.hemi.intensity=1.8;
  view.key.intensity=2.25;
  view.key.position.set(-1.2,2.4,3.5*front);
  view.rim.intensity=.75;
  view.rim.position.set(2,2.3,-2*front);
 }
 if(view.roomLights)view.roomLights.visible=warm&&wardrobeVisible;
 if(view.referenceAmbient)view.referenceAmbient.visible=false;delete view.scene.userData.gtaLighting;delete view.scene.userData.gtaDisplay;
 view.scene.environment=(warm&&wardrobeVisible?view.roomReflection?.texture:null)||view.ensureStudioEnvironment().texture;view.scene.environmentIntensity=warm?.5:.45;view.renderer.toneMappingExposure=warm?1.02:1;if(daylight){view.hemi.color.set(0xc9ddff);view.hemi.groundColor.set(0x756c5c);view.hemi.intensity=.85;view.key.color.set(0xfff5e6);view.key.intensity=3;view.key.position.set(-1.8,2.9,view.isNative?-5:5);view.rim.intensity=.25;view.key.castShadow=view.environment?.visible===false;view.scene.environmentIntensity=.25;view.renderer.toneMappingExposure=1;}
 if(daylight&&view.daylightReference)applyDaylightReference(view,view.daylightReference);
}

export function createStudioBackdrop(){
 const canvas=document.createElement('canvas');
 canvas.width=canvas.height=256;
 const context=canvas.getContext('2d');
 const gradient=context.createRadialGradient(128,120,12,128,125,174);
 gradient.addColorStop(0,'#78848f');
 gradient.addColorStop(.58,'#53606d');
 gradient.addColorStop(1,'#303945');
 context.fillStyle=gradient;
 context.fillRect(0,0,256,256);
 const texture=new T.CanvasTexture(canvas);
 texture.colorSpace=T.SRGBColorSpace;
 return texture;
}
