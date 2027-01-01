import * as T from 'three';

// Coordinates and pose come from clothroom_reference, never from visual guesses.
export function alignGameReference(view,reference){
 const finite=values=>values.every(Number.isFinite),camera=reference?.camera,ped=reference?.ped,resolution=reference?.resolution;
 if(!camera||!ped||!resolution||!finite([camera.x,camera.y,camera.z,camera.fov,camera.rotation?.x,camera.rotation?.y,camera.rotation?.z,ped.x,ped.y,ped.z,reference.heading,resolution.width,resolution.height])||camera.fov<=1||camera.fov>=179||!Number.isInteger(resolution.width)||!Number.isInteger(resolution.height)||resolution.width<1||resolution.height<1||resolution.width>8192||resolution.height>8192)throw Error('Invalid game reference camera');
 if(Math.abs(camera.rotation.y)>.001)throw Error('Rolled reference cameras are not supported');
 if(!view.character?.userData.native)throw Error('Use the matching native GTA character');
 const model=reference.model>>>0,gender=model===1885233650?'male':model===2627665880?'female':null;
 if(!gender)throw Error('Use a GTA freemode reference');
 const expected=gender==='male'?'mp_m_freemode_01':'mp_f_freemode_01';if(/^mp_[mf]_freemode_01/.test(view.character.name)&&!view.character.name.startsWith(expected))throw Error('The reference character gender does not match the preview');
 const animation=reference.animation||{dictionary:gender==='male'?'move_m@generic':'move_f@multiplayer',clip:reference.pose,phase:reference.phase};
 if(!Number.isFinite(animation.phase)||animation.phase<0||animation.phase>1)throw Error('Invalid reference animation phase');
 const index=view.clips.findIndex(clip=>clip.name===animation.clip&&(clip.userData?.dictionary||'').replace(/\.ycd$/,'')===animation.dictionary);
 if(index<0)throw Error('Load the reference animation: '+animation.dictionary+' / '+animation.clip);
 if(view.clips[index].userData?.deferred||!view.clips[index].tracks?.length)throw Error('Load the reference animation tracks before aligning: '+animation.dictionary+' / '+animation.clip);
 if(reference.bones!==undefined&&!Array.isArray(reference.bones))throw Error('Invalid reference bones');
 const capturedRoot=reference.bones?.find(bone=>bone.name==='SKEL_ROOT'),root=view.boneMap?.SKEL_ROOT;
 if(capturedRoot&&(!root||!capturedRoot.position||!finite([capturedRoot.position.x,capturedRoot.position.y,capturedRoot.position.z])))throw Error('Invalid reference root joint');
 // Validate everything before changing the live scene.
 view.playing=false;view.autoRotate=false;view.world.rotation.y=T.MathUtils.degToRad(reference.heading);view.playClip(index);view.mixer.setTime(view.clips[index].duration*animation.phase);view.world.updateMatrixWorld(true);
 const origin=view.character.getWorldPosition(new T.Vector3());
 // The imported model container is not GTA's entity origin. Align the measured
 // root joint after posing, preserving every joint, mesh and fitting transform.
 if(capturedRoot)origin.copy(root.getWorldPosition(new T.Vector3())).sub(new T.Vector3(capturedRoot.position.x-ped.x,capturedRoot.position.z-ped.z,-(capturedRoot.position.y-ped.y)));
 view.camera.clearViewOffset();view.camera.fov=camera.fov;view.camera.aspect=resolution.width/resolution.height;view.camera.zoom=1;view.camera.position.copy(origin).add(new T.Vector3(camera.x-ped.x,camera.z-ped.z,-(camera.y-ped.y)));
 const pitch=T.MathUtils.degToRad(camera.rotation.x),yaw=T.MathUtils.degToRad(camera.rotation.z),direction=new T.Vector3(-Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch),-Math.cos(yaw)*Math.cos(pitch));
 view.camera.up.set(0,1,0);view.camera.lookAt(view.camera.position.clone().add(direction));view.controls.target.copy(view.camera.position).add(direction);view.camera.updateProjectionMatrix();view.frameDirty=true;
 return {width:resolution.width,height:resolution.height,gender,animation,originSource:capturedRoot?'captured-root':'character-container',origin:origin.toArray(),camera:view.camera.position.toArray(),direction:direction.toArray()};
}
