async()=>{
 const T=await import('three'),r=clothroom.room,renderer=new T.WebGLRenderer(),target=new T.WebGLRenderTarget(32,32),scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.1,10);camera.position.z=2;scene.userData.gtaDisplay={};renderer.toneMapping=T.NoToneMapping;const light=new T.DirectionalLight(0xffffff,3);light.position.set(.3,0,2);scene.add(light);
 const pixels={};
 for(const [name,rgba,mask,clone]of [['red',[255,0,0,64],[1,0,0]],['redHalf',[128,255,255,64],[1,0,0]],['off',[0,255,255,64],[1,0,0]],['blue',[0,0,255,64],[0,0,1]],['gloss',[255,0,0,16],[1,0,0]],['clone',[255,0,0,64],[1,0,0],true]]){
  const canvas=document.createElement('canvas');canvas.width=canvas.height=1;const cx=canvas.getContext('2d'),pixel=cx.createImageData(1,1);pixel.data.set(rgba);cx.putImageData(pixel,0,0);
  const model=await r.nativeModel({format:'clothroom-native/1',skeleton:[],meshes:[{name,shaderName:'normal_spec',component:'jbib',colour:'#000000',roughnessMap:canvas.toDataURL(),specularEncoding:'gta-packed',gameParameters:{specMapIntMask:mask,specularFalloffMult:[128],specularIntensityMult:[1],specularFresnel:[.96]},positions:[-1,-1,0,1,-1,0,1,1,0,-1,1,0],normals:[0,0,1,0,0,1,0,0,1,0,0,1],uvs:[0,0,1,0,1,1,0,1],indices:[0,1,2,0,2,3]}]}),mesh=model.children.find(m=>m.isMesh),material=clone?mesh.material.clone():mesh.material,quad=new T.Mesh(mesh.geometry,material);scene.add(quad);renderer.setRenderTarget(target);renderer.render(scene,camera);const bytes=new Uint8Array(32*32*4);renderer.readRenderTargetPixels(target,0,0,32,32,bytes);pixels[name]=bytes[(16*32+16)*4];quad.removeFromParent();if(clone)material.dispose();r.dispose(model);
 }
 target.dispose();renderer.dispose();const nl=2/Math.hypot(.3,2),nh=Math.sqrt((1+nl)/2),gloss=64/255*128*3,expected=255*3*nl/Math.PI*(gloss+2)/8*Math.pow(nh,gloss)*(.04+.96*Math.pow(1-nh,5));
 if(Math.abs(pixels.red-expected)>1||pixels.red!==pixels.blue||pixels.red!==pixels.clone||pixels.off!==0||Math.abs(pixels.redHalf-pixels.red*Math.pow(128/255,2))>1||pixels.gloss===pixels.red)throw Error('Generic GTA packed specular regression: '+JSON.stringify({pixels,expected}));
 return {pixels,expected,authoredChannelsVerified:true};
}
