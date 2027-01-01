const steps=[['import','Import'],['edit','Try on & edit'],['review','Review'],['export','Export']];

export function createWorkflowGuide(){
 const guide=document.createElement('nav');
 guide.className='workflow-guide';
 guide.setAttribute('aria-label','Clothing workflow');
 guide.innerHTML='<ol>'+steps.map(([key,label],index)=>`<li data-workflow="${key}"><span>${index+1}</span> ${label}</li>`).join('')+'</ol>';
 return guide;
}
