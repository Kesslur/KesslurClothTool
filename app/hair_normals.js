// Exact nearest-cap normals with a spatial tree, cached for each immutable model packet.
const trees=new WeakMap(),normals=new WeakMap();
function tree(points,depth=0){if(!points.length)return null;const axis=depth%3;points.sort((a,b)=>a.p[axis]-b.p[axis]||a.order-b.order);const mid=points.length>>1;return{point:points[mid],axis,left:tree(points.slice(0,mid),depth+1),right:tree(points.slice(mid+1),depth+1)};}
export function hairNormals(packet,source){
 if(source.component!=='hair'||source.normalsOnly)return null;if(normals.has(source))return normals.get(source);
 if(!trees.has(packet)){const points=[];for(const cap of packet.meshes)if(cap.component==='hair'&&cap.normalsOnly&&cap.normals?.length)for(let i=0;i<cap.positions.length;i+=3)points.push({p:[cap.positions[i],cap.positions[i+1],cap.positions[i+2]],n:[cap.normals[i],cap.normals[i+1],cap.normals[i+2]],order:points.length});trees.set(packet,tree(points));}
 const root=trees.get(packet);if(!root)return null;const result=new Float32Array(source.positions.length);
 for(let i=0;i<source.positions.length;i+=3){const p=[source.positions[i],source.positions[i+1],source.positions[i+2]];let best=Infinity,nearest=null;
  function visit(node){if(!node)return;const point=node.point,d=(p[0]-point.p[0])**2+(p[1]-point.p[1])**2+(p[2]-point.p[2])**2;if(d<best||(d===best&&point.order<nearest.order)){best=d;nearest=point;}const delta=p[node.axis]-point.p[node.axis];visit(delta<0?node.left:node.right);if(delta*delta<=best)visit(delta<0?node.right:node.left);}
  visit(root);const n=nearest.n,length=Math.hypot(...n)||1;result.set(n.map(v=>v/length),i);
 }
 normals.set(source,result);return result;
}
