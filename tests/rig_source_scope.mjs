import assert from 'node:assert/strict';
import {inspectionProject} from '../app/preview_companions.js';

const native={id:'current',name:'jbib_001_u.ydd',resourceName:'compiled'};
const source={id:'original',name:'Source.glb'};
const item={id:'coat',model:native.id,nativeSource:native.id,sourceName:native.name,sourceResource:native.resourceName,
 rigSource:{model:source.id,meshEdits:[Array(130000).fill(0)]},rigPskSource:{model:source.id},nativeUndo:{model:source.id}};
const project={id:'wardrobe',format:'clothroom/1',assets:[native,source],items:[item]};
const small=inspectionProject(project,item);
assert.deepEqual(small.assets,[native]);
assert(!small.items[0].rigSource&&!small.items[0].rigPskSource&&!small.items[0].nativeUndo);
assert.equal(item.rigSource.meshEdits[0].length,130000);
const editing=inspectionProject(project,item,{forTool:true});
assert.equal(editing.items[0].rigSource,item.rigSource);
assert.equal(editing.items[0].rigPskSource,item.rigPskSource);
console.log('Read-only inspection excludes original rig geometry. Editing retains it.');
