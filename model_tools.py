"""Skin transfer and surface fitting against locally extracted body variants."""
import copy,math,re,xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
import numpy as np
import native_assets as n
import native_tools as tools
from rig_surface import RigSurface
from rig_panels import continuous_lower_panel
from rig_footwear import footwear_frame, footwear_weights
from rig_source_weights import rebind_source_weights

def nearest(points,reference,count=4):
 reference=np.asarray(reference,dtype=np.float32);points=np.asarray(points,dtype=np.float32);out=[]
 for start in range(0,len(points),128):
  block=points[start:start+128];distance=np.zeros((len(block),len(reference)),dtype=np.float32)
  for axis in range(3):distance+=(block[:,axis,None]-reference[None,:,axis])**2
  k=min(count,len(reference));indices=np.argpartition(distance,k-1,axis=1)[:,:k]
  out.extend([(row.tolist(),distance[i,row].tolist())for i,row in enumerate(indices)])
 return out

BODY_REFERENCES={
 'feet':{'feet'},'lowr':{'lowr'},'head':{'head'},'hair':{'head'},'uppr':{'uppr'},
 'jbib':{'uppr','jbib'},'task':{'uppr','hand'},'hand':{'lowr','uppr'},
}
DEFAULT_BODY_REFERENCE={'uppr','lowr','head'}


def body_meshes(data,component,custom=False,integrated_footwear=False):
 preferred=BODY_REFERENCES.get(component,DEFAULT_BODY_REFERENCE)
 if integrated_footwear:preferred=preferred|{'feet'}
 meshes=data.get('meshes',[])
 selected=[mesh for mesh in meshes if mesh['component'] in preferred]
 return selected or (meshes if custom else [])


def visible_reference_parts(parts,component):
 # Hiding skin to check clipping must not take its joints away from Auto Rig.
 # Restore just the relevant stock reference parts while leaving the viewport
 # selection and any visible body variants intact.
 preferred=BODY_REFERENCES.get(component,DEFAULT_BODY_REFERENCE) & {'uppr','lowr','feet'}
 return {name:option for name,option in parts.items() if option!=-1 or name not in preferred}


