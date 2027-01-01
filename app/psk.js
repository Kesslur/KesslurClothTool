import * as T from 'three';
import {pskFitReference,rememberPskFitSource} from './limb_skeleton.js';

const decoder = new TextDecoder();
const readName = (bytes, offset, size) =>
 decoder.decode(bytes.subarray(offset, offset + size)).split('\0')[0].trim();

function readChunks(buffer) {
 const data = new DataView(buffer);
 const bytes = new Uint8Array(buffer);
 const chunks = new Map();
 for (let offset = 0; offset < buffer.byteLength;) {
  if (buffer.byteLength - offset < 32) throw Error('Truncated PSK chunk header.');
  const name = readName(bytes, offset, 20);
  const size = data.getInt32(offset + 24, true);
  const count = data.getInt32(offset + 28, true);
  offset += 32;
  if (size < 0 || count < 0 || (!size && count) || size * count > buffer.byteLength - offset) {
   throw Error('Invalid PSK chunk: ' + name);
  }
  if (!chunks.size && name !== 'ACTRHEAD') throw Error('This file is not an Unreal PSK mesh.');
  chunks.set(name, {offset, size, count});
  offset += size * count;
 }
 return {data, bytes, chunks};
}

// The extracted PSK stores material slot names, while these authored slots
// reference textures with different names in their Unreal material instances.
const diffuseAliases = {
 swat99_helmet_01: ['swat99_helmet_basecolor'],
 swat99_helmet_equipment: ['t_swat_marksman_headset_v2_b'],
 swat99_body_equipment: ['t_swat99_equipment_b'],
 swat99_pants_01: ['swat_99_pants_blue', 'swat_99_pants_black'],
 swat99_faceshield_inst: ['sk_faceshield_shield_basecolor'],
 swat99_faceshield_glassmaterial: ['sk_faceshield_shield_basecolor'],
 swat99_nvg: ['nvg_albedo'],
 swat99_nvg_headgear: ['headgear_albedo'],
 swat99_arms_01: ['t_swat99_gloves_01_b'],
 swat99_arms_02: ['t_swat99_gloves_b'],
 swat99_arms_03: ['t_swat99_mlo_gloves_b'],
 swat99_arms_04: ['t_swat99_mlo_gloves_heavy_b'],
 swat99_arms_05: ['t_swat99_defender_gloves_b'],
 swat99_shoes_01: ['swat99_boot_lp_boot_basecolor'],
 swat99_shirt_01: ['swat_99_shirt_blue', 'swat_99_shirt_black'],
 swat99_body_equipment_fp: ['t_swat99_equipment_b'],
 swat99_body_patch: ['lspd_patch_blue'],
 swat99_body_patch_blk: ['lspd_patch_black'],
 fras_bk_ir: ['mi_fras_b'],
 lspd_bodycam: ['bodycam_base'],
 lspd_hat: ['tx_police_hat_01a_alb'],
 lspd_hoodie: ['investigator_male_clothes_b'],
 lspd_uniform: ['police_officer_clothing_basecolor'],
 lspd_uniform_alt_short: ['sm_station_janitor_station_janitor_shirt_basecolor'],
 lspd_uniform_belt: ['hq_policeofficer_male_01_dutybelt_d'],
 lspd_uniform_boots: ['hq_policeofficer_male_01_boots_d'],
 lspd_uniform_nametag: ['hq_policeofficer_male_01_badge_d'],
 lspd_uniform_pants: ['hq_policeofficer_male_01_pants_d'],
 lspd_uniform_shirt: ['hq_policeofficer_male_01_body_d'],
 gazed_inst: ['gazed_zombie_gazed_suit_trenchesz_basecolor'],
 gazed_military_inst: ['gazed_suit_gazed_military_suit_trenchesz_basecolor'],
};

