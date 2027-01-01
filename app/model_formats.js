import {DDSLoader} from 'three/addons/loaders/DDSLoader.js';
import {TGALoader} from 'three/addons/loaders/TGALoader.js';
import * as T from 'three';
import {findLocalModelCompanion} from './preview_companions.js';

const assetUrl=asset=>'/assets/'+asset.id+'/'+encodeURIComponent(asset.name);

export async function loadModelFormat(asset,assets){
 const url='/assets/'+asset.id+'/'+encodeURIComponent(asset.name),extension=asset.name.split('.').pop().toLowerCase(),manager=new T.LoadingManager();let pending=0,waiters=[];manager.addHandler(/\.dds$/i,new DDSLoader(manager));manager.addHandler(/\.tga$/i,new TGALoader(manager));
 const start=manager.itemStart.bind(manager),end=manager.itemEnd.bind(manager);manager.itemStart=path=>{pending++;start(path);};manager.itemEnd=path=>{end(path);pending--;if(!pending){waiters.forEach(resolve=>resolve());waiters=[];}};
 let materialRecord;
 const getHandler=manager.getHandler.bind(manager);
 manager.getHandler=request=>/\.tga$/i.test(request)&&
  /\.png$/i.test(findLocalModelCompanion(assets,materialRecord||asset,request)?.name||'')?null:getHandler(request);
 manager.setURLModifier(request=>{
  if(request.startsWith('data:')||request.startsWith('blob:')||request===url||materialRecord&&request===assetUrl(materialRecord))return request;
  const record=findLocalModelCompanion(assets,materialRecord||asset,request);
  if(!record)throw Error('Missing local texture or companion file: '+request.split(/[\\/]/).at(-1)+'. Import it with the model.');
  return assetUrl(record);
 });
 let model;
 if(extension==='fbx'){const{FBXLoader}=await import('three/addons/loaders/FBXLoader.js');model=await new FBXLoader(manager).loadAsync(url);}
 else if(extension==='dae'){const{ColladaLoader}=await import('three/addons/loaders/ColladaLoader.js');const result=await new ColladaLoader(manager).loadAsync(url);model=result.scene;model.animations=result.animations;}
 else if(extension==='3mf'){
  const {ThreeMFLoader}=await import('three/addons/loaders/3MFLoader.js');
  model=await new ThreeMFLoader(manager).loadAsync(url);
  const toMeters={micron:1e-6,millimeter:.001,centimeter:.01,inch:.0254,foot:.3048,meter:1};
  if(!Object.hasOwn(toMeters,model.userData.unit))throw Error('Unsupported 3MF length unit.');
  model.scale.setScalar(toMeters[model.userData.unit]);
  model.rotation.x=-Math.PI/2;
 }
 else if(['stl','ply'].includes(extension)){const loader=extension==='stl'?new(await import('three/addons/loaders/STLLoader.js')).STLLoader(manager):new(await import('three/addons/loaders/PLYLoader.js')).PLYLoader(manager),geometry=await loader.loadAsync(url);if(!geometry.attributes.normal)geometry.computeVertexNormals();model=new T.Group();model.add(new T.Mesh(geometry,new T.MeshStandardMaterial({color:'#bcc4b6',side:T.DoubleSide,vertexColors:!!geometry.attributes.color})));}
 else if(extension==='obj'){
  const {OBJLoader}=await import('three/addons/loaders/OBJLoader.js');
  const loader=new OBJLoader(manager),response=await fetch(url);
  if(!response.ok)throw Error('Could not read the local OBJ model.');
  const text=await response.text(),mtl=text.match(/^mtllib[ 	]+(.+)$/m)?.[1]?.trim();
  // Some exports declare an MTL that was never included. OBJLoader can still show the mesh.
  materialRecord=mtl?findLocalModelCompanion(assets,asset,mtl):null;
  if(materialRecord){
   const {MTLLoader}=await import('three/addons/loaders/MTLLoader.js');
   const materials=await new MTLLoader(manager).loadAsync(assetUrl(materialRecord));
   materials.preload();
   loader.setMaterials(materials);
  }
  model=loader.parse(text);
 }
 else throw Error('Unsupported local model format');
 if(pending)await new Promise(resolve=>waiters.push(resolve));model.animations||=[];return model;
}
