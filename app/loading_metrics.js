// Local session diagnostics only. No asset names, project data or network reporting.
const groups=new Map(),recent=[];
export function startTiming(name){
 const began=performance.now();let finished=false;
 return(status='ok')=>{if(finished)return;finished=true;const ms=performance.now()-began;let g=groups.get(name);if(!g){if(groups.size>=64)return;groups.set(name,g={count:0,totalMs:0,errors:0,cancelled:0,samples:[]});}g.count++;g.totalMs+=ms;if(status==='error')g.errors++;if(status==='cancelled')g.cancelled++;g.samples.push(ms);if(g.samples.length>64)g.samples.shift();recent.push({name,ms,status});if(recent.length>128)recent.shift();};
}
export async function measure(name,fn){const done=startTiming(name);try{const value=await fn();done();return value;}catch(error){done(error.name==='AbortError'?'cancelled':'error');throw error;}}
export function snapshot(){const summary={};for(const [name,g]of groups){const sorted=[...g.samples].sort((a,b)=>a-b),round=n=>Math.round(n*10)/10;summary[name]={count:g.count,totalMs:round(g.totalMs),medianMs:round(sorted[Math.floor(sorted.length*.5)]),p95Ms:round(sorted[Math.min(sorted.length-1,Math.floor(sorted.length*.95))]),errors:g.errors,cancelled:g.cancelled};}return {summary,recent:recent.map(e=>({...e,ms:Math.round(e.ms*10)/10}))};}
if(typeof window!=='undefined')window.clothroomPerformance=Object.freeze({snapshot});
