import * as T from 'three';
// Preview-only colour transfer, restricted to skin pixels of the original body.
// Clothing textures and source files remain untouched.
const originals=new WeakMap(),stats=new WeakMap();
function visitBodySkin(room,visit,visibleOnly=false){
 room.character?.traverse(mesh=>{
  if(mesh.isMesh&&['uppr','lowr','feet','hand'].includes(mesh.userData.component))visit(mesh);
 });
 for(const item of room.items.values()){
  if(visibleOnly&&!item.visible)continue;
  item.traverse(mesh=>{
   if(mesh.isMesh&&mesh.material?.userData?.stockGloveSkin)visit(mesh);
  });
 }
}
export function restoreBodySkin(room){
 visitBodySkin(room,mesh=>{const material=mesh.material,original=originals.get(material);if(!original)return;if(material.map!==original.map){material.map=original.map;material.needsUpdate=true;}original.recoloured?.dispose();original.recoloured=null;original.head=null;delete material.userData.skinMatched;delete material.userData.skinTone;});
 room.frameDirty=true;
}
function pixels(texture){const image=texture?.image;if(!image?.width)return null;const canvas=document.createElement('canvas');canvas.width=image.width;canvas.height=image.height;const ctx=canvas.getContext('2d',{willReadFrequently:true});ctx.drawImage(image,0,0);return {canvas,ctx,image:ctx.getImageData(0,0,canvas.width,canvas.height)};}
function weight(r,g,b){const cb=128-.168736*r-.331264*g+.5*b,cr=128+.5*r-.418688*g-.081312*b;return r>38&&r>g*.95&&r>b&&cr>131&&cb<137?1:0;}
function tone(texture,head=false){if(stats.has(texture))return stats.get(texture);const data=pixels(texture);if(!data)return null;const channels=[[],[],[]],{width,height}=data.image,p=data.image.data;const step=Math.max(2,Math.floor(Math.max(width,height)/128));for(let y=head?Math.floor(height*.67):0;y<height;y+=step)for(let x=0;x<(head?width*.72:width);x+=step){const i=(y*width+x)*4;if(weight(p[i],p[i+1],p[i+2])<.7)continue;for(let c=0;c<3;c++)channels[c].push(p[i+c]);}const result=channels[0].length>10?channels.map(v=>v.sort((a,b)=>a-b)[Math.floor(v.length*.5)]):null;stats.set(texture,result);return result;}
export function matchBodySkin(room){
 if(!room.isNative)return;
 if(room.scene?.userData.gtaDisplay){restoreBodySkin(room);return;}
 let head=null;for(const obj of room.items.values())if(obj.visible)obj.traverse(m=>{if(m.isMesh&&m.visible&&m.userData.component==='head'&&m.material.map)head=m.material.map;});
 if(!head)room.character.traverse(m=>{if(m.isMesh&&m.visible&&m.userData.component==='head'&&m.material.map)head=m.material.map;});
 const target=head&&tone(head,true);if(!target)return;
 visitBodySkin(room,mesh=>{const mat=mesh.material;if(!mat.map)return;let original=originals.get(mat);if(!original){original={map:mat.map};originals.set(mat,original);mat.userData.skinOriginalMap=mat.map;}if(original.head===head)return;original.head=head;const base=tone(original.map);if(!base)return;const data=pixels(original.map);if(!data)return;const p=data.image.data,ratio=target.map((v,c)=>T.MathUtils.clamp(v/base[c],.25,2));for(let i=0;i<p.length;i+=4){const w=weight(p[i],p[i+1],p[i+2]);for(let c=0;c<3;c++)p[i+c]=Math.round(p[i+c]*(1-w+w*ratio[c]));}data.ctx.putImageData(data.image,0,0);if(original.recoloured)original.recoloured.dispose();const map=new T.CanvasTexture(data.canvas);map.colorSpace=T.SRGBColorSpace;map.flipY=false;map.wrapS=map.wrapT=T.RepeatWrapping;original.recoloured=map;mat.map=map;mat.userData.skinMatched=true;mat.userData.skinTone=target;mat.needsUpdate=true;},true);room.frameDirty=true;
}
