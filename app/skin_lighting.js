import * as T from 'three';
import {installGameDisplay,updateGameDisplay} from './game_display.js';

// Selective screen-space diffusion: the packed ped material ID marks skin.
// Fabric, decals, props and transparent cutouts retain their original lighting.
export function installSkinRenderer(view){
 const renderer=view.renderer,render=renderer.render.bind(renderer),dispose=renderer.dispose.bind(renderer);
 let busy=false,targets=null,quad=null,scene=null,material=null;
 const proxies=new WeakMap(),owned=new Set(),size=new T.Vector2(),viewport=new T.Vector4(),scissor=new T.Vector4();
 function proxy(source){
  let value=proxies.get(source);if(value){const recompile=!!value.map!==!!source.map||value.transparent!==source.transparent||value.side!==source.side||!!value.alphaTest!==!!source.alphaTest;value.map=source.map;value.alphaTest=source.alphaTest;value.transparent=source.transparent;value.depthWrite=source.depthWrite;value.side=source.side;if(recompile)value.needsUpdate=true;return value;}
  value=new T.MeshBasicMaterial({color:0,opacity:0,transparent:source.transparent,side:source.side,depthWrite:source.depthWrite,alphaTest:source.alphaTest,map:source.map});
  proxies.set(source,value);owned.add(value);source.addEventListener('dispose',()=>{value.dispose();owned.delete(value);});return value;
 }
 function prepare(width,height){
  if(targets?.[0].width===width&&targets[0].height===height)return;
  targets?.forEach(target=>target.dispose());
  const options={type:T.HalfFloatType,minFilter:T.LinearFilter,magFilter:T.LinearFilter,depthBuffer:true};
  const full=new T.WebGLRenderTarget(width,height,options);full.depthTexture=new T.DepthTexture(width,height,T.UnsignedIntType);full.samples=Math.min(4,renderer.capabilities.maxSamples);
  const skin=new T.WebGLRenderTarget(width,height,options),ambient=new T.WebGLRenderTarget(width,height,options);targets=[full,skin,ambient];
  if(material)return;
  const shader={uniforms:{fullImage:{value:null},skinImage:{value:null},ambientImage:{value:null},depthImage:{value:null},projection:{value:new T.Matrix4()},inverseProjection:{value:new T.Matrix4()},aoStrength:{value:.35},imageSize:{value:new T.Vector2()},cameraPlanes:{value:new T.Vector2()},radius:{value:0},skinStrength:{value:1}},fragmentShader:`
uniform sampler2D fullImage,skinImage,ambientImage,depthImage;
uniform mat4 projection,inverseProjection;
uniform vec2 imageSize,cameraPlanes;
uniform float radius,skinStrength,aoStrength;
varying vec2 vUv;
float viewDepth(vec2 uv){float d=texture2D(depthImage,uv).x;return cameraPlanes.x*cameraPlanes.y/(cameraPlanes.y-d*(cameraPlanes.y-cameraPlanes.x));}
vec3 viewPosition(vec2 uv){vec4 p=inverseProjection*vec4(uv*2.0-1.0,texture2D(depthImage,uv).x*2.0-1.0,1.0);return p.xyz/p.w;}
void main(){
 vec4 full=texture2D(fullImage,vUv),center=texture2D(skinImage,vUv);
 vec3 color=full.rgb;
 if(aoStrength>0.0&&texture2D(depthImage,vUv).x<.999999){
  vec3 p=viewPosition(vUv),normal=normalize(cross(dFdx(p),dFdy(p)));
  if(dot(normal,-p)<0.0)normal=-normal;
  vec3 tangent=normalize(abs(normal.z)<.99?cross(normal,vec3(0.0,0.0,1.0)):cross(normal,vec3(0.0,1.0,0.0)));
  vec3 bitangent=cross(normal,tangent);float obstruction=0.0;
  for(int i=0;i<12;i++){
   float f=(float(i)+.5)/12.0,angle=float(i)*2.399963;
   vec3 offset=tangent*cos(angle)*sqrt(f)+bitangent*sin(angle)*sqrt(f)+normal*sqrt(1.0-f);
   vec3 q=p+offset*(.02+.06*f);
   vec4 clip=projection*vec4(q,1.0);vec2 uv=clip.xy/clip.w*.5+.5;
   float z=viewDepth(clamp(uv,vec2(0.0),vec2(1.0)));
   float inFrame=step(0.0,uv.x)*step(uv.x,1.0)*step(0.0,uv.y)*step(uv.y,1.0)*step(.000001,clip.w);
   float hit=inFrame*step(z,-q.z-.0025)*(1.0-smoothstep(.02,.12,abs(z+p.z)));
   obstruction+=hit;
  }
  float ao=1.0-aoStrength*obstruction/12.0;
  color+=(ao*ao*ao*ao-1.0)*texture2D(ambientImage,vUv).rgb;
 }
 if(center.a>0.5&&skinStrength>0.0){
  float z=viewDepth(vUv);
  vec2 stepSize=vec2(radius/max(z,.01))/imageSize;
  vec3 blur=center.rgb*vec3(.395562,.817392,.930767);
  const vec2 offsets[12]=vec2[12](vec2(-.876243,-.407413),vec2(-.181025,-.384937),vec2(-.214830,.253834),vec2(-.567938,-.773764),vec2(-.841088,.284752),vec2(.250467,-.778650),vec2(.224159,.022911),vec2(.077418,.880984),vec2(-.395173,.870459),vec2(.615414,.657610),vec2(.678332,.170818),vec2(.631573,-.434071));
  const vec3 weights[12]=vec3[12](vec3(.031190,.001062,.000314),vec3(.076741,.027396,.004501),vec3(.087197,.047318,.014327),vec3(.031592,.001097,.000323),vec3(.036265,.001617,.000436),vec3(.041231,.002460,.000572),vec3(.100745,.088725,.046023),vec3(.036511,.001651,.000443),vec3(.031833,.001119,.000328),vec3(.035410,.001505,.000414),vec3(.050569,.005249,.000863),vec3(.045152,.003411,.000688));
  for(int i=0;i<12;i++){
   vec2 uv=clamp(vUv+offsets[i]*stepSize,vec2(0.0),vec2(1.0));
   vec4 sampleColor=texture2D(skinImage,uv);
   float accept=sampleColor.a*step(abs(viewDepth(uv)-z),.025);
   blur+=mix(center.rgb,sampleColor.rgb,accept)*weights[i];
  }
  color+=skinStrength*(blur-center.rgb);
 }
 gl_FragColor=vec4(max(color,vec3(0.0)),full.a);
 #include <tonemapping_fragment>
 #include <colorspace_fragment>
}`};
  installGameDisplay(shader,'');
  material=new T.ShaderMaterial({uniforms:shader.uniforms,vertexShader:'varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position.xy,0.0,1.0);}',fragmentShader:shader.fragmentShader,depthTest:false,depthWrite:false});
  quad=new T.Mesh(new T.PlaneGeometry(2,2),material);quad.frustumCulled=false;scene=new T.Scene();scene.add(quad);
 }
 renderer.render=(world,camera)=>{
  if(busy||renderer.getRenderTarget()||world!==view.scene||!world.userData.gtaDisplay||!view.isNative||world.userData.gtaPostProcessing===false||!renderer.extensions.has('EXT_color_buffer_float'))return render(world,camera);
  busy=true;const changed=[],hidden=[],background=world.background,auto=renderer.autoClear,shadow=renderer.shadowMap.autoUpdate,clear=renderer.getClearColor(new T.Color()),alpha=renderer.getClearAlpha(),scissorTest=renderer.getScissorTest();renderer.getViewport(viewport);renderer.getScissor(scissor);
  try{
   renderer.getDrawingBufferSize(size);prepare(size.x,size.y);
   renderer.autoClear=true;renderer.setScissorTest(false);renderer.setRenderTarget(targets[0]);render(world,camera);
   world.userData.gtaSkinPass=1;world.background=null;renderer.shadowMap.autoUpdate=false;
   world.traverse(object=>{if((object.isLine||object.isPoints||object.isSprite)&&object.visible){object.visible=false;hidden.push(object);}if(!object.isMesh)return;const original=object.material;if(Array.isArray(original)){object.material=original.map(m=>m.userData.gtaShaderInstalled?m:proxy(m));changed.push([object,original]);}else if(!original.userData.gtaShaderInstalled){object.material=proxy(original);changed.push([object,original]);}});
   renderer.setClearColor(0,0);renderer.setRenderTarget(targets[1]);render(world,camera);
   world.userData.gtaSkinPass=2;renderer.setRenderTarget(targets[2]);render(world,camera);
   world.userData.gtaSkinPass=0;for(const [object,original]of changed)object.material=original;changed.length=0;for(const object of hidden)object.visible=true;hidden.length=0;world.background=background;
   material.uniforms.fullImage.value=targets[0].texture;material.uniforms.skinImage.value=targets[1].texture;material.uniforms.ambientImage.value=targets[2].texture;material.uniforms.depthImage.value=targets[0].depthTexture;material.uniforms.imageSize.value.copy(size);material.uniforms.cameraPlanes.value.set(camera.near,camera.far);material.uniforms.projection.value.copy(camera.projectionMatrix);material.uniforms.inverseProjection.value.copy(camera.projectionMatrixInverse);material.uniforms.aoStrength.value=world.userData.gtaAoStrength??.3499;
   material.uniforms.radius.value=.0045*size.y/(2*Math.tan(T.MathUtils.degToRad(camera.fov*.5)));
   material.uniforms.skinStrength.value=world.userData.gtaSkinStrength??1;updateGameDisplay(material.uniforms,world.userData.gtaDisplay);
   renderer.setRenderTarget(null);renderer.setViewport(viewport);renderer.setScissor(scissor);renderer.setScissorTest(scissorTest);render(scene,camera);
  }finally{
   world.userData.gtaSkinPass=0;for(const [object,original]of changed)object.material=original;for(const object of hidden)object.visible=true;world.background=background;renderer.autoClear=auto;renderer.shadowMap.autoUpdate=shadow;renderer.setClearColor(clear,alpha);renderer.setRenderTarget(null);renderer.setViewport(viewport);renderer.setScissor(scissor);renderer.setScissorTest(scissorTest);busy=false;
  }
 };
 renderer.dispose=()=>{targets?.forEach(target=>target.dispose());quad?.geometry.dispose();material?.dispose();for(const value of owned)value.dispose();owned.clear();view.daylightReflection?.dispose();dispose();};
}
