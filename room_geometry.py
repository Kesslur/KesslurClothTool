"""Keep only Michael's wardrobe, baking and clipping its shared MLO shells."""
import copy
import numpy as np

BOUNDS = np.array([[-1.80, -.12, -3.78], [1.80, 3.62, 1.72]])

def rotation(quaternion):
 x,y,z,w=np.asarray(quaternion,dtype=float)/np.linalg.norm(quaternion)
 return np.array([[1-2*y*y-2*z*z,2*x*y-2*z*w,2*x*z+2*y*w],[2*x*y+2*z*w,1-2*x*x-2*z*z,2*y*z-2*x*w],[2*x*z-2*y*w,2*y*z+2*x*w,1-2*x*x-2*y*y]])

def world_mesh(mesh,obj,origin):
 result=copy.deepcopy(mesh);rot=rotation(obj['rotation']).T;scale=np.asarray(obj['scale'])
 p=np.asarray(mesh['positions']).reshape(-1,3)*scale
 p=p@rot.T+np.asarray(obj['position'])-origin;result['positions']=p[:,[1,2,0]].reshape(-1).tolist()
 if mesh.get('tangents'):
  t=np.asarray(mesh['tangents']).reshape(-1,4);t[:,:3]=(t[:,:3]*scale)@rot.T;t[:,:3]=t[:,[1,2,0]];t[:,:3]/=np.maximum(np.linalg.norm(t[:,:3],axis=1,keepdims=True),1e-12);result['tangents']=t.reshape(-1).tolist()
 if mesh.get('normals'):
  n=np.asarray(mesh['normals']).reshape(-1,3)/scale;n=n@rot.T;n=n[:,[1,2,0]];n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-12);result['normals']=n.reshape(-1).tolist()
 return result

def clip_mesh(mesh):
 p=np.asarray(mesh['positions']).reshape(-1,3)
 if np.any(p.max(axis=0)<BOUNDS[0])or np.any(p.min(axis=0)>BOUNDS[1]):return None
 if np.all(p.min(axis=0)>=BOUNDS[0])and np.all(p.max(axis=0)<=BOUNDS[1]):return mesh
 fields=[('positions',3)]+[(name,width)for name,width in [('normals',3),('uvs',2),('uvs1',2),('uvs2',2),('tangents',4),('gtaColour0',4),('gtaColour1',4),('vertexLight',4)]if mesh.get(name)]
 values=np.concatenate([np.asarray(mesh[name]).reshape(-1,width)for name,width in fields],axis=1)
 output=[];indices=[];lookup={}
 for triangle in np.asarray(mesh['indices']).reshape(-1,3):
  polygon=[values[i].copy()for i in triangle]
  for axis in range(3):
   for side in range(2):
    if not polygon:break
    boundary=BOUNDS[side,axis];sign=1 if side==0 else -1;clipped=[];previous=polygon[-1];pd=sign*(previous[axis]-boundary)
    for current in polygon:
     cd=sign*(current[axis]-boundary)
     if (pd>=-1e-8)!=(cd>=-1e-8):
      t=pd/(pd-cd);point=previous+(current-previous)*t;point[axis]=boundary;clipped.append(point)
     if cd>=-1e-8:clipped.append(current)
     previous=current;pd=cd
    polygon=clipped
  for i in range(1,len(polygon)-1):
   tri=[polygon[0],polygon[i],polygon[i+1]]
   if np.linalg.norm(np.cross(tri[1][:3]-tri[0][:3],tri[2][:3]-tri[0][:3]))<1e-10:continue
   for point in tri:
    key=tuple(np.round(point,8))
    if key not in lookup:lookup[key]=len(output);output.append(point)
    indices.append(lookup[key])
 if not indices:return None
 result=copy.deepcopy(mesh);result['indices']=indices;array=np.asarray(output);start=0
 for name,width in fields:
  column=array[:,start:start+width]
  if name=='normals':column=column/np.maximum(np.linalg.norm(column,axis=1,keepdims=True),1e-12)
  result[name]=column.reshape(-1).tolist();start+=width
 return result

