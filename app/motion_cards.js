const labels={arms:'Arms out',idle:'Idle',walk:'Walk',run:'Run'};

export function updateMotionCard(button,motion,gender,reduced){
 if(!labels[motion])return;
 let image=button.querySelector('img');
 if(!image){
  image=document.createElement('img');
  image.alt='';image.width=48;image.height=60;
  image.addEventListener('error',()=>{image.hidden=true;button.classList.add('motion-text-only');});
  image.addEventListener('load',()=>{image.hidden=false;button.classList.remove('motion-text-only');});
  const label=document.createElement('span');
  label.textContent=labels[motion];
  button.replaceChildren(image,label);
  button.dataset.motionShort={arms:'Pose',idle:'Idle',walk:'Walk',run:'Run'}[motion];
 }
 image.draggable=false;
 const source='/app/media/motions/'+gender+'-'+motion+(reduced?'.png':'.gif');
 if(image.getAttribute('src')!==source)image.src=source;
 button.title=labels[motion]+' · '+gender;
 button.setAttribute('aria-label',labels[motion]);
}

export function setupMotionCards(c){
 const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 function update(){
  const gender=c.getProject().gender==='female'?'female':'male';
  for(const button of document.querySelectorAll('[data-motion]'))updateMotionCard(button,button.dataset.motion,gender,reduced.matches);
 }
 reduced.addEventListener('change',update);document.addEventListener('clothroom-character',update);update();
}
