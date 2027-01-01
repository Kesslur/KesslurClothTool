import math
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

import numpy as np

from garment_cuffs import CuffSeamError, extend_cuffs, retile_cuffs
from garment_cuff_material import attach_cuff_shader
from native_tools import geometries, geometry_rows


def pants_model(hem=(-.77,-.77), *, open_seam=False):
    root = ET.Element('DrawableDictionary')
    drawable = ET.SubElement(root, 'Item')
    shaders = ET.SubElement(ET.SubElement(drawable, 'ShaderGroup'), 'Shaders')
    ET.SubElement(ET.SubElement(shaders, 'Item'), 'Name').text = 'original fabric'
    bones = ET.SubElement(ET.SubElement(drawable, 'Skeleton'), 'Bones')
    for side, x in [('L',.15), ('R',-.15)]:
        for limb, z in [('Calf',-.50), ('Foot',-.91)]:
            bone = ET.SubElement(bones, 'Item')
            ET.SubElement(bone, 'Name').text = f'SKEL_{side}_{limb}'
            ET.SubElement(bone, 'ParentIndex', value='-1')
            ET.SubElement(bone, 'Translation', x=str(x), y='0', z=str(z))
    model = ET.SubElement(ET.SubElement(drawable, 'DrawableModelsHigh'), 'Item')
    geo = ET.SubElement(ET.SubElement(model, 'Geometries'), 'Item')
    ET.SubElement(geo, 'ShaderIndex', value='0')
    ET.SubElement(geo, 'BoneIDs').text = '0 1 2 3'
    for label in ('BoundingBoxMin', 'BoundingBoxMax'):
        ET.SubElement(geo, label)
    vertex_buffer = ET.SubElement(geo, 'VertexBuffer')
    layout = ET.SubElement(vertex_buffer, 'Layout')
    for name in ('Position','BlendWeights','BlendIndices','Normal','TexCoord0','Tangent'):
        ET.SubElement(layout,name)
    vertices, faces = [], []
    for leg, (center, level) in enumerate(zip((.15,-.15),hem)):
        start = len(vertices)
        for z in (-.53, -.64, level):
            for i in range(12):
                angle = math.tau*i/12
                x, y = math.cos(angle), math.sin(angle)
                vertices.append((center+.052*x,.059*y,z,230,25,0,0,2*leg,2*leg+1,0,0,
                                 x,y,0,i/12,z,0,1,0,1))
        for ring in range(2):
            for i in range(12):
                if ring==1 and leg==0 and i==0 and open_seam:
                    continue
                a, b = start+ring*12+i, start+ring*12+(i+1)%12
                faces.extend((a,a+12,b+12,a,b+12,b))
    ET.SubElement(vertex_buffer,'Data').text = '\n'.join(' '.join(map(str,row)) for row in vertices)
    ET.SubElement(ET.SubElement(geo,'IndexBuffer'),'Data').text = ' '.join(map(str,faces))
    return ET.ElementTree(root)


