"""Real local loader fixtures and deterministic cloth-solver checks in Chromium."""
import pathlib,sys,tempfile,threading,re
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server
from playwright.sync_api import sync_playwright

def run():
 with tempfile.TemporaryDirectory()as folder:
  server.DATA=pathlib.Path(folder);server.ASSETS=server.DATA/'assets';server.PROJECTS=server.DATA/'projects';server.ASSETS.mkdir();server.PROJECTS.mkdir()
  fixtures={
   'triangle.stl':'solid triangle\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\nendloop\nendfacet\nendsolid triangle',
   'triangle.ply':'ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\nelement face 1\nproperty list uchar int vertex_indices\nend_header\n0 0 0\n1 0 0\n0 1 0\n3 0 1 2\n',
   'triangle.obj':'mtllib triangle.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\nusemtl red\nf 1 2 3\n',
   'triangle.mtl':'newmtl red\nKd 0.8 0.1 0.2\n',
   'triangle.dae':'''<?xml version="1.0"?><COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1"><asset><unit meter="1"/><up_axis>Y_UP</up_axis></asset><library_geometries><geometry id="triangle"><mesh><source id="positions"><float_array id="positions-array" count="9">0 0 0 1 0 0 0 1 0</float_array><technique_common><accessor source="#positions-array" count="3" stride="3"><param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/></accessor></technique_common></source><vertices id="vertices"><input semantic="POSITION" source="#positions"/></vertices><triangles count="1"><input semantic="VERTEX" source="#vertices" offset="0"/><p>0 1 2</p></triangles></mesh></geometry></library_geometries><library_visual_scenes><visual_scene id="Scene"><node id="Triangle"><instance_geometry url="#triangle"/></node></visual_scene></library_visual_scenes><scene><instance_visual_scene url="#Scene"/></scene></COLLADA>''',
   'triangle.fbx':'''; FBX 7.4.0 project file
FBXHeaderExtension:  {
 FBXHeaderVersion: 1003
 FBXVersion: 7400
}
Objects:  {
 Geometry: 1, "Geometry::Triangle", "Mesh" {
  Vertices: *9 {
   a: 0,0,0,1,0,0,0,1,0
  }
  PolygonVertexIndex: *3 {
   a: 0,1,-3
  }
 }
 Model: 2, "Model::Triangle", "Mesh" {
  Version: 232
 }
}
Connections:  {
 C: "OO",1,2
}
'''
  }
  fixtures['triangle.fbx']=re.sub(r'^ +',lambda m:'\t'*len(m[0]),fixtures['triangle.fbx'],flags=re.M)
  records=[server.store_asset(name,text.encode())for name,text in fixtures.items()];http=server.LocalServer(('127.0.0.1',0),server.Handler);threading.Thread(target=http.serve_forever,daemon=True).start();url='http://127.0.0.1:'+str(http.server_port)
  try:
   with sync_playwright()as p:
    browser=p.chromium.launch(headless=True);page=browser.new_page();page.goto(url+'/app/viewer.html')
    for record in records:
     if record['name'].endswith('.mtl'):continue
     result=page.evaluate('''async ({asset,assets})=>{const {loadModelFormat}=await import('/app/model_formats.js');const model=await loadModelFormat(asset,assets);let triangles=0,colour;model.traverse(m=>{if(m.isMesh){triangles+=(m.geometry.index?.count||m.geometry.attributes.position.count)/3;colour=m.material.color.toArray();}});return {triangles,colour};}''',{'asset':record,'assets':records});assert result['triangles']==1,(record,result)
     if record['name'].endswith('.obj'):assert result['colour'][0]>result['colour'][1]*2,result
     print('PASS local '+record['name'].split('.')[-1].upper()+' loads its triangle and material',flush=True)
    result=page.evaluate('''async()=>{const T=await import('three'),{ClothPreview}=await import('/app/cloth_physics.js');function solve(wind){const world=new T.Group(),character=new T.Group();world.add(character);const group=new T.Group();group.add(new T.Group());world.add(group);const room={world,character,bones:[],boneMap:{},skeleton:{boneInverses:[]},clothEnabled:true,clothWind:wind};const data={points:[[2,2,0],[2.2,2,0],[2.4,2,0]],weights:[[],[],[]],joints:[[],[],[]],mobility:[0,1,1],constraints:[[0,1,.2],[1,2,.2]]};const cloth=new ClothPreview(room,group,data);for(let i=0;i<120;i++)cloth.update(1/60);return cloth.positions.map(v=>v.toArray());}return {still:solve(0),wind:solve(8)};}''')
    assert result['wind'][0]==[2,2,0],result;assert all(abs(v)<100 for point in result['wind']for v in point);assert abs(result['wind'][-1][0]-result['still'][-1][0])>.02,result
    print('PASS cloth anchors stay pinned, wind moves free points and the solver remains finite',flush=True);browser.close()
  finally:http.shutdown();http.server_close()

if __name__=='__main__':run()
