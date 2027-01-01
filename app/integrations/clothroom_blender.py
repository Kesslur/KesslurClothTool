bl_info={"name":"Clothroom Local Link","author":"Clothroom","version":(1,0,0),"blender":(4,2,0),"category":"Import-Export"}
import bpy,os
from bpy.props import StringProperty

class CLOTHROOM_OT_send(bpy.types.Operator):
 bl_idname="clothroom.send";bl_label="Send selection to Clothroom"
 def execute(self,context):
  folder=bpy.path.abspath(context.scene.clothroom_folder)
  if not os.path.isdir(folder):self.report({'ERROR'},'Choose the local folder shown by Clothroom');return {'CANCELLED'}
  temporary=os.path.join(folder,'edit-pending.glb');target=os.path.join(folder,'edit.glb')
  bpy.ops.export_scene.gltf(filepath=temporary,export_format='GLB',use_selection=True,export_animations=False)
  os.replace(temporary,target);self.report({'INFO'},'Saved to the local Clothroom watch folder');return {'FINISHED'}

class CLOTHROOM_PT_link(bpy.types.Panel):
 bl_label='Clothroom Local Link';bl_idname='CLOTHROOM_PT_link';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Clothroom'
 def draw(self,context):
  self.layout.prop(context.scene,'clothroom_folder');self.layout.operator('clothroom.send')

def register():
 bpy.utils.register_class(CLOTHROOM_OT_send);bpy.utils.register_class(CLOTHROOM_PT_link);bpy.types.Scene.clothroom_folder=StringProperty(name='Local edit folder',subtype='DIR_PATH')
def unregister():
 del bpy.types.Scene.clothroom_folder;bpy.utils.unregister_class(CLOTHROOM_PT_link);bpy.utils.unregister_class(CLOTHROOM_OT_send)
if __name__=='__main__':register()
