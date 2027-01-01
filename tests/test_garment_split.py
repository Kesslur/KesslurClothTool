from collections import Counter
import math
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from garment_split import partition_drawable
from native_assets import vertex_text
from native_tools import geometries


def synthetic_drawable(part, *, continuous=False):
    root = ET.Element('DrawableDictionary')
    drawable = ET.SubElement(root, 'Item')
    skeleton = ET.SubElement(ET.SubElement(drawable, 'Skeleton'), 'Bones')
    joints = [('SKEL_Pelvis', (0, 0, 0))]
    for side, sign in [('L', 1), ('R', -1)]:
        if part == 'hands':
            joints.extend([(f'SKEL_{side}_Forearm', (sign*.25, 0, .30)),
                           (f'SKEL_{side}_Hand', (sign*.50, 0, .30))])
        else:
            joints.extend([(f'SKEL_{side}_Calf', (sign*.15, 0, -.48)),
                           (f'SKEL_{side}_Foot', (sign*.15, 0, -.87))])
    for name, point in joints:
        bone = ET.SubElement(skeleton, 'Item')
        ET.SubElement(bone, 'Name').text = name
        ET.SubElement(bone, 'ParentIndex', value='-1')
        ET.SubElement(bone, 'Translation', dict(zip('xyz', map(str, point))))
    for level, width in [('High', 12), ('Medium', 5)]:
        model = ET.SubElement(ET.SubElement(drawable, 'DrawableModels'+level), 'Item')
        geos = ET.SubElement(model, 'Geometries')
        geo = ET.SubElement(geos, 'Item')
        ET.SubElement(geo, 'ShaderIndex', value='5')
        ET.SubElement(geo, 'BoneIDs').text = '0 1 2 3 4'
        for label in ('BoundingBoxMin', 'BoundingBoxMax'):
            ET.SubElement(geo, label)
        buf = ET.SubElement(geo, 'VertexBuffer')
        layout = ET.SubElement(buf, 'Layout')
        for label in ('Position', 'BlendWeights', 'BlendIndices', 'Normal', 'TexCoord0'):
            ET.SubElement(layout, label)
        vertices = []
        indices = []
        for side, sign in enumerate((1, -1)):
            proximal = len(vertices)
            for piece in ('cloth', 'end'):
                start = len(vertices)
                for cuff, level_ in enumerate(([-.16, -.05, .02] if piece=='cloth' else [.02, .09, .14])):
                    for slot in range(width):
                        angle = 2*math.pi*slot/width
                        a, b = math.cos(angle)*.035, math.sin(angle)*.035
                        if part == 'hands':
                            x, y, z = sign*(.50+level_), a, .30+b
                        else:
                            x, y, z = sign*.15+a, b, -.87-level_
                        # Share the exact cuff positions and cuff weights
                        # while using separate UV indices for its two sides.
                        bone = 2+side*2 if piece=='end' or cuff==2 else 1+side*2
                        vertices.append((x, y, z, 255, 0, 0, 0, bone, 0, 0, 0,
                                         0, 1, 0, slot/width, cuff/2))
                for row in range(2):
                    for i in range(width):
                        a = start + row*width + i
                        b = start + row*width + (i+1)%width
                        indices.extend((a, b, b+width, a, b+width, a+width))
                if continuous and piece=='end' and side==0:
                    indices.extend((start, start+1, proximal+2*width))
        ET.SubElement(buf, 'Data').text = '\n'.join(' '.join(map(str, row)) for row in vertices)
        ET.SubElement(ET.SubElement(geo, 'IndexBuffer'), 'Data').text = ' '.join(map(str, indices))
    return ET.ElementTree(root)


def face_rows(path):
    faces = Counter()
    points = set()
    for key, geo in geometries(ET.parse(path)):
        rows = [tuple(row.split()) for row in vertex_text(geo).strip().splitlines()]
        points.update((key[1], *row[:3]) for row in rows)
        indices = [int(index) for index in geo.findtext('IndexBuffer/Data').split()]
        for i in range(0, len(indices), 3):
            faces[key[1], geo.find('ShaderIndex').get('value'), tuple(rows[j] for j in indices[i:i+3])] += 1
    return faces, points


class GarmentSplitTests(unittest.TestCase):
    def test_existing_cuff_seams_conserve_all_triangle_rows_and_lods(self):
        for part in ('hands', 'shoes'):
            with self.subTest(part=part), tempfile.TemporaryDirectory() as directory:
                source, retained, separate = (Path(directory)/name for name in ('source.xml', 'garment.xml', 'part.xml'))
                synthetic_drawable(part).write(source)
                result = partition_drawable(source, retained, separate, part)
                original, _ = face_rows(source)
                cloth, cloth_points = face_rows(retained)
                extremity, extremity_points = face_rows(separate)
                self.assertEqual(result['cutTriangles'], 0)
                self.assertEqual(result['retainedTriangles'], sum(cloth.values()))
                self.assertEqual(result['separatedTriangles'], sum(extremity.values()))
                self.assertEqual(original, cloth + extremity)
                self.assertEqual(len(cloth_points & extremity_points), 2*(12+5))

    def test_connected_geometry_requires_distinct_source_seams(self):
        with tempfile.TemporaryDirectory() as directory:
            source, retained, separate = (Path(directory)/name for name in ('source.xml', 'garment.xml', 'part.xml'))
            synthetic_drawable('hands', continuous=True).write(source)
            with self.assertRaisesRegex(ValueError, 'source mesh seams'):
                partition_drawable(source, retained, separate, 'hands')
            self.assertFalse(retained.exists())
            self.assertFalse(separate.exists())