def backing(data):
 template=next((m for o in data['objects']for m in o['meshes']if 'wall1'in m.get('diffuseName','').lower()),None)
 if template and not any(o['name']=='wardrobe_boundary_backing'for o in data['objects']):
  lo,hi=BOUNDS;meshes=[]
  for axis in range(3):
   other=[i for i in range(3)if i!=axis]
   for side in range(2):
    p=[]
    for u,v in [(0,0),(1,0),(1,1),(0,1)]:
     point=lo.copy();point[axis]=(lo,hi)[side][axis];point[other[0]]=(lo,hi)[u][other[0]];point[other[1]]=(lo,hi)[v][other[1]];p.extend(point.tolist())
    normal=[0,0,0];normal[axis]=1 if side==0 else -1
    meshes.append({**template,'name':'wardrobe boundary backing','positions':p,'normals':normal*4,'uvs':[0,0,1,0,1,1,0,1],'uvs1':None,'uvs2':None,'tangents':None,'gtaColour0':None,'gtaColour1':None,'vertexLight':None,'indices':[0,1,2,0,2,3]})
  data['objects'].append({'name':'wardrobe_boundary_backing','position':[0,0,0],'rotation':[0,0,0,1],'scale':[1,1,1],'meshes':meshes})
 data['cacheVersion']=17;data['geometryStats']['afterTriangles']=sum(len(m['indices'])//3 for o in data['objects']for m in o['meshes']);data['geometryStats']['enclosed']=True
 return data

def isolate(data):
 if data.get('coordinateSystem')=='wardrobe-world':
  if data.get('cacheVersion')==17:return data
  updated=copy.deepcopy(data)
  for obj in updated['objects']:
   if obj['name']=='wardrobe_closed_door':
    for mesh in obj['meshes']:
     p=np.asarray(mesh['positions']).reshape(-1,3)
     if p[:,0].mean()<0:p[:,0]+=3.21;mesh['positions']=p.reshape(-1).tolist()
  return backing(updated)
 origin=np.asarray(data['origin']);objects=[];door=None;before=0;lights=[]
 for obj in data['objects']:
  rot=rotation(obj['rotation']).T
  for light in obj.get('lights',[]):
   position=(np.asarray(light['position'])*np.asarray(obj['scale']))@rot.T+np.asarray(obj['position'])-origin;position=position[[1,2,0]];direction=np.asarray(light['direction'])@rot.T;direction=direction[[1,2,0]];plane=np.asarray(light.get('cullingPlane',[0,0,0,0])[:3])@rot.T;plane=plane[[1,2,0]]
   if np.all(position>=BOUNDS[0]-.4)and np.all(position<=BOUNDS[1]+.4):lights.append({**light,'position':position.tolist(),'direction':direction.tolist(),'cullingPlane':plane.tolist()+[light.get('cullingPlane',[0,0,0,0])[3]]})
  meshes=[world_mesh(m,obj,origin)for m in obj['meshes']];before+=sum(len(m['indices'])//3 for m in meshes)
  if obj['name']=='v_ilev_mm_doorw.ydr':door=meshes;continue
  meshes=[clipped for mesh in meshes if(clipped:=clip_mesh(mesh))is not None]
  if meshes:objects.append({'name':obj['name'],'position':[0,0,0],'rotation':[0,0,0,1],'scale':[1,1,1],'meshes':meshes})
 if door:
  vertices=np.concatenate([np.asarray(m['positions']).reshape(-1,3)for m in door]);center=(vertices.min(0)+vertices.max(0))/2
  turn=np.array([[0,0,1],[0,1,0],[-1,0,0]])
  for mesh in door:
   p=np.asarray(mesh['positions']).reshape(-1,3);mesh['positions']=((p-center)@turn.T+np.array([1.61,1.15,-1.64])).reshape(-1).tolist()
   if mesh.get('normals'):mesh['normals']=(np.asarray(mesh['normals']).reshape(-1,3)@turn.T).reshape(-1).tolist()
   if mesh.get('tangents'):
    t=np.asarray(mesh['tangents']).reshape(-1,4);t[:,:3]=t[:,:3]@turn.T;mesh['tangents']=t.reshape(-1).tolist()
  objects.append({'name':'wardrobe_closed_door','position':[0,0,0],'rotation':[0,0,0,1],'scale':[1,1,1],'meshes':door})
 used={m.get(key)for obj in objects for m in obj['meshes']for key in ('image','normalMap','roughnessMap')if m.get(key)}
 result={**data,'lights':lights,'objects':objects,'origin':[0,0,0],'sourceOrigin':data['origin'],'coordinateSystem':'wardrobe-world','cacheVersion':8,'roomBounds':BOUNDS.tolist(),'textures':{key:value for key,value in data.get('textures',{}).items()if key in used}}
 result['geometryStats']={'beforeTriangles':before,'afterTriangles':sum(len(m['indices'])//3 for obj in objects for m in obj['meshes']),'closedDoor':bool(door)}
 return backing(result)
