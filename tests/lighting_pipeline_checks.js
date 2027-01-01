async()=>{
 const T=await import('three'),r=clothroom.room,renderer=r.renderer,world=r.scene;
 renderer.setAnimationLoop(null);r.playing=false;
 const draw=()=>{renderer.render(world,r.camera);renderer.getContext().finish();};
 const sample=()=>{const canvas=document.createElement('canvas');canvas.width=50;canvas.height=25;const context=canvas.getContext('2d');context.drawImage(renderer.domElement,930,500,50,25,0,0,50,25);return context.getImageData(0,0,50,25).data;};
 world.userData.gtaSkinStrength=0;world.userData.gtaAoStrength=0;draw();const fabricBefore=sample();
 world.userData.gtaSkinStrength=1;draw();const fabricAfter=sample();let fabricChange=0;
 for(let i=0;i<fabricBefore.length;i++)fabricChange=Math.max(fabricChange,Math.abs(fabricBefore[i]-fabricAfter[i]));
 if(fabricChange>2)throw Error('Skin diffusion altered the fabric region: '+fabricChange);
 world.userData.gtaAoStrength=.3499;draw();
 const saved=[];world.traverse(object=>{if(object.isMesh)saved.push([object,object.material]);});
 const background=world.background,shadow=renderer.shadowMap.autoUpdate,clear=renderer.getClearColor(new T.Color()),alpha=renderer.getClearAlpha();
 const victim=saved.find(([object])=>object.visible&&object.material.userData.gtaShaderInstalled)?.[0];if(!victim)throw Error('Missing native material fixture');
 const callback=victim.onBeforeRender;let rejected=false;
 victim.onBeforeRender=function(...args){if(world.userData.gtaSkinPass===1)throw Error('Expected auxiliary-pass interruption');return callback.apply(this,args);};
 try{draw();}catch(error){if(!error.message.includes('Expected auxiliary'))throw error;rejected=true;}finally{victim.onBeforeRender=callback;}
 if(!rejected||saved.some(([object,material])=>object.material!==material)||world.background!==background||world.userData.gtaSkinPass!==0||renderer.getRenderTarget()!==null||renderer.shadowMap.autoUpdate!==shadow||!renderer.getClearColor(new T.Color()).equals(clear)||renderer.getClearAlpha()!==alpha)throw Error('Render state was not restored after an interrupted pass');
 draw();const memoryBefore={...renderer.info.memory};
 for(let i=0;i<3;i++){renderer.setSize(960,540,false);draw();renderer.setSize(1920,1080,false);draw();}
 const memoryAfter={...renderer.info.memory};
 if(memoryAfter.textures>memoryBefore.textures||memoryAfter.geometries>memoryBefore.geometries)throw Error('Lighting target resize leaked GPU resources: '+JSON.stringify({memoryBefore,memoryAfter}));
 const start=performance.now();for(let i=0;i<8;i++)draw();const completeMs=(performance.now()-start)/8;
 world.userData.gtaPostProcessing=false;draw();const baseStart=performance.now();for(let i=0;i<8;i++)draw();const baseMs=(performance.now()-baseStart)/8;delete world.userData.gtaPostProcessing;
 world.userData.gtaSkinStrength=1;world.userData.gtaAoStrength=.3499;draw();
 return {fabricMaximumChannelChange:fabricChange,interruptedPassRestored:true,memoryBefore,memoryAfter,completeMs,baseMs,resolution:[1920,1080]};
}
