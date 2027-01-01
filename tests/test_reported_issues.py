import json,tempfile,unittest,uuid
from pathlib import Path
from unittest.mock import patch
import native_assets as n,temp_storage,work_progress
class ReportedIssues(unittest.TestCase):
 def test_concurrent_cloth_previews_decode_one_complete_cache(self):
  from concurrent.futures import ThreadPoolExecutor
  import cloth_physics
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);source=root/'asset.yld';source.write_bytes(b'input')
   cache=root/'cached'
   def decode(command,staged,output):
    self.assertEqual(staged.read_bytes(),b'input')
    self.assertFalse((cache/'physics.yld.xml').exists())
    (output/'physics.yld.xml').write_text('<Cloth><Item><Name>top</Name><Controller><Vertices>0 0 0 0</Vertices></Controller></Item></Cloth>')
   with patch.object(n,'bridge',side_effect=decode) as convert, ThreadPoolExecutor(2) as pool:
    results=list(pool.map(lambda _:cloth_physics.decode(source,cache,'top.ydd'),range(2)))
   self.assertEqual(results[0],results[1]);convert.assert_called_once()
   self.assertEqual(list(cache.iterdir()),[cache/'physics.yld.xml'])

 def test_missing_preview_bones_use_ancestor_then_surviving_weights(self):
  bones=[('Root',0,-1),('Spine',4,0),('Helper',8,1),('Orphan',9,3)]
  skeleton=''.join(f'<Item><Name>{name}</Name><Tag value="{tag}"/><ParentIndex value="{parent}"/></Item>' for name,tag,parent in bones)
  xml=f'''<DrawableDictionary><Item><Skeleton><Bones>{skeleton}</Bones></Skeleton>
   <DrawableModelsHigh><Item><Geometries><Item><BoneIDs>0, 1, 2, 3</BoneIDs>
   <VertexBuffer><Layout><Position/><BlendWeights/><BlendIndices/></Layout><Data>
   0 0 0 255 0 0 0 2 0 0 0
   0 0 0 128 127 0 0 3 1 0 0
   0 0 0 255 0 0 0 3 0 0 0
   </Data></VertexBuffer><IndexBuffer><Data>0 1 2</Data></IndexBuffer>
   </Item></Geometries></Item></DrawableModelsHigh></Item></DrawableDictionary>'''
  with tempfile.TemporaryDirectory() as tmp:
   source=Path(tmp)/'clothing.ydd.xml';source.write_text(xml)
   rig=[{'name':'Spine','tag':4},{'name':'Root','tag':0}]
   mesh=n.geometry_meshes(source,rig,'accs_049_u.ydd')[0]
   self.assertEqual(mesh['joints'][::4],[0,0,1])
   self.assertEqual(mesh['weights'],[1,0,0,0,0,1,0,0,1,0,0,0])
   self.assertEqual(source.read_text(),xml)

 def test_texture_only_export_preserves_model_without_decoder(self):
  with tempfile.TemporaryDirectory()as tmp:
   source=Path(tmp)/'original.ydd';source.write_bytes(b'unchanged original native bytes')
   with patch.object(n,'bridge',side_effect=AssertionError('Unnecessary model conversion')):
    model,textures=n.bake_model(source,source.name,Path(tmp)/'output','male',[],None,{'position':[0,0,0],'rotation':[0,0,0],'scale':[1,1,1]})
   self.assertEqual(model,source.read_bytes());self.assertEqual(textures,{})
 def test_dummy_skin_weights_are_rigid_only_for_skeletonless_props(self):
  xml='<DrawableDictionary><Item><DrawableModelsHigh><Item><Geometries><Item><VertexBuffer><Layout><Position/><BlendWeights/><BlendIndices/></Layout><Data>0 0 0 255 0 0 0 0 0 0 0</Data></VertexBuffer><IndexBuffer><Data>0 0 0</Data></IndexBuffer></Item></Geometries></Item></DrawableModelsHigh></Item></DrawableDictionary>'
  with tempfile.TemporaryDirectory()as tmp:
   file=Path(tmp)/'clothing.ydd.xml';file.write_text(xml);rig=[{'name':'SKEL_ROOT','tag':0}]
   self.assertEqual(n.geometry_meshes(file,rig,'p_head_002.ydd')[0]['weights'],[])
   self.assertEqual(n.geometry_meshes(file,rig,'jbib_002_u.ydd')[0]['weights'],[1,0,0,0])
 def test_props_ignore_stray_nonroot_weights_and_explicit_non_skin_flags(self):
  xml='<DrawableDictionary><Item>{skeleton}<DrawableModelsHigh><Item>{skin}<Geometries><Item><VertexBuffer><Layout><Position/><BlendWeights/><BlendIndices/></Layout><Data>0.1 0.1 0 255 0 0 0 17 0 0 0</Data></VertexBuffer><IndexBuffer><Data>0 0 0</Data></IndexBuffer></Item></Geometries></Item></DrawableModelsHigh></Item></DrawableDictionary>'
  rig=[{'name':'bone'+str(i),'tag':i}for i in range(20)]
  with tempfile.TemporaryDirectory()as tmp:
   file=Path(tmp)/'clothing.ydd.xml'
   for skeleton,skin in [('', '<HasSkin value="1"/>'),('<Skeleton><Bones><Item><Name>bone0</Name><Tag value="0"/></Item></Bones></Skeleton>','<HasSkin value="0"/>')]:
    file.write_text(xml.format(skeleton=skeleton,skin=skin));mesh=n.geometry_meshes(file,rig,'p_head_001.ydd')[0];self.assertEqual(mesh['weights'],[]);self.assertEqual(mesh['joints'],[])
   file.write_text(xml.format(skeleton='',skin='<HasSkin value="1"/>'))
   self.assertEqual(n.geometry_meshes(file,rig,'jbib_001_u.ydd')[0]['joints'][0],17)
 def test_authored_skinned_prop_with_skeleton_is_retained(self):
  xml='<DrawableDictionary><Item><Skeleton><Bones><Item><Name>SKEL_ROOT</Name><Tag value="0"/></Item></Bones></Skeleton><DrawableModelsHigh><Item><HasSkin value="1"/><Geometries><Item><VertexBuffer><Layout><Position/><BlendWeights/><BlendIndices/></Layout><Data>0 0 1.7 255 0 0 0 0 0 0 0</Data></VertexBuffer><IndexBuffer><Data>0 0 0</Data></IndexBuffer></Item></Geometries></Item></DrawableModelsHigh></Item></DrawableDictionary>'
  with tempfile.TemporaryDirectory()as tmp:
   file=Path(tmp)/'clothing.ydd.xml';file.write_text(xml);mesh=n.geometry_meshes(file,[{'name':'SKEL_ROOT','tag':0}],'p_head_001.ydd')[0];self.assertEqual(mesh['weights'],[1,0,0,0])
 def test_prop_geometry_cache_version_ignores_old_skinned_result(self):
  import hashlib,preview_packet
  xml='<DrawableDictionary><Item><DrawableModelsHigh><Item><Geometries><Item><VertexBuffer><Layout><Position/><BlendWeights/><BlendIndices/></Layout><Data>0 0 0 255 0 0 0 0 0 0 0</Data></VertexBuffer><IndexBuffer><Data>0 0 0</Data></IndexBuffer></Item></Geometries></Item></DrawableModelsHigh></Item></DrawableDictionary>'
  with tempfile.TemporaryDirectory()as tmp:
   root=Path(tmp);(root/'clothing.ydd.xml').write_text(xml);rig=[{'name':'SKEL_ROOT','tag':0}];source='p_head_001.ydd'
   old=hashlib.sha256(json.dumps([3,root.name,rig,source,'High'],sort_keys=True,separators=(',',':')).encode()).hexdigest();meshes=n.geometry_meshes(root/'clothing.ydd.xml',rig,source);meshes[0]['weights']=[1,0,0,0];meshes[0]['joints']=[0,0,0,0]
   (root/('geometry-v3-'+old+'.bin')).write_bytes(preview_packet.encode(meshes,lambda *args:None));(root/('geometry-v3-'+old+'.json')).write_text(json.dumps({'key':old,'meshes':meshes}))
   key,fresh=n.prepared_geometry(root,rig,source,'High');self.assertNotEqual(old,key);self.assertEqual(fresh[0]['weights'],[]);self.assertTrue((root/('geometry-v4-'+key+'.bin')).is_file())
 def test_legacy_shader_hash_is_case_insensitive(self):
  self.assertEqual(n.shader_name('hash_44789aa6'),'ped_alpha')
  self.assertEqual(n.shader_name('hash_44789AA6'),'ped_alpha')
  self.assertEqual(n.texture_path(Path('textures'),'0x1234\\normal').name,'normal.dds')
 def test_workspace_cleanup_preserves_saved_work(self):
  with tempfile.TemporaryDirectory()as tmp:
   target=Path(tmp)/'chosen-workspace'
   (target/'projects').mkdir(parents=True);(target/'assets').mkdir()
   (target/'projects/pack.json').write_text('{"items":[]}')
   (target/'assets/source').write_bytes(b'original')
   (target/'native-builds').mkdir();(target/'native-builds/transient').write_text('compiled');temp_storage.cleanup_transients(target)
   self.assertFalse((target/'native-builds').exists());self.assertTrue((target/'projects/pack.json').exists());self.assertTrue((target/'assets/source').exists())
 def test_progress_counts_real_completed_units(self):
  identity=str(uuid.uuid4());work_progress.begin(identity);work_progress.update('Textures',3,7);self.assertEqual(work_progress.get(identity)['done'],3);work_progress.finish();self.assertEqual(work_progress.get(identity)['done'],7)
if __name__=='__main__':unittest.main()