def body_vertices(gender,parts,component,ped_data=None,integrated_footwear=False):
 data=ped_data or n.body_character(gender,parts);positions=[];weights=[];joints=[]
 for mesh in body_meshes(data,component,bool(ped_data),integrated_footwear):
  for i in range(len(mesh['positions'])//3):
   positions.append(mesh['positions'][i*3:i*3+3]);weights.append(mesh['weights'][i*4:i*4+4]if mesh.get('weights')else[1,0,0,0]);joints.append(mesh['joints'][i*4:i*4+4]if mesh.get('joints')else[0]*4)
 if not positions:raise ValueError('The chosen body parts have no visible surface. Show a compatible torso, legs or head first.')
 return data,positions,joints,weights


def body_surface(data,component,custom,reference,integrated_footwear=False):
 faces=[]
 start=0
 for mesh in body_meshes(data,component,custom,integrated_footwear):
  count=len(mesh['positions'])//3
  indices=np.asarray(mesh.get('indices',[]),dtype=np.int32)
  if len(indices)%3==0 and len(indices) and indices.min()>=0 and indices.max()<count:
   faces.extend(indices+start)
  start+=count
 return RigSurface(reference,faces) if start==len(reference) and faces else None

def rewrite_rows(geo,rows):n.vertex_data(geo).text='\n'+'\n'.join(' '.join(format(float(v),'.9g')for v in row)for row in rows)+'\n'

LIMB_BONE = re.compile(r'arm|bicep|clavicle|shoulder|elbow|hand|wrist|finger|thumb|thigh|leg|calf|knee|ankle|foot|toe',re.I)
SHORT_SIDE = re.compile(r'(?:^|[_.: ])([LR])(?=[_.: ]|$)',re.I)


def bone_side(name):
 if not LIMB_BONE.search(name):
  return 0
 short=SHORT_SIDE.search(name)
 if short:
  return -1 if short[1].casefold()=='l' else 1
 local=name.rsplit(':',1)[-1].casefold()
 if local.startswith('left') or local.endswith('left'):
  return -1
 if local.startswith('right') or local.endswith('right'):
  return 1
 return 0


def target_bone_mapping(source,targets):
 by_tag={n.integer(bone,'Tag'):i for i,bone in enumerate(targets)}
 by_name={bone.findtext('Name','').casefold():i for i,bone in enumerate(targets)}
 direct=[by_tag.get(bone.get('tag'),by_name.get(bone.get('name','').casefold())) for bone in source]
 # Extra helper joints should follow their anatomical parent if the target lacks them.
 for index,matched in enumerate(direct):
  if matched is not None:
   continue
  cursor=index
  visited=set()
  while 0<=cursor<len(source) and cursor not in visited:
   if direct[cursor] is not None:
    direct[index]=direct[cursor]
    break
   visited.add(cursor)
   cursor=source[cursor].get('parent',-1)
 return [index if index is not None else by_name.get('skel_root',0) for index in direct]


def anatomical_lateral(positions,reference,joint_sides,body_weights):
 """Derive the lateral axis from weighted reference limbs for stock and custom peds."""
 left=(body_weights*(joint_sides<0)).sum(axis=1)
 right=(body_weights*(joint_sides>0)).sum(axis=1)
 left_mask=left>.6
 right_mask=right>.6
 if min(left_mask.sum(),right_mask.sum())<4:
  return None
 left_center=np.mean(reference[left_mask],axis=0)
 right_center=np.mean(reference[right_mask],axis=0)
 axis=right_center-left_center
 separation=np.linalg.norm(axis)
 if separation<.07:
  return None
 axis/=separation
 center=(left_center+right_center)*.5
 lateral=(positions-center)@axis
 return np.clip(lateral/max(.06,separation*.24),-1,1),right-left


def rig_seed_batches(vertices,reference,count,maximum_penalty):
 all_vertices=np.arange(len(vertices))
 all_references=np.arange(len(reference))
 if len(vertices)<512 or len(reference)<128:
  yield all_vertices,all_references
  return
 cells=np.floor(vertices/.085)
 _,cell=np.unique(cells,axis=0,return_inverse=True)
 if cell.max()+1>len(vertices)//5:
  yield all_vertices,all_references
  return
 order=np.argsort(cell,kind='stable')
 changes=np.flatnonzero(np.diff(cell[order]))+1
 for group in np.split(order,changes):
  cloud=vertices[group]
  lower,upper=cloud.min(axis=0),cloud.max(axis=0)
  distance_to_low=reference-lower
  distance_to_high=reference-upper
  minimum=np.maximum(0,np.maximum(-distance_to_low,distance_to_high))
  maximum=np.maximum(np.abs(distance_to_low),np.abs(distance_to_high))
  closest=np.einsum('ij,ij->i',minimum,minimum)
  farthest=np.einsum('ij,ij->i',maximum,maximum)
  # The k-th farthest-corner bound is a valid upper bound for the k-th
  # neighbor of every point in this cell, even with the lateral penalty.
  limit=np.partition(farthest,count-1)[count-1]+maximum_penalty
  yield group,np.flatnonzero(closest<=limit+max(1e-6,float(limit)*2e-6))


def rig_seeds(vertices,reference,joint_map,body_weights,active,side_bias):
 values=np.zeros((len(vertices),len(active)),dtype=np.float32)
 support=np.empty(len(vertices),dtype=np.float32)
 count=min(len(reference),16)
 penalty=np.float32(.10**2)
 maximum_penalty=0
 if side_bias is not None:
  lateral,reference_sides=side_bias
  maximum_penalty=penalty*np.max(np.abs(lateral),initial=0)*np.max(np.abs(reference_sides),initial=0)
 for group,candidates in rig_seed_batches(vertices,reference,count,maximum_penalty):
  nearby=reference[candidates]
  for start in range(0,len(group),128):
   ids=group[start:start+128]
   block=vertices[ids]
   distances=np.zeros((len(block),len(nearby)),dtype=np.float32)
   for axis in range(3):
    distances+=(block[:,axis,None]-nearby[None,:,axis])**2
   support[ids]=distances.min(axis=1)
   ranked=distances
   if side_bias is not None:
    opposing=np.maximum(0,-lateral[ids,None]*reference_sides[candidates])
    ranked=distances+opposing*penalty
   selected=np.argpartition(ranked,count-1,axis=1)[:,:count]
   costs=np.take_along_axis(ranked,selected,axis=1)
   neighbors=candidates[selected]
   contributions=body_weights[neighbors]/(costs[:,:,None]+.012**2)
   np.add.at(values,(ids[:,None,None],joint_map[neighbors]),contributions)
 values/=np.maximum(values.sum(axis=1,keepdims=True),1e-8)
 return values,support


def report_fit_support(diagnostics,support):
 diagnostics['sampleVertices']+=int(len(support))
 diagnostics['farVertices']+=int(np.count_nonzero(support>.13**2))


def authored_fit_support(points,reference,surface,diagnostics):
 vertices=np.unique(np.asarray(points,dtype=np.float32).round(5),axis=0)
 support=surface.closest(vertices)[2] if surface is not None else np.full(len(vertices),np.inf)
 outside=np.flatnonzero(support>.13**2)
 if len(outside):
  distances=nearest(vertices[outside],reference,1)
  support[outside]=[distance[0] for _,distance in distances]
 report_fit_support(diagnostics,support)


def limit_transferred_arm_weights(values,vertices,weld,source_support,reference,joint_map,body_weights,active,bone_names):
 # Keep the target rig's distribution within each limb. The source author
 # supplies the boundary between cloth that follows the sleeve and the torso.
 in_arm=np.array([bone_side(bone_names[bone])!=0 and
                  bool(re.search('arm|elbow|hand|wrist|finger|thumb',bone_names[bone],re.I)) for bone in active])
 if not in_arm.any() or in_arm.all():
  return 0
 authored=np.asarray(source_support,dtype=np.float32)
 valid=np.isfinite(authored)
 counts=np.bincount(weld[valid],minlength=len(vertices))
 totals=np.bincount(weld[valid],authored[valid],minlength=len(vertices))
 cap=np.minimum(1,totals/np.maximum(counts,1)+.025)
 arm=values[:,in_arm].sum(axis=1)
 affected=np.flatnonzero((counts>0)&(arm>cap+.001))
 if not len(affected):
  return 0
 torso=values[:,~in_arm].sum(axis=1)
 # When all nearby body samples belonged to an arm, sample the torso alone.
 unsupported=affected[torso[affected]<.02]
 if len(unsupported):
  trunk_weights=np.where(in_arm[joint_map],0,body_weights)
  sums=trunk_weights.sum(axis=1)
  samples=sums>.25
  if not samples.any():
   return 0
  weights,_=rig_seeds(vertices[unsupported],reference[samples],joint_map[samples],
                      trunk_weights[samples]/sums[samples,None],active,None)
  values[np.ix_(unsupported,~in_arm)]=weights[:,~in_arm]
  torso[unsupported]=weights[:,~in_arm].sum(axis=1)
 values[np.ix_(affected,in_arm)]*=(cap[affected]/arm[affected])[:,None]
 values[np.ix_(affected,~in_arm)]*=((1-cap[affected])/np.maximum(torso[affected],1e-8))[:,None]
 return int(len(affected))


def transferred_weights(positions,indices,reference,joints,weights,to_target,bone_count,vest_spine=(),
                        bone_names=(),diagnostics=None,surface=None,protect_panels=False,continuous_panel=None,
                        arm_support=None):
 """Share weights across split seams and smooth the transfer along mesh edges."""
 vertices,weld=np.unique(np.asarray(positions,dtype=np.float32).round(5),axis=0,return_inverse=True)
 body_weights=np.asarray(weights,dtype=np.float32)
 reference=np.asarray(reference,dtype=np.float32)
 joint_map=np.asarray(to_target)[np.asarray(joints,dtype=int)]
 active=np.unique(joint_map[body_weights>0])
 if not active.size:return [[(0,1)]]*len(positions)
 triangles=weld[np.asarray(indices,dtype=int)].reshape(-1,3)
 pelvis=next((i for i,bone in enumerate(active) if bone_names and bone_names[bone].casefold()=='skel_pelvis'),None)
 loose_panel=protect_panels and pelvis is not None and (
  continuous_panel if continuous_panel is not None else continuous_lower_panel(vertices,triangles))
 compact=np.zeros(bone_count,dtype=int)
 compact[active]=np.arange(len(active))
 joint_map=compact[joint_map]
 sides=np.asarray([bone_side(bone_names[i]) for i in active]) if bone_names else None
 side_bias=anatomical_lateral(vertices,reference,sides[joint_map],body_weights) if sides is not None and not loose_panel else None
 values,support=rig_seeds(vertices,reference,joint_map,body_weights,active,side_bias)
 if surface is not None:
  face,barycentric,distances,chosen=surface.closest(vertices,side_bias)
  support=np.minimum(support,distances)
  indices_on_surface=np.flatnonzero(chosen<.13**2)
  if len(indices_on_surface):
   on_surface=face[indices_on_surface]
   blend=.90*np.maximum(0,1-chosen[indices_on_surface]/.13**2)
   values[indices_on_surface]*=(1-blend[:,None])
   contribution=body_weights[on_surface]*barycentric[indices_on_surface,:,None]*blend[:,None,None]
   np.add.at(values,(indices_on_surface[:,None,None],joint_map[on_surface]),contribution)
   values/=np.maximum(values.sum(axis=1,keepdims=True),1e-8)
 if diagnostics is not None:
  report_fit_support(diagnostics,support)
 if vest_spine:
  # Keep the lower vest attached to the trunk near the armpit opening.
  # The outer shoulder and separate sleeve panels still follow arm motion.
  spine=np.isin(active,vest_spine)
  trunk=values[:,spine].sum(axis=1)
  region=np.clip((.255-np.abs(vertices[:,0]))/.055,0,1)*np.clip((.38-vertices[:,2])/.075,0,1)
  blend=.85*region**2*(3-2*region)*(trunk>.02)
  values[:,~spine]*=(1-blend[:,None])
  values[:,spine]*=(1+blend*(1-trunk)/np.maximum(trunk,1e-8))[:,None]

 edges=np.unique(np.concatenate((triangles[:,[0,1]],triangles[:,[1,2]],triangles[:,[2,0]],
                                 triangles[:,[1,0]],triangles[:,[2,1]],triangles[:,[0,2]])),axis=0)
 source,target=edges[edges[:,0]!=edges[:,1]].T
 # A steep weight gradient over a short edge produces visible spikes.
 # Couple nearby vertices more strongly while still following mesh topology.
 lengths=np.linalg.norm(vertices[source]-vertices[target],axis=1)
 coupling=(1/np.maximum(lengths,.003)).astype(np.float32)
 connected,starts=np.unique(source,return_index=True)
 if connected.size:
  totals=np.add.reduceat(coupling,starts)[:,None]
  # Keep strong local matches while allowing loose cloth to borrow support
  # from the connected garment. A fully unconstrained average washes out elbows.
  seed_share=(.10+.48*np.exp(-support[connected]/.065**2))[:,None]
  seeds=values[connected]*seed_share
  output=values.copy()
  # Bound the temporary edge-by-bone arrays independently of mesh density.
  edges_per_batch=max(4096,1_000_000//len(active))
  batches=[]
  begin=0
  while begin<len(connected):
   end=max(begin+1,np.searchsorted(starts,starts[begin]+edges_per_batch))
   stop=starts[end] if end<len(connected) else len(target)
   edge_slice=slice(starts[begin],stop)
   batches.append((slice(begin,end),target[edge_slice],coupling[edge_slice,None],starts[begin:end]-starts[begin]))
   begin=end
  for _ in range(16):
   for batch,neighbors,factors,offsets in batches:
    anchored=connected[batch]
    averaged=np.add.reduceat(values[neighbors]*factors,offsets,axis=0)/totals[batch]
    output[anchored]=.25*values[anchored]+.75*(seeds[batch]+(1-seed_share[batch])*averaged)
   values,output=output,values
 if side_bias is not None:
  lateral,_=side_bias
  for start in range(0,len(values),4096):
   block=values[start:start+4096]
   opposing=np.maximum(0,-lateral[start:start+len(block),None]*sides)
   block*=(1-.97*opposing)
   block/=np.maximum(block.sum(axis=1,keepdims=True),1e-8)
 if loose_panel:
  # Keep the center of a continuous hem on the pelvis while letting the
  # outer fabric borrow some thigh motion. Opposing knees otherwise pull
  # the same panel apart during a wide stride.
  lateral=np.clip(np.abs(vertices[:,0])/max(.13,np.quantile(np.abs(vertices[:,0]),.95)),0,1)
  support=.68-.33*lateral*lateral*(3-2*lateral)
  values*=(1-support[:,None])
  values[:,pelvis]+=support
  if diagnostics is not None:diagnostics['continuousLowerPanel']=True
 if arm_support is not None and bone_names:
  protected=limit_transferred_arm_weights(values,vertices,weld,arm_support,reference,joint_map,body_weights,active,bone_names)
  if protected and diagnostics is not None:
   diagnostics['protectedTopVertices']=diagnostics.get('protectedTopVertices',0)+protected
 ranked=[]
 for start in range(0,len(values),4096):
  block=values[start:start+4096]
  strongest=np.argsort(-block,axis=1,kind='stable')[:,:4]
  ranked.extend([[(int(active[j]),float(value[j])) for j in best] for value,best in zip(block,strongest)])
 return [ranked[i] for i in weld]


def match_section_weights(batch,transfers):
 """Keep welded boundaries consistent when sections had to be solved separately."""
 batch=[entry for entry in batch if entry[1]]
 if len(batch)<2:
  return
 points=np.concatenate([np.asarray(positions,dtype=np.float32) for _,positions,_ in batch]).round(5)
 _,weld=np.unique(points,axis=0,return_inverse=True)
 seen=np.zeros(int(weld.max())+1,dtype=bool)
 shared=np.zeros_like(seen)
 sections=np.split(weld,np.cumsum([len(positions) for _,positions,_ in batch[:-1]]))
 for section in sections:
  shared[section[seen[section]]]=True
  seen[section]=True
 seams={}
 for (key,_,_),section in zip(batch,sections):
  for vertex in np.flatnonzero(shared[section]):
   seams.setdefault(section[vertex],{}).setdefault(key,[]).append(int(vertex))
 for members in seams.values():
  combined={}
  for key,vertices in members.items():
   row=transfers[key][vertices[0]]
   total=sum(weight for _,weight in row)
   for joint,weight in row:
    combined[joint]=combined.get(joint,0)+weight/max(total,1e-8)
  merged=sorted(combined.items(),key=lambda entry:(-entry[1],entry[0]))[:4]
  total=sum(weight for _,weight in merged)
  normalized=[(joint,weight/total) for joint,weight in merged if weight>0] if total else [(0,1)]
  for key,vertices in members.items():
   for vertex in vertices:
    transfers[key][vertex]=normalized


def merged_lower_panel(batch):
 points=[]
 indices=[]
 for _,positions,triangles in batch:
  indices.extend(len(points)+index for index in triangles)
  points.extend(positions)
 return continuous_lower_panel(np.asarray(points),np.asarray(indices).reshape(-1,3))


def rig_or_fit(source,output,body,item,project,ped_data=None,skeleton_xml=None):
 tree=ET.parse(source);gender=item.get('gender')or project.get('gender','male');parts=project.get('bodyParts',{}).get(gender,{})
 operation=body['action'];component=item.get('component','jbib')
 integrated_footwear=operation=='auto-rig' and component=='lowr' and body.get('integratedFootwear') is True
 if operation=='auto-rig' and ped_data is None:
  parts=visible_reference_parts(parts,component)
  if integrated_footwear:parts={key:option for key,option in parts.items() if key!='feet'}
 data,reference,joints,weights=body_vertices(gender,parts,component,ped_data,integrated_footwear);template=next((n.DEFAULTS/gender).glob('mp_*_freemode_01.yft.xml'));skeleton=copy.deepcopy(skeleton_xml)if skeleton_xml is not None else ET.parse(template).getroot().find('Drawable/Skeleton');target_bones=skeleton.findall('Bones/Item');target_tags={n.integer(b,'Tag'):i for i,b in enumerate(target_bones)};to_target=target_bone_mapping(data['skeleton'],target_bones);changes={tuple(c['source']):c for c in body.get('weights',[])};count=0
 seed=None
 if operation=='seed-rig':
  seed=next((i for i,bone in enumerate(target_bones) if bone.findtext('Name')==body.get('bone')),None)
  if seed is None:raise ValueError('Choose a bone from the target character skeleton')
 geometry=list(tools.geometries(tree))
 stock_cuts={}
 stock_grids={}
 fit_body_meshes=[]
 rigid_armor=item.get('rigProfile')=='psk-armor'
 if operation=='fit-body' and ped_data is None and component in ('jbib','lowr','task'):
  try:
   profiles=reference_profiles(gender,component,n.DEFAULTS.parent)
  except (OSError,ValueError,ET.ParseError):
   profiles=[]
  if len(profiles)>=2:
   body_components={'lowr'} if component=='lowr' else {'uppr','jbib'}
   fit_body_meshes=[mesh for mesh in data['meshes'] if mesh['component'] in body_components]
   for drawable_index in sorted({key[0] for key,_ in geometry}):
    sections=[(key,geo) for key,geo in geometry if key[0]==drawable_index]
    highest=sections[0][0][1]
    points=[]
    for key,geo in sections:
     if key[1]!=highest:continue
     rows,offsets=tools.geometry_rows(geo)
     at=offsets['Position']
     points.extend(row[at:at+3] for row in rows)
    stock_cuts[drawable_index]=matching_cuts(profiles,np.asarray(points),component)
 transfers={}
 diagnostics={'sampleVertices':0,'farVertices':0}
 authored_vertices=0
 footwear_vertices=0
 if operation=='auto-rig':
  bone_names=[bone.findtext('Name','') for bone in target_bones]
  footwear=footwear_frame(skeleton) if (component=='feet' and not project.get('ped') and
                                        not project.get('customPed') and ped_data is None and skeleton_xml is None) else None
  surface=body_surface(data,component,bool(ped_data),reference,integrated_footwear)
  vest_spine=tuple(i for i,bone in enumerate(target_bones) if bone.findtext('Name','').startswith(('SKEL_Spine','SKEL_Pelvis'))) if item.get('component')=='task' and ped_data is None else ()
  batches={}
  for key,geo in geometry:
   rows,offsets=tools.geometry_rows(geo)
   at=offsets['Position']
   points=[row[at:at+3] for row in rows]
   indices=list(map(int,geo.findtext('IndexBuffer/Data','').split()))
   batches.setdefault(key[:2],[]).append((key,points,indices))
  for batch in batches.values():
   if footwear:
    points=[point for _,section,_ in batch for point in section]
    if points:
     solved=footwear_weights(points,footwear)
     start=0
     for key,section,_ in batch:
      end=start+len(section)
      transfers[key]=solved[start:end]
      start=end
     footwear_vertices+=len(solved)
     authored_fit_support(points,reference,surface,diagnostics)
    continue
   imported=body.get('authoredSkin') or []
   direct=[]
   if imported and all(key[:3]==(0,'DrawableModelsHigh',0) and key[3]<len(imported) for key,_,_ in batch):
    direct=[rebind_source_weights(imported[key[3]],len(points),bone_names) for key,points,_ in batch]
   # Use compatible authored weights only when every section of the drawable
   # is mapped. Mixing two rigs at a material seam can open the garment.
   authored={}
   if direct and all(direct):
    used={joint for section in direct for row in section for joint,_ in row if bone_names[joint]!='SKEL_ROOT'}
    if len(used)>=2:
     authored={key:rows for (key,_,_),rows in zip(batch,direct)}
   if authored:
    authored_vertices+=sum(map(len,authored.values()))
    transfers.update(authored)
    authored_fit_support([point for _,points,_ in batch for point in points],reference,surface,diagnostics)
    continue
   # Join material sections at matching vertices within each drawable LOD.
   # Very large LODs retain bounded working memory by rigging each section.
   split=len(batch)>1 and sum(len(points) for _,points,_ in batch)>160000
   protect_panels=component=='lowr' and not ped_data and body.get('protectLoosePanels',False)
   continuous_panel=merged_lower_panel(batch) if split and protect_panels else None
   groups=[[row] for row in batch] if split else [batch]
   arm_hints=body.get('authoredArmSupport') if component in ('jbib','uppr') and not ped_data else None
   for group in groups:
    points=[];indices=[];spans=[]
    arm_support=[] if arm_hints else None
    for key,part,triangles in group:
     start=len(points)
     points.extend(part);indices.extend(start+index for index in triangles)
     spans.append((key,start,len(points)))
     if arm_support is not None:
      hints=arm_hints[key[3]] if key[:3]==(0,'DrawableModelsHigh',0) and key[3]<len(arm_hints) else None
      if (not isinstance(hints,list) or len(hints)!=len(part) or
          any(value is not None and (type(value) not in (int,float) or not 0<=value<=1) for value in hints)):
       hints=[None]*len(part)
      arm_support.extend(hints)
    if not points:continue
    transferred=transferred_weights(points,indices,reference,joints,weights,to_target,len(target_bones),
                                   vest_spine,bone_names,diagnostics,surface,protect_panels,continuous_panel,arm_support)
    for key,start,end in spans:transfers[key]=transferred[start:end]
   if split:
    match_section_weights(batch,transfers)
 for di,drawable in enumerate(tree.getroot().findall('Item')):
  if operation in ('auto-rig','paint-weights','seed-rig'):
   old=drawable.find('Skeleton');old_bones=old.findall('Bones/Item')if old is not None else target_bones
   if old is not None:drawable.remove(old)
   drawable.append(copy.deepcopy(skeleton))
  for key,geo in geometry:
   if key[0]!=di:continue
   rows,offsets=tools.geometry_rows(geo);positions=[row[offsets['Position']:offsets['Position']+3]for row in rows]
   if operation=='fit-body':
    matches=nearest(positions,reference,1);clearance=float(body.get('clearance',.008));blend=float(body.get('amount',.5))
    if not 0<=clearance<=.1 or not 0<=blend<=1:raise ValueError('Invalid fit amount or clearance')
    # Preserve garment shape away from the body. Pull only nearby points towards
    # their body surface with an outward clearance; do not collapse loose cloth.
    max_distance=float(body.get('distance',.12))
    cuts=stock_cuts.get(di)
    if cuts and positions:
     stock_deltas,support=stock_fit_depth(np.asarray(positions),cuts,fit_body_meshes,clearance,max_distance,
                                         stock_grids.setdefault(di,{}))
    else:
     stock_deltas=support=None
    if rigid_armor and stock_deltas is not None:
     points=np.asarray(positions)
     # The armor profile already fits the rigid plate and its underlying layer.
     # Add only a small outward correction in the center of the shell.
     shell=np.minimum.reduce([(.13-abs(points[:,0]))/.04,(points[:,2]-.21)/.08,(.49-points[:,2])/.065])
     side=np.sign(points[:,1])
     stock_deltas=side*np.clip(side*np.nan_to_num(stock_deltas),0,.004)*np.clip(shell,0,1)
     support=np.ones(len(points))
    for i,(row,point,(indices,distances))in enumerate(zip(rows,positions,matches)):
     if distances[0]>max_distance**2:continue
     stock_weight=support[i] if support is not None else 0
     nearest_point=reference[indices[0]];delta=[point[j]-nearest_point[j]for j in range(3)];length=math.sqrt(sum(v*v for v in delta))or 1;desired=[nearest_point[j]+delta[j]/length*max(clearance,min(length,.025))for j in range(3)]
     movement=[(desired[j]-point[j])*(1-stock_weight) for j in range(3)]
     if stock_weight:
      movement[1]+=stock_deltas[i]*stock_weight
     at=offsets['Position'];row[at:at+3]=[point[j]+movement[j]*blend for j in range(3)];count+=1
   else:
    # Rebuild just the layout columns that change; retain UVs, colours, normals
    # and tangents byte-for-byte as numeric values.
    old_palette=[int(v)for v in geo.findtext('BoneIDs','').replace(',',' ').split()];labels=[c.tag for c in geo.find('VertexBuffer/Layout')];new_labels=list(labels)
    for label in ('BlendWeights','BlendIndices'):
     if label not in new_labels:new_labels.insert(new_labels.index('Position')+1,label)
    old_rows=rows;rows=[]
    for old_row in old_rows:
     value=[]
     for label in new_labels:
      width=2 if label.startswith('TexCoord')else n.WIDTHS.get(label,4);value+=old_row[offsets[label]:offsets[label]+width]if label in offsets else[0]*width
     rows.append(value)
    layout=geo.find('VertexBuffer/Layout');layout.clear();layout.set('type','GTAV1')
    for label in new_labels:ET.SubElement(layout,label)
    cursor=0;new_offsets={}
    for label in new_labels:new_offsets[label]=cursor;cursor+=2 if label.startswith('TexCoord')else n.WIDTHS.get(label,4)
    bnode=geo.find('BoneIDs')
    if bnode is None:bnode=ET.SubElement(geo,'BoneIDs')
    bnode.text=', '.join(map(str,range(len(target_bones))))
    plan=changes.get(key)
    transferred=transfers.pop(key,None)
    for i,row in enumerate(rows):
     if transferred is not None:
      ranked=transferred[i]
     elif seed is not None:
      ranked=[(seed,1)]
     elif plan:
      if len(plan.get('joints',[]))!=len(rows)*4 or len(plan.get('weights',[]))!=len(rows)*4:raise ValueError('The model changed; reopen the weight editor')
      ranked=[(to_target[int(j)],float(w))for j,w in zip(plan['joints'][i*4:i*4+4],plan['weights'][i*4:i*4+4])if w>0]
     else:
      old_row=old_rows[i];ranked=[]
      if 'BlendIndices'in offsets and 'BlendWeights'in offsets:
       for joint,weight in zip(old_row[offsets['BlendIndices']:offsets['BlendIndices']+4],old_row[offsets['BlendWeights']:offsets['BlendWeights']+4]):
        index=old_palette[int(joint)]if int(joint)<len(old_palette)else int(joint);tag=n.integer(old_bones[index],'Tag')if index<len(old_bones)else 0;ranked.append((target_tags.get(tag,0),weight))
     ranked=[(joint,weight) for joint,weight in ranked if weight>0] or [(0,1)]
     total=sum(weight for _,weight in ranked);ids=[joint for joint,_ in ranked]
     scaled=[weight/total*255 for _,weight in ranked]
     ws=[int(weight) for weight in scaled]
     for index in sorted(range(len(ws)),key=lambda i:scaled[i]-ws[i],reverse=True)[:255-sum(ws)]:ws[index]+=1
     row[new_offsets['BlendIndices']:new_offsets['BlendIndices']+4]=(ids+[0]*4)[:4];row[new_offsets['BlendWeights']:new_offsets['BlendWeights']+4]=(ws+[0]*4)[:4];count+=1
    # The parent model must advertise skinning as well as the geometry layout.
    for model in drawable.findall(key[1]+'/Item'):
     flag=model.find('HasSkin')
     if flag is not None:flag.set('value','1')
   if operation in ('auto-rig','paint-weights','seed-rig') and (skeleton_xml is not None or len(target_bones)>256):
    # Freemode drawables use skeleton indices and a full identity palette.
    # Custom skeletons can still require a compact palette for byte indices.
    used=list(dict.fromkeys(int(row[new_offsets['BlendIndices']+j])for row in rows for j in range(4)if row[new_offsets['BlendWeights']+j]>0));mapping={bone:i for i,bone in enumerate(used)}
    if len(used)>256:raise ValueError('This geometry uses more than 256 weighted bones; split it into smaller body parts before rigging')
    bnode.text=', '.join(map(str,used))
    for row in rows:
     for j in range(4):row[new_offsets['BlendIndices']+j]=mapping.get(int(row[new_offsets['BlendIndices']+j]),0)
   rewrite_rows(geo,rows)
 tree.write(output,encoding='utf-8',xml_declaration=True)
 report={'operation':operation,'vertices':count,'experimental':True,'note':'Check motion on loose cloth, fingers and layered garments before export.'}
 if diagnostics.pop('continuousLowerPanel',False) and not authored_vertices:
  report['continuousLowerPanel']=True
 if authored_vertices:
  report['authoredVertices']=authored_vertices
 if footwear_vertices:
  report['footwearVertices']=footwear_vertices
 if diagnostics.get('protectedTopVertices'):
  report['protectedTopVertices']=diagnostics.pop('protectedTopVertices')
 if operation=='auto-rig' and diagnostics['sampleVertices']:
  report['fitDistance']=diagnostics
 return report

def surface_extents(points, bodies, axis, side):
 """Intersect axis-parallel rays with the body and keep the outer hit."""
 projected=[i for i in range(3) if i!=axis]
 triangles=np.concatenate([np.asarray(mesh['positions']).reshape(-1,3)[np.asarray(mesh['indices']).reshape(-1,3)] for mesh in bodies])
 origin=triangles[:,0]
 edge1=triangles[:,1]-origin
 edge2=triangles[:,2]-origin
 u,v=projected
 det=edge1[:,u]*edge2[:,v]-edge1[:,v]*edge2[:,u]
 if not len(points):return
 projected_triangles=triangles[:,:,projected]
 # Keep the same edge tolerance as the barycentric hit test.
 padding=2e-6*np.ptp(projected_triangles,axis=1)+1e-12
 lower=projected_triangles.min(axis=1)-padding
 upper=projected_triangles.max(axis=1)+padding
 query=points[:,projected]
 good=(np.abs(det)>1e-9)&np.all((upper>=query.min(axis=0))&(lower<=query.max(axis=0)),axis=1)
 origin,edge1,edge2,det=(array[good] for array in (origin,edge1,edge2,det))
 for start in range(0,len(points),64):
  block=points[start:start+64]
  du=block[:,u,None]-origin[:,u]
  dv=block[:,v,None]-origin[:,v]
  a=(du*edge2[:,v]-dv*edge2[:,u])/det
  b=(dv*edge1[:,u]-du*edge1[:,v])/det
  hit=(a>=-1e-6)&(b>=-1e-6)&(a+b<=1.000001)
  depth=side*(origin[:,axis]+a*edge1[:,axis]+b*edge2[:,axis])
  yield from np.max(np.where(hit,depth,-np.inf),axis=1,initial=-np.inf)


def imported_top_clearance(meshes, body_meshes):
 """Give an imported top room over the torso while keeping its layers together."""
 if not body_meshes or sum(len(mesh['indices']) for mesh in meshes)>360000:
  return None
 spacing=.02
 x_axis=np.arange(-.28,.281,spacing)
 z_axis=np.arange(-.20,.661,spacing)
 x,z=np.meshgrid(x_axis,z_axis)
 samples=np.column_stack((x.ravel(),np.zeros(x.size),z.ravel()))
 sides=(1,-1)
 body=np.asarray([list(surface_extents(samples,body_meshes,1,side)) for side in sides]).reshape(2,*x.shape)
 cloth=np.asarray([list(surface_extents(samples,meshes,1,side)) for side in sides]).reshape(2,*x.shape)
 enclosed=np.isfinite(body).all(axis=0)
 mid=(np.where(enclosed,body[0],0)-np.where(enclosed,body[1],0))*.5
 fields=[]
 for index,side in enumerate(sides):
  skin,garment=body[index],cloth[index]
  # A ray through an open collar or placket can see the opposite panel.
  covered=enclosed&np.isfinite(garment)&(garment>side*mid+.012)
  gap=np.where(covered,skin,0)-np.where(covered,garment,0)
  raw=np.where(covered,np.clip(gap+.018,0,.045),0)
  padded=np.pad(raw,1)
  neighbors=[padded[row:row+raw.shape[0],col:col+raw.shape[1]] for row in range(3) for col in range(3)]
  smoothed=sum(value*weight for value,weight in zip(neighbors,(1,2,1,2,4,2,1,2,1)))/16
  fields.append(np.maximum(raw,smoothed)*np.clip((.26-abs(x))/.055,0,1))
 if not any(np.any(field>.001) for field in fields):
  return None
 fitted=[]
 for mesh in meshes:
  points=np.asarray(mesh['positions']).reshape(-1,3).copy()
  grid=(points[:,[0,2]]-[x_axis[0],z_axis[0]])/spacing
  limit=np.array([len(x_axis)-2,len(z_axis)-2])
  cell=np.clip(np.floor(grid).astype(int),0,limit)
  a,b=np.clip(grid-cell,0,1).T
  i,j=cell.T
  def sample(field):
   return (field[j,i]*(1-a)+field[j,i+1]*a)*(1-b)+(field[j+1,i]*(1-a)+field[j+1,i+1]*a)*b
  depth=points[:,1]-sample(mid)
  front=np.clip(depth/.026,0,1)
  back=np.clip(-depth/.026,0,1)
  points[:,1]+=sample(fields[0])*front-sample(fields[1])*back
  fitted.append(points.ravel().tolist())
 return fitted


@lru_cache(maxsize=8)
def stock_fit_references(gender,component,cache_root):
 from stock_assets import fitting_references
 return fitting_references(gender,component)


def stock_envelope(points,references,axis,side):
 hits=np.stack([np.fromiter(surface_extents(points,meshes,axis,side),float) for meshes in references],axis=1)
 counts=np.isfinite(hits).sum(axis=1)
 hits[~np.isfinite(hits)]=np.nan
 hits.sort(axis=1)
 rows=np.arange(len(points))
 middle=(np.maximum(counts,1)-1)//2
 median=(hits[rows,middle]+hits[rows,counts//2])*.5
 return np.where(counts>=2,median,np.nan)


def garment_profile(points,component):
 """Measure coverage and cut in the native freemode rest pose."""
 width,depth,height=np.ptp(points,axis=0)
 z=points[:,2]
 if component=='lowr':
  lower=(z<np.quantile(z,.45))&(z>np.quantile(z,.12))
  lower_points=points[lower]
  if not len(lower_points):lower_points=points
  center_fraction=np.mean(np.abs(lower_points[:,0])<.045)
  return np.array([height,width,depth,np.ptp(lower_points[:,0]),center_fraction])
 shoulder=points[z>np.quantile(z,.62)]
 reach=np.ptp(shoulder[:,0]) if len(shoulder) else width
 return np.array([height,width,depth,reach])


@lru_cache(maxsize=16)
def reference_profiles(gender,component,cache_root):
 meshes=stock_fit_references(gender,component,cache_root)
 return [(garment_profile(np.concatenate([np.asarray(mesh['positions']).reshape(-1,3)
                                          for mesh in sample]),component),sample) for sample in meshes]


def matching_cuts(entries,points,component):
 if len(points)<24:return [sample for _,sample in entries[:5]]
 profile=garment_profile(points,component)
 tolerance=np.array([.16,.22,.16,.22,.13] if component=='lowr' else [.14,.25,.14,.24])
 return [sample for _,sample in sorted(entries,key=lambda entry:np.linalg.norm((entry[0]-profile)/tolerance))[:5]]


def stock_fit_depth(points,cuts,body_meshes,clearance,max_distance,grid):
 """Ease nearby front and rear panels toward the matching wardrobe surface."""
 result=np.zeros(len(points))
 support=np.zeros(len(points))
 if max_distance<=0:return result,support
 spacing=.025
 offsets=np.array([(0,0),(1,0),(0,1),(1,1)])
 for side in (-1,1):
  indices=np.flatnonzero(points[:,1]*side>0)
  if not len(indices):continue
  section=points[indices]
  projected=section[:,[0,2]]/spacing
  cell=np.floor(projected).astype(int)
  fraction=projected-cell
  nodes,inverse=np.unique((cell[:,None,:]+offsets).reshape(-1,2),axis=0,return_inverse=True)
  keys=[tuple(node) for node in nodes]
  cache=grid.setdefault(side,{})
  missing=[key for key in keys if key not in cache]
  if missing:
   samples=np.zeros((len(missing),3))
   samples[:,[0,2]]=np.asarray(missing)*spacing
   cache.update(zip(missing,stock_envelope(samples,cuts,1,side)))
  values=np.asarray([cache[key] for key in keys])[inverse].reshape(-1,4)
  x,z=(fraction**2*(3-2*fraction)).T
  weights=np.column_stack(((1-x)*(1-z),x*(1-z),(1-x)*z,x*z))
  weights*=np.isfinite(values)
  confidence=weights.sum(axis=1)
  surface=(np.nan_to_num(values)*weights).sum(axis=1)/np.maximum(confidence,1e-8)
  delta=surface+clearance-section[:,1]*side
  fade=np.clip(1-abs(delta)/min(.07,max_distance),0,1)
  movement=np.clip(delta,-.025,.035)*fade
  inward=(movement<0)&(confidence>0)
  if body_meshes and inward.any():
   body_depth=np.fromiter(surface_extents(section[inward],body_meshes,1,side),float)
   inward_limit=np.minimum(0,body_depth+clearance-section[inward,1]*side)
   movement[inward]=np.maximum(movement[inward],inward_limit)
  result[indices]=side*movement
  support[indices]=confidence
 return result,support


def wardrobe_guide(source_gender,target_gender,component):
 try:
  references=tuple(reference_profiles(gender,component,n.DEFAULTS.parent)
                 for gender in (source_gender,target_gender))
 except (OSError,ValueError,ET.ParseError):
  return None
 if min(map(len,references))<2:return None
 source,target=([mesh for _,mesh in entries[:5]] for entries in references)

 # Interpolate on a shared rest-pose grid so seams and lower detail levels
 # receive the same displacement even when their normals and topology differ.
 spacing=.04
 corner_offsets=np.asarray([(0,0),(1,0),(0,1),(1,1)])
 grid={}

 def select_cut(points):
  nonlocal source,target
  grid.clear()
  source,target=(matching_cuts(entries,points,component) for entries in references)

 def guide(points,axis,side):
  projected=[i for i in range(3) if i!=axis]
  location=points[:,projected]/spacing
  cell=np.floor(location).astype(int)
  fraction=location-cell
  corners=cell[:,None,:]+corner_offsets
  nodes,inverse=np.unique(corners.reshape(-1,2),axis=0,return_inverse=True)
  cache=grid.setdefault((axis,side),{})
  keys=[tuple(node) for node in nodes]
  missing=[key for key in keys if key not in cache]
  if missing:
   samples=np.zeros((len(missing),3))
   samples[:,projected]=np.asarray(missing)*spacing
   before=stock_envelope(samples,source,axis,side)
   after=stock_envelope(samples,target,axis,side)
   common=np.isfinite(before)&np.isfinite(after)
   delta=np.zeros(len(samples))
   delta[common]=np.clip(after[common]-before[common],-.045,.065)
   cache.update(zip(missing,delta))
  field=np.asarray([cache[key] for key in keys])[inverse].reshape(-1,4)
  x,y=(fraction*fraction*(3-2*fraction)).T
  return field[:,0]*(1-x)*(1-y)+field[:,1]*x*(1-y)+field[:,2]*(1-x)*y+field[:,3]*x*y
 return guide,select_cut


def legwear_transfer(source_gender,target_gender):
 wardrobe=wardrobe_guide(source_gender,target_gender,'lowr')
 if wardrobe is None:return None
 guide,select_cut=wardrobe
 cuff_allowance=np.zeros(2)

 def prepare(points):
  select_cut(points)
  cuff_allowance.fill(0)
  for leg,side in enumerate((-1,1)):
   ankle=points[(points[:,2]<-.81)&(side*points[:,0]>0)]
   if len(ankle)<8 or ankle[:,2].min()>-.86:continue
   # Slim or exposed ankles need little or no boot allowance. Measure the
   # whole drawable so the allowance agrees across materials and LODs.
   room=np.clip((np.ptp(ankle[:,0])-.115)/.06,0,1)
   cuff_allowance[leg]=.024*room**2*(3-2*room)

 def deform(positions,normals,indices):
  points=np.asarray(positions,dtype=float)
  result=points.copy()
  # Preserve the original opening where full-length trousers overlap footwear.
  cuff_blend=np.clip((points[:,2]+.83)/.15,0,1)
  cuff_blend=cuff_blend*cuff_blend*(3-2*cuff_blend)
  # Preserve length, cuffs and the gap between legs. Use the stock trousers'
  # depth and outside width only, fading at the centerline.
  for axis in (0,1):
   for side in (-1,1):
    distance=side*points[:,axis]
    use=distance>0
    if not use.any():continue
    blend=np.clip(distance[use]/(.14 if axis==0 else .17),0,1)
    result[use,axis]+=side*guide(points[use],axis,side)*blend*cuff_blend[use]*.55
  # Give the tongue and laces room above the edge of full-length hems.
  height=np.clip((-.73-points[:,2])/.16,0,1)
  front=np.clip((-points[:,1]-.025)/.055,0,1)
  result[:,1]-=cuff_allowance[(points[:,0]>0).astype(int)]*height**2*(3-2*height)*front**2*(3-2*front)
  return result.tolist()
 deform.prepare=prepare
 return deform


def mesh_islands(points,indices):
 """Find connected pieces across split normals and UV seams."""
 _,vertices=np.unique(np.round(points,5),axis=0,return_inverse=True)
 parents=list(range(int(vertices.max())+1))

 def root(vertex):
  while parents[vertex]!=vertex:
   parents[vertex]=parents[parents[vertex]]
   vertex=parents[vertex]
  return vertex

 for a,b,c in vertices[np.asarray(indices,dtype=int)].reshape(-1,3):
  first=root(a)
  parents[root(b)]=first
  parents[root(c)]=first
 islands=np.array([root(vertex) for vertex in vertices])
 return [np.flatnonzero(islands==island) for island in np.unique(islands)]


def preserve_hardware(points,fitted,indices):
 """Move separate hardware as a rigid piece."""
 flexible=[]
 hardware=[]
 for members in mesh_islands(points,indices):
  part=points[members]
  low,high=part[:,0].min(),part[:,0].max()
  width,depth,height=np.ptp(part,axis=0)
  wraps_waist=low<-.075 and high>.075 and width>.28 and depth>.20
  crosses_shoulder=depth>.25 and height>.28
  if wraps_waist and height<.12:
   # Add room for the coat consistently across the full strap thickness.
   radial=part[:,:2]-((part[:,:2].min(axis=0)+part[:,:2].max(axis=0))*.5)
   fitted[members,:2]+=radial/np.maximum(np.linalg.norm(radial,axis=1,keepdims=True),.001)*.009
  (flexible if wraps_waist or crosses_shoulder else hardware).append(members)
 straps=np.concatenate(flexible) if flexible else np.empty(0,dtype=int)
 for members in hardware:
  part=points[members]
  # Follow nearby fabric where there is a shared attachment. For separate
  # meshes, use the body-facing area to avoid moving a tool by its free end.
  if len(straps):
   anchors=[straps[closest[0]] for closest,distance in nearest(part,points[straps],1)
            if distance[0]<.045**2]
   if anchors:
    fitted[members]=part+np.median(fitted[anchors]-points[anchors],axis=0)
    continue
  distance=np.linalg.norm(part[:,:2],axis=1)
  if np.ptp(part[:,2])>.28:
   distance+=np.abs(part[:,2])*2
  anchors=members[np.argsort(distance)[:max(1,len(members)//3)]]
  fitted[members]=part+np.median(fitted[anchors]-points[anchors],axis=0)
 return fitted


def torso_transfer(source_gender,target_gender,layered=False):
 """Conform jacket panels locally while preserving the sleeve and joint positions."""
 def torso(gender):
  choice=n.appearance_defaults()[gender]['uppr']
  return [mesh for mesh in n.body_character(gender,{'uppr':choice})['meshes'] if mesh['component']=='uppr']
 source,target=torso(source_gender),torso(target_gender)
 if not source or not target:raise ValueError('Unable to load both torso reference meshes')
 wardrobe=wardrobe_guide(source_gender,target_gender,'jbib')
 guide,select_cut=wardrobe if wardrobe is not None else (None,None)

 def deform(positions,normals,indices):
  points=np.asarray(positions,dtype=float)
  facing=np.asarray(normals,dtype=float)
  result=points.copy()
  # Chest and back use depth. Check sleeve tops and the outer shoulder as
  # well, where a wider target arm can break through a close-fitting jacket.
  for axis in ((1,) if layered else (0,1,2)):
   for side in (-1,1):
    factor=np.clip((side*facing[:,axis]-.20)/.40,0,1)
    if layered:
     # Keep rigid gear and the existing gap over the coat. Apply the chest
     # adjustment only to equipment close enough to cross the jacket panel.
     factor=np.clip((.30-np.abs(points[:,0]))/.08,0,1)
    if axis==0:
     shoulder=np.clip((side*points[:,0]-.15)/.08,0,1)
     upper=np.clip((points[:,2]-.26)/.14,0,1)
     factor*=shoulder*upper
    if axis==2:factor*=np.clip((np.abs(points[:,0])-.19)/.10,0,1)
    use=np.flatnonzero(factor>0)
    if not len(use):continue
    sample=points[use]
    original=np.fromiter(surface_extents(sample,source,axis,side),float)
    desired=np.fromiter(surface_extents(sample,target,axis,side),float)
    valid=np.isfinite(original)&np.isfinite(desired)
    if not valid.any():continue
    use=use[valid];original=original[valid];desired=desired[valid]
    distance=side*points[use,axis]
    # Keep the original garment ease. Ignore a far-side surface if the garment
    # vertex is deep behind it, such as on the inside of an open lapel.
    near=distance>=original-.045
    delta=np.clip(desired+np.maximum(distance-original,.012)-distance,0,.085)
    if guide is not None:
     stock=np.maximum(guide(points[use],axis,side),0)
     # Keep body clearance on close panels. Let the smoother GTA silhouette
     # steer the amount of additional expansion and calm sharp peaks.
     floor=np.clip(desired+.009-distance,0,.085)
     delta=np.maximum(floor,.70*delta+.30*np.minimum(stock,delta+.018))
    if not layered and axis==1 and side==-1:
     # Taper chest fitting into the waist, collar and sides of an open front.
     chest=np.clip((points[use,2]-.23)/.065,0,1)*np.clip((.48-points[use,2])/.075,0,1)
     chest*=np.clip((.175-np.abs(points[use,0]))/.055,0,1)
     chest=chest**2*(3-2*chest)
     if source_gender=='female' and target_gender=='male':
      inward=np.clip(desired+np.maximum(distance-original,.012)-distance,-.065,0)
      delta+=chest*np.where(desired>.035,inward,0)
     elif source_gender=='male' and target_gender=='female':
      # The torso difference is wider than the apex of the bust. Preserve
      # existing garment ease and keep firm minimum clearance on close panels.
      expansion=np.clip(desired-original,0,.075)
      clearance=np.clip(desired+.016-distance,0,.085)
      blend=chest*np.clip((expansion-.004)/.018,0,1)
      delta+=blend*np.maximum(np.maximum(clearance,expansion)-delta,0)
      factor[use]+=blend*(1-factor[use])
    if layered:
     ease=distance-original
     near=(ease>=-.008)&(ease<.14)
     delta*=np.clip((.14-ease)/.06,0,1)
    result[use,axis]+=side*np.where(near,delta*factor[use],0)
  if not layered and len(points):
   # Fade torso expansion out around the neckline to preserve folded edges.
   neck=np.clip((points[:,2]-.48)/.11,0,1)*np.clip((.27-np.abs(points[:,0]))/.10,0,1)
   result=points+(result-points)*(1-neck*neck*(3-2*neck))[:,None]
   has_folded_collar=False
   if indices:
    for members in mesh_islands(points,indices):
     panel=points[members]
     width,depth,height=np.ptp(panel,axis=0)
     center=(panel.max(axis=0)+panel.min(axis=0))*.5
     if (.12<width<.36 and .10<depth<.32 and .06<height<.32
         and abs(center[0])<.065 and .45<center[2]<.67 and panel[:,2].min()>.34):
      # A separate folded collar has two faces with different normals.
      # Keep the fold and both tips together instead of expanding each face.
      result[members]=panel
      has_folded_collar=True
   # Double-sided folds and UV seams can share a position while carrying
   # opposite normals. Keep them coincident using the strongest clearance
   # correction at that position so the lining cannot separate from the shell.
   _,weld=np.unique(np.round(points,5),axis=0,return_inverse=True)
   delta=result-points
   extent=(int(weld.max())+1,3)
   positive=np.zeros(extent)
   negative=np.zeros(extent)
   np.maximum.at(positive,weld,delta)
   np.minimum.at(negative,weld,delta)
   result=points+np.where(positive>=-negative,positive,negative)[weld]
   # Keep the upper front shoulder under the separate folded collar. The
   # chest clearance below this band is left available for the target body.
   if has_folded_collar and target_gender=='female':
    lateral=np.abs(points[:,0])
    fold=np.clip((points[:,2]-.435)/.035,0,1)*np.clip((.585-points[:,2])/.035,0,1)
    fold*=np.clip((lateral-.065)/.045,0,1)*np.clip((.27-lateral)/.055,0,1)
    fold*=np.clip((-points[:,1]-.01)/.035,0,1)
    result=points+(result-points)*(1-fold*fold*(3-2*fold))[:,None]
  if layered and indices and len(points):
   result=preserve_hardware(points,result,indices)
  return result.tolist()
 if select_cut is not None and not layered:deform.prepare=select_cut
 return deform


def mask_transfer(source_gender,target_gender,head_fit,original_fit):
 """Fit the face while keeping mask extensions clear of the reshaped chest."""
 def torso(gender):
  choice=n.appearance_defaults()[gender]['uppr']
  return [mesh for mesh in n.body_character(gender,{'uppr':choice})['meshes'] if mesh['component']=='uppr']

 source,target=torso(source_gender),torso(target_gender)
 if not source or not target:return None

 def deform(positions,normals,indices):
  points=np.asarray(positions,dtype=float)
  if not len(points):return positions
  # The bake already applied the existing editor transform. Apply the new
  # face fit relative to it, so saved placements are not applied twice.
  offset=.97
  placed=points.copy()
  for native_axis,fit_axis,sign,origin in ((0,0,1,0),(1,2,-1,0),(2,1,1,offset)):
   scale=head_fit['scale'][fit_axis]/original_fit.get('scale',[1,1,1])[fit_axis]
   before=original_fit.get('position',[0,0,0])[fit_axis]
   after=head_fit['position'][fit_axis]
   placed[:,native_axis]=(points[:,native_axis]+origin-sign*before)*scale+sign*after-origin
  # A long mask extension needs a continuous shift relative to the fitted
  # face. Use neighboring points along the actual tube to avoid coupling
  # separate bends that happen to sit at the same height.
  if not indices:return placed.tolist()
  for members in mesh_islands(points,indices):
   tube=points[members]
   if np.ptp(tube[:,2])<.17 or tube[:,2].min()>.47 or tube[:,1].max()>-.035:
    continue
   use=(tube[:,2]<.55)&(tube[:,1]<-.055)
   samples=tube[use]
   if not len(samples):continue
   before=np.fromiter(surface_extents(samples,source,1,-1),float)
   after=np.fromiter(surface_extents(samples,target,1,-1),float)
   valid=np.isfinite(before)&np.isfinite(after)&(-samples[:,1]>=before-.025)
   if not valid.any():continue
   fitted=placed[members]
   need=np.clip(after[valid]-before[valid]+.014+fitted[use][valid,1]-samples[valid,1],0,.085)
   # Deduplicate UV and normal seams before averaging so both sides of the
   # hose get the same displacement, independent of the export's seam splits.
   unique, first=np.unique(tube,axis=0,return_index=True)
   offsets=(fitted-tube)[first]
   clearance_points, first=np.unique(samples[valid],axis=0,return_index=True)
   need=need[first]
   for start in range(0,len(tube),128):
    end=start+128
    section=tube[start:end]
    local=np.exp(-np.sum((section[:,None]-unique)**2,axis=2)/(2*.035**2))
    translation=(local@offsets)/local.sum(axis=1,keepdims=True)
    distance=np.sum((section[:,None]-clearance_points)**2,axis=2)
    weights=np.exp(-distance/(2*.09**2))
    shift=(weights@need)/np.maximum(weights.sum(axis=1),1e-10)
    # Fade the clearance back to the fitted mask at its connector. Keep
    # the chest end connected to nearby hardware on the original route.
    top=np.clip((.615-section[:,2])/.16,0,1)
    support=np.exp(-distance.min(axis=1)/(2*.10**2))
    blend=top**2*(3-2*top)
    block=members[start:end]
    placed[block]+=blend[:,None]*(section+translation-fitted[start:end])
    placed[block,1]-=shift*blend*support
  return placed.tolist()
 return deform
