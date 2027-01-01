async()=>{
 const T=await import('three'),{installGameDisplay,updateGameDisplay,validGameDisplay}=await import('/app/game_display.js');
 const display={abcd:[.22,.3,.1,.2],efwg:[.01,.3,4,.5],high:[1,1,.98,0],low:[1,1,1,.3],saturation:.9478};
 if(!validGameDisplay(display)||validGameDisplay({...display,efwg:[0,0,0,0]})||validGameDisplay({...display,saturation:NaN}))throw Error('Display parameter validation failed');
 const renderer=new T.WebGLRenderer({antialias:false,preserveDrawingBuffer:true});renderer.setSize(8,8);renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1;
 const shader={uniforms:{inputColor:{value:new T.Vector3()}},fragmentShader:'uniform vec3 inputColor;void main(){gl_FragColor=vec4(inputColor,1.0);\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n}'};installGameDisplay(shader,'');
 const material=new T.ShaderMaterial({uniforms:shader.uniforms,vertexShader:'void main(){gl_Position=vec4(position.xy,0.0,1.0);}',fragmentShader:shader.fragmentShader}),geometry=new T.PlaneGeometry(2,2),scene=new T.Scene();scene.add(new T.Mesh(geometry,material));const camera=new T.Camera(),pixel=new Uint8Array(4),context=renderer.getContext();
 const film=x=>(x*(.22*x+.1*.3)+.2*.01)/(x*(.22*x+.3)+.2*.3)-.01/.3,white=film(4),clamp=x=>Math.min(1,Math.max(0,x));let maximumError=0;
 for(const input of [[0,0,0],[.01,.02,.03],[.1,.3,.8],[1,2,4],[20,8,.5]]){
  material.uniforms.inputColor.value.fromArray(input);updateGameDisplay(material.uniforms,null);renderer.render(scene,camera);updateGameDisplay(material.uniforms,display);renderer.render(scene,camera);context.readPixels(4,4,1,1,context.RGBA,context.UNSIGNED_BYTE,pixel);
  let value=input.map(x=>clamp(film(x)/white)),luminance=value[0]*.2125+value[1]*.7154+value[2]*.0721;value=value.map(x=>luminance+(x-luminance)*display.saturation);
  const low=clamp(luminance/.3),high=clamp((luminance-1)/.01);value=value.map((x,i)=>{const correction=1+((i===2?.98:1)-1)*low;return Math.sqrt(clamp(x*correction*(1-high)+x*high));});
  maximumError=Math.max(maximumError,...value.map((x,i)=>Math.abs(x*255-pixel[i])));
 }
 material.dispose();geometry.dispose();renderer.dispose();if(maximumError>1.1)throw Error('GPU display curve disagrees with scalar reference: '+maximumError);return {maximumChannelError:maximumError,modeTransitions:true};
}
