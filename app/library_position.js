export function libraryPosition($,catalog,getProject){
 let renderedProject=null,timer;
 const filters=['slot-filter','gender-filter'];
 const storageKey=id=>'clothroom-library:'+id;
 function restore(){
  const id=getProject().id;
  if(renderedProject===id)return null;
  const first=renderedProject===null;
  renderedProject=id;
  let state;
  try{state=JSON.parse(localStorage.getItem(storageKey(id)));}catch{}
  for(const name of filters){
   const select=$(name);
   if(select&&(state||!first))select.value=[...select.options].some(option=>option.value===state?.[name])?state[name]:'all';
  }
  if(state&&typeof state.search==='string')$('search').value=state.search;
  else if(!first)$('search').value='';
  const anchor=state?.anchor;
  return typeof anchor?.id==='string'&&Number.isFinite(anchor.offset)&&anchor.offset>=0?anchor:null;
 }
 function save(){
  const id=getProject().id;
  if(renderedProject!==id)return;
  const state={anchor:catalog.anchor(),search:$('search').value};
  for(const name of filters)state[name]=$(name)?.value||'all';
  try{localStorage.setItem(storageKey(id),JSON.stringify(state));}catch{}
 }
 function schedule(){
  clearTimeout(timer);
  timer=setTimeout(save,180);
 }
 $('item-list').addEventListener('scroll',schedule,{passive:true});
 document.addEventListener('clothroom-library',schedule);
 window.addEventListener('pagehide',save);
 return {restore};
}
