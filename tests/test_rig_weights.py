import math
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model_tools import match_section_weights, merged_lower_panel, rig_seeds, target_bone_mapping, transferred_weights, visible_reference_parts
from rig_panels import continuous_lower_panel
from rig_surface import RigSurface
from mesh_import import tint_diffuse
from rig_source_weights import rebind_source_weights


class RigWeightTests(unittest.TestCase):
    def test_reference_cell_pruning_preserves_exact_nearest_weight_seeds(self):
        rng=np.random.default_rng(214)
        reference=rng.uniform(-.6,.6,(2200,3)).astype('f')
        centers=reference[rng.choice(len(reference),20,replace=False)]
        query=(np.repeat(centers,80,axis=0)+rng.normal(0,.027,(1600,3))).astype('f')
        joints=rng.integers(0,12,(len(reference),4))
        weights=rng.random(joints.shape,dtype=np.float32)
        weights/=weights.sum(axis=1,keepdims=True)
        active=np.arange(12)
        direct=[(np.arange(len(query)),np.arange(len(reference)))]
        side=(np.clip(query[:,0]*3,-1,1),np.clip(reference[:,0]*3,-1,1))
        for bias in (None,side):
            optimized=rig_seeds(query,reference,joints,weights,active,bias)
            with patch('model_tools.rig_seed_batches',return_value=direct):
                exhaustive=rig_seeds(query,reference,joints,weights,active,bias)
            for actual,expected in zip(optimized,exhaustive,strict=True):
                np.testing.assert_allclose(actual,expected,atol=3e-7)

    def test_hidden_body_parts_still_provide_a_stock_rig_reference(self):
        hidden={'uppr':-1,'jbib':-1,'lowr':-1,'feet':-1,'hair':2}
        self.assertEqual(visible_reference_parts(hidden,'jbib'),
                         {'jbib':-1,'lowr':-1,'feet':-1,'hair':2})
        self.assertEqual(visible_reference_parts(hidden,'lowr'),
                         {'uppr':-1,'jbib':-1,'feet':-1,'hair':2})
        self.assertEqual(visible_reference_parts(hidden|{'uppr':15},'jbib'),hidden|{'uppr':15})
        self.assertEqual(hidden['uppr'],-1)

    def test_separately_rigged_sections_cannot_create_a_crack(self):
        first=[(0,0,.05),(.011,0,.05),(0,0,.05),(0,.03,.05)]
        second=[(0,0,.05),(.01102,0,.05),(0,.03,.05)]
        transfers={
            'first':[[(1,1)],[(2,1)],[(1,1)],[(3,.90),(5,.10)]],
            'second':[[(2,1)],[(1,1)],[(5,.70),(3,.30)]],
        }
        match_section_weights([('first',first,[]),('second',second,[])],transfers)
        self.assertEqual(transfers['first'][0],[(1,.5),(2,.5)])
        self.assertEqual(transfers['first'][2],transfers['second'][0])
        self.assertEqual(transfers['first'][3],transfers['second'][2])
        self.assertEqual(transfers['first'][1],[(2,1)])
        self.assertEqual(transfers['second'][1],[(1,1)])

    def test_skirt_topology_can_span_multiple_material_sections(self):
        parts=[]
        for corner_offset in (0,12):
            positions=[]
            for z in (-.68,-.52,-.38,-.21,-.09):
                for corner in range(corner_offset,corner_offset+13):
                    angle=corner*math.tau/24
                    positions.append((.25*math.cos(angle),.17*math.sin(angle),z))
            indices=[]
            for row in range(0,52,13):
                for column in range(12):
                    a=row+column
                    indices.extend([a,a+1,a+13,a+13,a+1,a+14])
            parts.append((corner_offset,positions,indices))
        self.assertTrue(merged_lower_panel(parts))

    def test_source_weights_match_target_names_even_when_orders_differ(self):
        target=['SKEL_ROOT','SKEL_R_Hand','SKEL_R_UpperArm','SKEL_R_Forearm']
        source={
            'names':['SKEL_ROOT','skel_r_forearm','SKEL_R_UpperArm','SKEL_R_Hand','foreignJoint'],
            'joints':[1,2,0,0,3,1,0,0],
            'weights':[.65,.35,0,0,.72,.28,0,0],
        }
        self.assertEqual(rebind_source_weights(source,2,target),[
            [(3,.65),(2,.35)],[(1,.72),(3,.28)],
        ])
        source['joints'][0]=4
        self.assertIsNone(rebind_source_weights(source,2,target))
        source['joints'][0]=1
        source['weights'][0]=float('nan')
        self.assertIsNone(rebind_source_weights(source,2,target))

    def test_rigged_texture_keeps_linear_tint_and_alpha(self):
        source=Image.new('RGBA',(1,1),(128,169,95,73))
        self.assertIs(tint_diffuse(source,[255,255,255,255]),source)
        self.assertEqual(tint_diffuse(source,[128,255,0,255]).getpixel((0,0)),(61,169,0,73))

    def test_surface_seeds_keep_local_weight_changes_on_a_low_poly_mesh(self):
        positions = [(x, y, 0) for x in (-.15, -.08, 0, .08, .15) for y in (-.02, .02)]
        indices = []
        for row in range(0, len(positions)-2, 2):
            indices.extend((row, row+2, row+1, row+1, row+2, row+3))
        result = transferred_weights(positions, indices, positions,
                                     [[int(point[0]>0)] for point in positions],
                                     [[1]]*len(positions), [0, 1], 2)
        self.assertGreater(dict(result[0])[0], .83)
        self.assertGreater(dict(result[-1])[1], .83)
        for weights in result:
            self.assertAlmostEqual(sum(dict(weights).values()), 1, places=5)
        self.assertGreater(dict(result[4])[0], dict(result[6])[0])

    def test_close_opposing_legs_use_anatomical_sides_when_supported(self):
        references = [(-.12, 0, .08*i) for i in range(6)] + [(.12, 0, .08*i) for i in range(6)]
        references += [(-.015, 0, .24), (.015, 0, .24)]
        joints = [[0]]*6 + [[1]]*6 + [[0], [1]]
        positions = [(-.07, y, z) for y,z in ((0,.24),(.02,.24),(.014,.29))]
        baseline = transferred_weights(positions, [0,1,2], references, joints, [[1]]*14, [0,1], 2)
        result = transferred_weights(positions, [0,1,2], references, joints, [[1]]*14, [0,1], 2,
                                     bone_names=['SKEL_L_Calf','SKEL_R_Calf'])
        self.assertGreater(dict(baseline[0])[1], .15)
        self.assertLess(dict(result[0])[1], .04)
        # Orientation comes from the reference body, including a sideways custom ped.
        rotate = lambda points: [(-y, x, z) for x,y,z in points]
        rotated = transferred_weights(rotate(positions), [0,1,2], rotate(references), joints, [[1]]*14,
                                      [0,1], 2, bone_names=['LeftCalf','RightCalf'])
        self.assertLess(dict(rotated[0])[1], .04)

    def test_disconnected_vertices_and_duplicate_seams_keep_valid_weights(self):
        points = [(0,0,0),(.02,0,0),(0,.04,0),(0,.04,0),(.04,0,0),(.8,0,0)]
        report = {'sampleVertices':0, 'farVertices':0}
        rows = transferred_weights(points,[0,1,2,3,4,1],points[:2],[[0],[1]],[[1],[1]],[0,1],2,
                                   diagnostics=report)
        self.assertEqual(rows[2],rows[3])
        self.assertTrue(all(math.isfinite(value) for weights in rows for _,value in weights))
        self.assertEqual(report,{'sampleVertices':5,'farVertices':1})
        np.testing.assert_allclose([sum(value for _,value in row) for row in rows],1,atol=2e-6)

    def test_missing_helper_joints_follow_their_mapped_parent(self):
        target = ET.fromstring('''<Bones>
          <Item><Name>SKEL_ROOT</Name><Tag value="0"/></Item>
          <Item><Name>SKEL_L_Forearm</Name><Tag value="3"/></Item>
          <Item><Name>SKEL_L_Hand</Name><Tag value="4"/></Item>
        </Bones>''')
        source = [
            {'name':'SKEL_ROOT','tag':0,'parent':-1},
            {'name':'skel_l_forearm','tag':300,'parent':0},
            {'name':'ExtraForearmTwist','tag':99,'parent':1},
            {'name':'ExtraSleeveRoll','tag':100,'parent':2},
            {'name':'SKEL_L_Hand','tag':4,'parent':1},
            {'name':'MalformedLoop','tag':77,'parent':5},
        ]
        self.assertEqual(target_bone_mapping(source, list(target)), [0,1,1,1,2,0])

    def test_surface_projection_weights_face_interior_and_nearest_edges(self):
        reference = [(0,0,0),(1,0,0),(0,1,0),(0,0,1)]
        surface = RigSurface(reference, [0,1,2,0,0,3])
        faces, weights, squared, chosen = surface.closest(np.asarray([
            (.2,.3,.05), (.51,.51,0), (-.04,.2,0), (3,3,3)
        ], dtype=np.float32))
        np.testing.assert_array_equal(faces[:3],np.tile([0,1,2],(3,1)))
        np.testing.assert_array_equal(faces[3],[-1,-1,-1])
        np.testing.assert_allclose(weights[:3],[[.5,.2,.3],[0,.5,.5],[.8,0,.2]],atol=2e-6)
        np.testing.assert_allclose(squared[:3],[.05**2,.02**2/2,.04**2],atol=2e-6)
        self.assertTrue(np.isinf(chosen[3]))

    def test_sparse_reference_interpolates_inside_face_instead_of_stretching_to_corners(self):
        reference = [(0,0,0),(1,0,0),(0,1,0)]
        surface = RigSurface(reference,[0,1,2])
        points = [(.20,.20,.008)]
        baseline = dict(transferred_weights(points,[],reference,[[0],[1],[2]],[[1]]*3,[0,1,2],3)[0])
        report = {'sampleVertices':0, 'farVertices':0}
        fitted = dict(transferred_weights(points,[],reference,[[0],[1],[2]],[[1]]*3,[0,1,2],3,
                                          diagnostics=report,surface=surface)[0])
        self.assertGreater(baseline[0], .80)
        self.assertAlmostEqual(fitted[0], .60, delta=.025)
        self.assertAlmostEqual(fitted[1], .20, delta=.025)
        self.assertEqual(report['farVertices'],0)

    def test_continuous_skirt_uses_pelvis_without_pinching_two_legs_together(self):
        def tube(x, width, depth):
            angles=np.linspace(0,2*np.pi,32,endpoint=False)
            points=np.asarray([(x+width*np.cos(angle),depth*np.sin(angle),z)
                               for z in np.linspace(-.56,.075,9) for angle in angles])
            indices=[]
            for line in range(8):
                for col in range(32):
                    a=line*32+col
                    b=line*32+(col+1)%32
                    indices.extend((a,b,a+32,b,b+32,a+32))
            return points,np.asarray(indices)

        skirt,faces=tube(0,.227,.148)
        self.assertTrue(continuous_lower_panel(skirt,faces.reshape(-1,3)))
        left,left_faces=tube(-.11,.085,.096)
        right,right_faces=tube(.11,.085,.095)
        pants=np.vstack((left,right))
        pant_faces=np.concatenate((left_faces,right_faces+len(left)))
        self.assertFalse(continuous_lower_panel(pants,pant_faces.reshape(-1,3)))
        references=np.vstack((pants,np.asarray([(0,0,.09),(.1,0,.09),(-.1,0,.09)])))
        joints=[[1]]*len(left)+[[2]]*len(right)+[[0]]*3
        diagnostics={'sampleVertices':0,'farVertices':0}
        report=transferred_weights(skirt,faces,references,joints,[[1]]*len(references),[0,1,2],3,
                                   bone_names=['SKEL_Pelvis','SKEL_L_Thigh','SKEL_R_Thigh'],
                                   diagnostics=diagnostics,protect_panels=True)
        self.assertTrue(diagnostics['continuousLowerPanel'])
        self.assertGreater(dict(report[8])[0],.65)
        self.assertGreater(dict(report[0])[2],.45)


if __name__ == '__main__':
    unittest.main()