class GarmentCuffsTests(unittest.TestCase):
    def test_extends_only_short_side_and_preserves_source_with_periodic_uvs(self):
        with tempfile.TemporaryDirectory() as directory:
            source, result, no_op = (Path(directory)/f'{key}.xml' for key in ('source','result','no-op'))
            pants_model(hem=(-.77,-.92)).write(source)
            info = extend_cuffs(source,result)
            self.assertEqual(info['addedTriangles'],144)
            self.assertEqual(set(info['extensionLengths']),{'left'})
            tree = ET.parse(result)
            old, cuff = [geo for _,geo in geometries(tree)]
            original = next(geometries(ET.parse(source)))[1]
            self.assertEqual(ET.tostring(old),ET.tostring(original))
            self.assertEqual(cuff.find('ShaderIndex').get('value'),'1')
            rows, columns = geometry_rows(cuff)
            rows = np.asarray(rows)
            pos, uv, weights, bones = (columns[k] for k in ('Position','TexCoord0','BlendWeights','BlendIndices'))
            bottom = rows[:, uv+1]==1
            self.assertTrue(np.allclose(rows[bottom,pos+2],-.92))
            self.assertTrue(np.all(rows[bottom,weights]==255))
            self.assertTrue(np.all(rows[bottom,bones]==0))
            self.assertEqual(float(rows[:,uv].min()),0)
            self.assertEqual(float(rows[:,uv].max()),1)
            f = np.fromstring(cuff.findtext('IndexBuffer/Data'),sep=' ',dtype=int).reshape(-1,3)
            tex = rows[f,uv:uv+2]
            first, second = tex[:,1]-tex[:,0], tex[:,2]-tex[:,0]
            self.assertTrue(np.all(np.abs(first[:,0]*second[:,1]-first[:,1]*second[:,0])>1e-5))
            self.assertEqual(extend_cuffs(result,no_op)['addedTriangles'],0)
            self.assertFalse(no_op.exists())

    def test_refuses_damaged_source_seam_without_writing_either_cuff(self):
        with tempfile.TemporaryDirectory() as directory:
            source, result = (Path(directory)/f'{key}.xml' for key in ('source','result'))
            # Break the lower boundary and remove the intact second seam by
            # placing one leg's cuff beyond the supported distance.
            pants_model(hem=(-.77,-.60),open_seam=True).write(source)
            with self.assertRaises(CuffSeamError):
                extend_cuffs(source,result)
            self.assertFalse(result.exists())

    def test_fabric_refresh_preserves_geometry_and_matches_fresh_physical_uvs(self):
        with tempfile.TemporaryDirectory() as directory:
            source, neutral, matched, refreshed, missing, repeat = (
                Path(directory)/f'{key}.xml' for key in
                ('source','neutral','matched','refreshed','missing','repeat'))
            pants_model().write(source)
            original = next(geometries(ET.parse(source)))[1]
            material_calls = []

            def fabric(drawable, output, old_shaders, seams):
                material_calls.append(old_shaders)
                self.assertEqual(len(seams),2)
                for geo, rim, down in seams:
                    self.assertEqual(ET.tostring(geo),ET.tostring(original))
                    self.assertEqual(rim.shape,(12,3))
                    np.testing.assert_allclose(rim[:,2],-.77)
                    np.testing.assert_allclose(down,[0,0,-1])
                index = old_shaders[0] if old_shaders else attach_cuff_shader(drawable,output)
                shader = drawable.findall('ShaderGroup/Shaders/Item')[index]
                shader.find("Parameters/Item[@name='DiffuseSampler']/Name").text = 'cr_split_cuff_fabric'
                return index, .10, .08

            self.assertFalse(extend_cuffs(source,neutral)['fabricMatched'])
            self.assertTrue(extend_cuffs(source,matched,material=fabric)['fabricMatched'])
            self.assertEqual(retile_cuffs(neutral,missing,lambda *_: None),{'remappedVertices':0})
            self.assertFalse(missing.exists())
            updated = retile_cuffs(neutral,refreshed,fabric)
            self.assertEqual(updated,{'fabricMatched':True,'remappedVertices':336})
            self.assertEqual(retile_cuffs(refreshed,repeat,fabric),{'remappedVertices':0})
            self.assertFalse(repeat.exists())
            self.assertEqual(material_calls,[(),(1,)])

            neutral_cuff, matched_cuff, refreshed_cuff = (
                [geo for _,geo in geometries(ET.parse(path))][1] for path in
                (neutral,matched,refreshed))
            self.assertEqual(ET.tostring(next(geometries(ET.parse(refreshed)))[1]),ET.tostring(original))
            for node in ('IndexBuffer','BoneIDs','BoundingBoxMin','BoundingBoxMax'):
                self.assertEqual(ET.tostring(neutral_cuff.find(node)),ET.tostring(refreshed_cuff.find(node)))

            neutral_rows, columns = geometry_rows(neutral_cuff)
            old_rows, new_rows, direct_rows = map(np.asarray,(neutral_rows,geometry_rows(refreshed_cuff)[0],
                                                               geometry_rows(matched_cuff)[0]))
            pos, uv, tangent = (columns[name] for name in ('Position','TexCoord0','Tangent'))
            np.testing.assert_array_equal(new_rows[:,:uv],old_rows[:,:uv])
            np.testing.assert_allclose(new_rows[:,uv:tangent],direct_rows[:,uv:tangent],atol=1e-7)
            self.assertEqual(float(new_rows[:,uv].min()),0)
            self.assertEqual(float(new_rows[:,uv].max()),3)
            self.assertEqual(float(new_rows[:,uv+1].min()),0)
            left_edge = new_rows[old_rows[:,uv]==0]
            right_edge = new_rows[old_rows[:,uv]==1]
            np.testing.assert_allclose(left_edge[:,pos:pos+3],right_edge[:,pos:pos+3])
            np.testing.assert_allclose(left_edge[:,uv+1],right_edge[:,uv+1])
            left_first = left_edge[:7]
            step_lengths = np.linalg.norm(np.diff(left_first[:,pos:pos+3],axis=0),axis=1)
            np.testing.assert_allclose(left_first[:,uv+1],np.r_[0,np.cumsum(step_lengths)]/.08,atol=1e-7)