const bodycamDiffuseAliases = {
 arms: ['t_arms_d', 't_arm_dif'],
 eye: ['t_eyeball_basecolor'],
 glasses: ['t_glasses_basecolor'],
 glass_a: ['t_glasses_basecolor'],
 headgear: ['m_headgear_d', 't_headgears_d'],
 opa_boot_a: ['t_opa_boot_a_a_dif'],
 opa_vest_a_base: ['t_vest_base_dif'],
 opa_vest_a_pcr: ['t_pcr_dif'],
 opa_vest_a_strap: ['t_strap_dif'],
 opa_vest_a_shoulder: ['t_soulder_dif'],
 opa_vest_a_chest: ['t_chest_dif'],
 opa_vest_a_pocket: ['t_pocket_dif'],
 opa_vest_a_wire: ['t_wire_dif'],
 opa_vest_a_arm: ['t_arm_dif'],
 opa_vest_a_mag: ['t_opa_vestmag_a_dif'],
 helmet_a_m_nightvision_a: ['t_helmet_a_nightvision_lod_00_dif'],
};

function sharedFolders(model, asset) {
 const folders = value => (value.sourcePath || value.resourcePath || '').toLowerCase().split(/[\\/]/).slice(0, -1);
 const a = folders(model), b = folders(asset);
 let count = 0;
 while (count < a.length && a[count] === b[count]) count++;
 return count;
}

