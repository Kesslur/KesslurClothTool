import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

import numpy as np

from glove_body import _clip_geometry, _closed_cuff, _expand_aperture, _stock_body
from native_tools import geometry_rows


class GloveBodyTests(unittest.TestCase):
    def setUp(self):
        self.centre = np.zeros(3)
        self.normal = np.array([1., 0, 0])
        self.basis = np.array([[0, 0], [1., 0], [0, 1.]])
        angles = np.linspace(0, 2*np.pi, 40, endpoint=False)
        self.directions = np.column_stack((np.cos(angles), np.sin(angles)))

    def opening(self, radius):
        points = self.directions*radius
        return np.stack((points, np.roll(points, -1, axis=0)), axis=1)

    def test_opening_expands_to_stock_fit_without_moving_distal_vertices(self):
        lip = self.directions@self.basis.T*.012
        far_lip = lip+.06*self.normal
        points = np.concatenate((lip, far_lip))
        opening = self.centre, self.normal, self.basis, lip
        fitted = _expand_aperture(points, opening, np.zeros(2), self.opening(.03))
        np.testing.assert_allclose(np.linalg.norm(fitted[:len(lip)], axis=1), .0298, atol=.00005)
        np.testing.assert_array_equal(fitted[len(lip):], far_lip)

    def test_closed_cuff_uses_first_complete_section(self):
        rings = self.directions@self.basis.T*.03
        start = rings - .033*self.normal
        end = rings + .07*self.normal
        following = np.roll(np.arange(len(start)), -1)
        strip = np.concatenate((np.stack((start, end, end[following]), axis=1),
                                np.stack((start, end[following], start[following]), axis=1)))
        caps = np.concatenate((np.stack((start, start[following], np.tile(-.033*self.normal, (len(start), 1))), axis=1),
                               np.stack((end, end[following], np.tile(.07*self.normal, (len(end), 1))), axis=1)))

        centre, axis, basis, rim = _closed_cuff(self.centre, self.normal, np.concatenate((strip, caps)))

        self.assertAlmostEqual(float(centre@axis), -.032)
        radii = np.linalg.norm((rim-centre)@basis, axis=1)
        self.assertTrue(np.all((.0298 < radii) & (radii <= .030001)))
        self.assertIsNone(_closed_cuff(self.centre, self.normal, strip[:len(start)//2]))

    @patch('glove_body._load_stock_body')
    def test_explicit_arms_cut_is_used_without_a_full_chest(self, load):
        cut = ({'value': 0}, 'uppr_000_r.ydd', ET.Element('Item'), [], None)
        load.return_value = cut

        self.assertIs(_stock_body({'bodyParts': {'male': {'uppr': 15}}}, 'male', 0), cut)
        load.assert_called_once_with('male', 0)

    @patch('glove_body._load_stock_body', return_value=None)
    def test_unavailable_explicit_cut_does_not_fall_back(self, load):
        with self.assertRaisesRegex(ValueError, 'chosen arms and torso style'):
            _stock_body({}, 'male', 3)
        load.assert_called_once_with('male', 3)

    def test_wrist_cut_keeps_native_uv_and_normalized_weights(self):
        geometry = ET.fromstring("""<Item>
          <ShaderIndex value="1" />
          <VertexBuffer>
            <Layout>
              <Position /><BlendWeights /><BlendIndices /><Normal /><Colour0 /><TexCoord0 />
            </Layout>
            <Data>
              -0.1 -0.01 0 255 0 0 0 1 0 0 0 0 0 1 255 255 255 255 .5 .2
              -0.1 0.01 0 255 0 0 0 1 0 0 0 0 0 1 255 255 255 255 .5 .8
               0.1 0 0 255 0 0 0 2 0 0 0 0 0 1 255 255 255 255 .8 .5
            </Data>
          </VertexBuffer>
          <IndexBuffer><Data>0 1 2</Data></IndexBuffer>
        </Item>""")
        original, layout = geometry_rows(geometry)
        plane = (self.centre, self.normal, self.basis, self.opening(.03))

        remaining, _ = _clip_geometry(geometry, [plane], shader_offset=3)

        self.assertEqual(geometry.find('ShaderIndex').get('value'), '4')
        rows, _ = geometry_rows(geometry)
        self.assertEqual(rows[:2], original[:2])
        self.assertEqual(len(rows), 4)
        self.assertTrue(np.all(remaining[:, 0] <= 0))
        uv, weights = layout['TexCoord0'], layout['BlendWeights']
        self.assertEqual(sorted(row[uv:uv+2] for row in rows[2:]), [[.65, .35], [.65, .65]])
        self.assertTrue(all(sum(row[weights:weights+4]) == 255 for row in rows))