export function diffuseAsset(material, model, assets, allowMeshName=false) {
 const stem = material.toLowerCase().replace(/^(?:mi|m|mat)_/, '');
 const candidates = assets.filter(asset => /\.(png|jpe?g|webp)$/i.test(asset.name))
  .map(asset => ({asset, proximity: sharedFolders(model, asset)}))
  .sort((a, b) => b.proximity - a.proximity)
  .map(({asset}) => asset);
 const nameOf = asset => asset.name.replace(/\.[^.]+$/, '').toLowerCase();
 if (stem === 'none' && allowMeshName) {
  // A Zen export can retain the mesh while losing the material reference.
  // Recover only an unambiguous color map named for the mesh.
  const mesh = nameOf(model).replace(/^(?:skm|sk|sm)_/, '');
  const colorMaps = candidates.filter(asset => (asset.resourceName === model.resourceName || sharedFolders(model,asset)>=2) &&
   nameOf(asset).replace(/^t_/, '').replace(/_(\w+?)_\1(?=_)/g,'_$1').replace(/_(?:b|base_?color|albedo|alb|diffuse|d)$/, '') === mesh &&
   /_(?:b|base_?color|albedo|alb|diffuse|d)$/.test(nameOf(asset)));
  if (colorMaps.length === 1) return colorMaps[0];
 }
 const aliases = Object.hasOwn(diffuseAliases, stem) ? diffuseAliases[stem] : [];
 const preferredAliases = stem === 'swat99_pants_01' && /(?:^|_)(?:black|blk)(?:_|\.|$)/i.test(model.name)
  ? [...aliases].reverse() : aliases;
 const matchAlias = scope => {
  for (const alias of preferredAliases) {
   const match = scope.find(asset => nameOf(asset) === alias);
   if (match) return match;
  }
  return null;
 };
 for (const scope of [candidates.filter(asset => asset.resourceName === model.resourceName), candidates]) {
  for (const suffix of ['_b', '_basecolor', '_base_color', '_albedo', '_diffuse', '_dif', '_d', '']) {
   for (const prefix of ['t_', '']) {
    const match = scope.find(asset => nameOf(asset) === prefix + stem + suffix);
    if (match) return match;
   }
  }
  const alias = matchAlias(scope);
  if (alias) return alias;
  // A material instance can reuse a base texture from a differently numbered variant.
  const shared = scope.filter(asset => {
   const name = asset.name.toLowerCase().match(/^(?:t_)?(.+?)_(?:b|base_?color|albedo|diffuse|d)\.[^.]+$/);
   return name?.[1].replace(/\d+/g, '') === stem.replace(/\d+/g, '');
  });
  if (shared.length === 1) return shared[0];
 }
 if (/(?:^|\/)Bodycam\/Content\//i.test(model.sourcePath || '')) {
  // Bodycam's material instances can recolor a shared texture with shader parameters.
  const base = stem.replace(/_(?:color_?[a-z0-9]+|camo[a-z0-9]+)$/, '');
  const names = new Set([`t_${base}_d`, `m_${base}_d`, ...(Object.hasOwn(bodycamDiffuseAliases, base) ? bodycamDiffuseAliases[base] : [])]);
  return candidates.find(asset => /(?:^|\/)Bodycam\/Content\//i.test(asset.sourcePath || '') && names.has(nameOf(asset))) || null;
 }
 return null;
}

function companionMap(diffuse, assets, suffixes) {
 if (!diffuse) return null;
 const stem = diffuse.name.replace(/\.[^.]+$/, '').toLowerCase()
  .replace(/_(?:b|base(?:_?color)?|alb(?:edo)?|diffuse|dif|d|blue|black|blk)$/, '');
 const names = new Set(suffixes.map(suffix => stem + suffix));
 return assets.filter(candidate => candidate.resourceName === diffuse.resourceName &&
  /\.(png|jpe?g|webp)$/i.test(candidate.name) &&
  names.has(candidate.name.replace(/\.[^.]+$/, '').toLowerCase()))
  .sort((a, b) => sharedFolders(diffuse, b) - sharedFolders(diffuse, a))[0] || null;
}

const materialNamesByModel=new WeakMap();

function pskSurfaceTextures(name,asset,assets,overrides,slot,singleMaterial){
 const base=name&&diffuseAsset(name,asset,assets,singleMaterial);
 const originals={
  base,
  normal:companionMap(base,assets,['_n','_normal','_normalmap','_norm','_nor','_nrm']),
  orm:companionMap(base,assets,['_orm','_occlusionroughnessmetallic']),
 };
 return Object.fromEntries(Object.entries(originals).map(([channel,record])=>[
  channel,overrides?.[slot+':'+channel]===null?null:assets.find(entry=>entry.id===overrides?.[slot+':'+channel])||record,
 ]));
}

export async function pskTextureEntries(url,model,assets,overrides){
 let names=materialNamesByModel.get(model);
 if(!names){
  names=(async()=>{
   const response=await fetch(url);
   if(!response.ok)throw Error('Could not read the PSK mesh.');
   const {bytes,chunks}=readChunks(await response.arrayBuffer());
   return pskMaterialNames(bytes,chunks.get('MATT0000'));
  })();
  materialNamesByModel.set(model,names);
  names.catch(()=>materialNamesByModel.delete(model));
 }
 const slots=await names;
 return slots.flatMap((name,slot)=>Object.entries(pskSurfaceTextures(name,model,assets,overrides,slot,slots.length===1))
  .filter(([,record])=>record)
  .map(([channel,record])=>({key:slot+':'+channel,material:name,channel,record})));
}

export async function pskPreviewTexture(url,model,assets,overrides){
 return (await pskTextureEntries(url,model,assets,overrides)).find(entry=>entry.channel==='base')?.record||null;
}

function pskMaterialNames(bytes,materials){
 if(materials?.size!==88)return [];
 return Array.from({length:materials.count},(_,slot)=>readName(bytes,materials.offset+slot*materials.size,64));
}

function pskFitSource(data,bytes,chunks,pointCount){
 const joints=chunks.get('REFSKELT'),influences=chunks.get('RAWWEIGHTS');
 if(joints?.size!==120||influences?.size!==12||!joints.count||joints.count>4096)return null;
 const bones=[],matrices=[],position=new T.Vector3(),rotation=new T.Quaternion(),scale=new T.Vector3(1,1,1);
 for(let i=0;i<joints.count;i++){
  const offset=joints.offset+i*joints.size,parentIndex=data.getInt32(offset+72,true);
  const parent=i===0||parentIndex===-1?null:bones[parentIndex];
  if(i&&parentIndex!==-1&&!parent)return null;
  const values=Array.from({length:7},(_,j)=>data.getFloat32(offset+76+4*j,true));
  if(!values.every(Number.isFinite))return null;
  rotation.fromArray(values).normalize();
  // ActorX stores the child rotations in the opposite convention to the root.
  if(parent)rotation.conjugate();
  const localPosition=position.fromArray(values,4).clone();
  const localRotation=rotation.clone();
  const matrix=new T.Matrix4().compose(localPosition,localRotation,scale);
  if(parent)matrix.premultiply(matrices[parentIndex]);
  const {x,y,z}=position.setFromMatrixPosition(matrix);
  bones.push({name:readName(bytes,offset,64),parent,position:new T.Vector3(x*.01,z*.01,-y*.01),localPosition,localRotation});
  matrices.push(matrix);
 }
 const weights=Array.from({length:pointCount},()=>[]),totals=new Float32Array(pointCount);
 for(let i=0;i<influences.count;i++){
  const offset=influences.offset+i*influences.size;
  const weight=data.getFloat32(offset,true),point=data.getInt32(offset+4,true),bone=data.getInt32(offset+8,true);
  if(!Number.isFinite(weight)||weight<0||!weights[point]||!bones[bone])return null;
  if(!weight)continue;
  weights[point].push({bone,weight});
  totals[point]+=weight;
 }
 return {bones,weights,totals};
}

export function restorePskExportSkin(sourceMesh, exportMesh) {
 const source=pskFitReference(sourceMesh);
 const points=exportMesh.geometry.attributes.pskSourcePoint;
 if(!source||!points||exportMesh.isSkinnedMesh)return null;
 const axis=new T.Quaternion().setFromAxisAngle(new T.Vector3(1,0,0),-Math.PI/2);
 const inverseAxis=axis.clone().invert();
 const bones=source.bones.map(joint=>{
  const bone=new T.Bone();
  bone.name=joint.name;
  bone.position.copy(joint.localPosition).applyQuaternion(axis).multiplyScalar(.01);
  bone.quaternion.copy(axis).multiply(joint.localRotation).multiply(inverseAxis);
  return bone;
 });
 const geometry=exportMesh.geometry.clone();
 const indices=new Uint16Array(points.count*4),weights=new Float32Array(points.count*4);
 const influences=source.weights.map(entries=>entries.length
  ? [...entries].sort((a,b)=>b.weight-a.weight).slice(0,4)
  : [{bone:0,weight:1}]);
 for(let vertex=0;vertex<points.count;vertex++){
  const joints=influences[points.getX(vertex)];
  const total=joints.reduce((sum,joint)=>sum+joint.weight,0);
  joints.forEach((joint,index)=>{
   indices[vertex*4+index]=joint.bone;
   weights[vertex*4+index]=joint.weight/total;
  });
 }
 geometry.deleteAttribute('pskSourcePoint');
 geometry.setAttribute('skinIndex',new T.BufferAttribute(indices,4));
 geometry.setAttribute('skinWeight',new T.BufferAttribute(weights,4));
 const skinned=new T.SkinnedMesh(geometry,exportMesh.material);
 T.Object3D.prototype.copy.call(skinned,exportMesh,false);
 const boneByJoint=new Map(source.bones.map((joint,index)=>[joint,bones[index]]));
 source.bones.forEach((joint,index)=>(boneByJoint.get(joint.parent)||skinned).add(bones[index]));
 exportMesh.parent.add(skinned);
 exportMesh.removeFromParent();
 skinned.updateWorldMatrix(true,true);
 skinned.bind(new T.Skeleton(bones));
 return skinned;
}

export async function loadPsk(url, asset, assets, signal, overrides) {
 const response = await fetch(url, {signal});
 if (!response.ok) throw Error('Could not read the PSK mesh.');
 const {data, bytes, chunks} = readChunks(await response.arrayBuffer());
 const points = chunks.get('PNTS0000');
 const wedges = chunks.get('VTXW0000');
 const faces = chunks.get('FACE3200') || chunks.get('FACE0000');
 const materials = chunks.get('MATT0000');
 const normals = chunks.get('VTXNORMS');
 const wideFaces = chunks.has('FACE3200');
 if (points?.size !== 12 || wedges?.size !== 16 || faces?.size !== (wideFaces ? 18 : 12)
  || !points.count || !wedges.count || !faces.count || (materials?.count && materials.size !== 88)) {
  throw Error('Unsupported or empty Unreal PSK mesh layout.');
 }
 const hasNormals = normals?.size === 12 && normals.count === points.count;
 const positions = new Float32Array(wedges.count * 3);
 const sourcePoints = new Uint32Array(wedges.count);
 const uv = new Float32Array(wedges.count * 2);
 const vertexNormals = hasNormals ? new Float32Array(positions.length) : null;
 const readVector = (offset, scale) => [
  data.getFloat32(offset, true) * scale,
  data.getFloat32(offset + 8, true) * scale,
  -data.getFloat32(offset + 4, true) * scale
 ];
 for (let i = 0; i < wedges.count; i++) {
  const offset = wedges.offset + i * wedges.size;
  const point = points.count > 65536 ? data.getUint32(offset, true) : data.getUint16(offset, true);
  if (point >= points.count) throw Error('PSK wedge references a missing vertex.');
  sourcePoints[i] = point;
  positions.set(readVector(points.offset + point * points.size, .01), i * 3);
  uv[i * 2] = data.getFloat32(offset + 4, true);
  uv[i * 2 + 1] = data.getFloat32(offset + 8, true);
  if (hasNormals) vertexNormals.set(readVector(normals.offset + point * normals.size, 1), i * 3);
 }

 const triangles = Array.from({length: materials?.count || 1}, () => []);
 const indexSize = wideFaces ? 4 : 2;
 for (let i = 0; i < faces.count; i++) {
  const offset = faces.offset + i * faces.size;
  const material = data.getUint8(offset + 3 * indexSize);
  const indices = [2, 1, 0].map(corner => wideFaces
   ? data.getUint32(offset + corner * indexSize, true)
   : data.getUint16(offset + corner * indexSize, true));
  if (!triangles[material] || indices.some(index => index >= wedges.count)) {
   throw Error('PSK face references a missing wedge or material.');
  }
  triangles[material].push(...indices);
 }

 const geometry = new T.BufferGeometry();
 geometry.setAttribute('position', new T.BufferAttribute(positions, 3));
 geometry.setAttribute('uv', new T.BufferAttribute(uv, 2));
 geometry.setAttribute('pskSourcePoint', new T.BufferAttribute(sourcePoints, 1));
 const indices = new (wedges.count > 65536 ? Uint32Array : Uint16Array)(faces.count * 3);
 let start = 0;
 for (const [slot, group] of triangles.entries()) {
  if (!group.length) continue;
  indices.set(group, start);
  geometry.addGroup(start, group.length, slot);
  start += group.length;
 }
 geometry.setIndex(new T.BufferAttribute(indices, 1));
 if (hasNormals) geometry.setAttribute('normal', new T.BufferAttribute(vertexNormals, 3));
 else geometry.computeVertexNormals();

 const names=pskMaterialNames(bytes,materials);
 materialNamesByModel.set(asset,Promise.resolve(names));
 const loader = new T.TextureLoader();
 const surfaces = await Promise.all(triangles.map(async (_, slot) => {
  const name=names[slot]||'';
  const {base:texture,normal,orm:surfaceMap}=pskSurfaceTextures(name,asset,assets,overrides,slot,names.length===1);
  const load = async record => {
   if (!record) return null;
   const image = await loader.loadAsync('/assets/' + record.id + '/' + encodeURIComponent(record.name)).catch(() => null);
   if (image) {
    // PSK stores top-origin UVs, as do GTA drawable texture coordinates.
    image.flipY = false;
    image.wrapS = image.wrapT = T.RepeatWrapping;
   }
   return image;
  };
  const [map, normalMap, orm] = await Promise.all([
   load(texture),
   load(normal),
   load(surfaceMap),
  ]);
  if (map) {
   map.colorSpace = T.SRGBColorSpace;
   map.userData.pskDiffuse = texture.id;
   map.userData.assetURL = '/assets/' + texture.id + '/' + encodeURIComponent(texture.name);
  }
  const glass = /^(?:glass_generic_master|mi_swat99_faceshield_(?:inst|glassmaterial)|mi_oframe_clear)$/i.test(name);
  const bareArms = /^m_player_arms_bare_master$/i.test(name);
  const surface=new T.MeshStandardMaterial({
   name, map, normalMap, color: map ? 0xffffff : bareArms ? 0xb98f74 : glass ? 0xadbfc5 : 0xbcc4b6,
   ...(normalMap ? {normalScale: new T.Vector2(1, -1)} : {}),
   ...(orm ? {roughnessMap: orm, metalnessMap: orm, metalness: 1} : {}),
   ...(glass ? {transparent:true, opacity:map ? 1 : .28, depthWrite:false} : {}),
  });
  surface.userData.pskBaseOverride=!!overrides?.[slot+':base'];
  surface.userData.pskGlass=glass;
  return surface;
 }));
 const model = new T.Group();
 // PSK outfit pieces arrive in character space until the rig is compiled.
 model.userData.pskSource = true;
 const mesh=new T.Mesh(geometry,surfaces);
 const fitSource=pskFitSource(data,bytes,chunks,points.count);
 if(fitSource)rememberPskFitSource(mesh,fitSource);
 model.add(mesh);
 return model;
}
