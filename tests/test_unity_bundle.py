from io import BytesIO
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import unity_bundle


class UnityBundleTests(unittest.TestCase):
    def bundle(self, filename):
        fixture = Path(__file__).with_name('fixtures') / filename
        payloads = {}

        def store(name, data):
            payloads[name] = data
            return {'name': name}

        result = unity_bundle.convert(fixture, {'name': fixture.name}, store)
        self.assertEqual(result['warnings'], [])
        self.assertEqual(len(result['assets']), 1)
        name = result['assets'][0]['name']
        glb = payloads[name]
        self.assertEqual(glb[:4], b'glTF')
        json_size = struct.unpack_from('<I', glb, 12)[0]
        return name, json.loads(glb[20:20 + json_size]), glb[28 + json_size:]

    def import_jacket(self, filename):
        name, gltf, binary = self.bundle(filename)
        self.assertEqual(name, 'Field Jacket.glb')
        return gltf, binary

    def test_embedded_source_weights_and_bind_pose_reach_the_gltf(self):
        name, gltf, binary = self.bundle('weighted-jacket-unity.bundle')
        self.assertEqual(name, 'Original Weighted Jacket.glb')
        skin = gltf['skins'][gltf['nodes'][0]['skin']]
        nodes = gltf['nodes']
        self.assertEqual([nodes[index]['name'] for index in skin['joints']],
                         ['Hips','RightArm','RightForearm','RightHand','LeftArm','LeftForearm','LeftHand'])
        hips, right, forearm, hand, left, *_ = skin['joints']
        self.assertEqual(nodes[hips]['children'], [right,left])
        self.assertEqual(nodes[right]['children'], [forearm])
        self.assertEqual(nodes[forearm]['children'], [hand])
        attributes = gltf['meshes'][0]['primitives'][0]['attributes']

        def rows(accessor, format_):
            view = gltf['bufferViews'][gltf['accessors'][accessor]['bufferView']]
            start = view['byteOffset']
            return list(struct.iter_unpack(format_,binary[start:start+view['byteLength']]))

        inverse = rows(skin['inverseBindMatrices'],'<16f')
        for actual, expected in zip(inverse[1][12:15],(.20,-1.42,.04),strict=True):
            self.assertAlmostEqual(actual, expected)
        self.assertAlmostEqual(inverse[-1][8],math.sin(.37))
        self.assertAlmostEqual(nodes[skin['joints'][-1]]['matrix'][8],-math.sin(.37))
        self.assertEqual(rows(attributes['JOINTS_0'],'<4H')[160], (0,2,0,0))
        weights = rows(attributes['WEIGHTS_0'],'<4f')
        self.assertEqual(len(weights), 672)
        self.assertTrue(all(abs(sum(row)-1)<1e-6 for row in weights))
        self.assertEqual(len(gltf['images']),2)

    def test_missing_armature_still_provides_mesh_and_both_maps(self):
        _, gltf, _ = self.bundle('missing-armature-unity.bundle')
        self.assertNotIn('skins',gltf)
        attributes = gltf['meshes'][0]['primitives'][0]['attributes']
        self.assertNotIn('JOINTS_0',attributes)
        self.assertEqual(gltf['accessors'][attributes['POSITION']]['count'],672)
        self.assertEqual(len(gltf['images']),2)

    def test_authored_reference_requires_the_original_vertex_positions(self):
        fixture = Path(__file__).with_name('fixtures') / 'weighted-jacket-unity.bundle'
        payloads = {}

        def store(name, data):
            payloads[name] = data
            return {'name': name}

        unity_bundle.convert(fixture, {'name': fixture.name}, store)
        name, original = next(iter(payloads.items()))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / name
            path.write_bytes(original)
            reference = unity_bundle.authored_reference(fixture, path, name)
            self.assertIsNotNone(reference)
            self.assertEqual(reference['bones'][2]['name'], 'RightForearm')
            self.assertEqual(reference['bones'][2]['parent'], 1)
            self.assertEqual(len(reference['joints']), 672 * 4)
            self.assertEqual(reference['joints'][160*4:161*4], [0, 2, 0, 0])
            self.assertAlmostEqual(sum(reference['weights'][160*4:161*4]), 1)
            self.assertIsNone(unity_bundle.authored_reference(fixture, path, 'Another Jacket'))

            json_size = struct.unpack_from('<I', original, 12)[0]
            gltf = json.loads(original[20:20 + json_size])
            position = gltf['meshes'][0]['primitives'][0]['attributes']['POSITION']
            view = gltf['bufferViews'][gltf['accessors'][position]['bufferView']]
            modified = bytearray(original)
            start = 28 + json_size + view.get('byteOffset', 0)
            struct.pack_into('<f', modified, start, 12.0)
            path.write_bytes(modified)
            self.assertIsNone(unity_bundle.authored_reference(fixture, path, name))

    def test_version_23_inline_type_trees_import_a_textured_jacket(self):
        gltf, binary = self.import_jacket('field-jacket-unity-6000.5.7f1.bundle')
        primitive = gltf['meshes'][0]['primitives'][0]
        self.assertEqual(gltf['accessors'][primitive['indices']]['count'], 960)
        self.assertEqual(gltf['accessors'][primitive['attributes']['POSITION']]['count'], 221)
        material = gltf['materials'][primitive['material']]
        maps = (
            (material['pbrMetallicRoughness']['baseColorTexture'], (110, 118, 74)),
            (material['normalTexture'], (128, 131, 255)),
        )
        for texture, pixel in maps:
            image_record = gltf['images'][gltf['textures'][texture['index']]['source']]
            view = gltf['bufferViews'][image_record['bufferView']]
            start = view['byteOffset']
            with Image.open(BytesIO(binary[start:start + view['byteLength']])) as image:
                self.assertEqual(image.size, (128, 128))
                self.assertEqual(image.convert('RGB').getpixel((4, 20)), pixel)

    def test_skinned_renderer_preserves_local_rotation_and_parent_translation(self):
        self.assert_upright_rotation('field-jacket-rotated.bundle')

    def test_z_up_binding_corrects_an_identity_renderer(self):
        self.assert_upright_rotation('field-jacket-bind-rotated.bundle')

    def test_y_up_binding_uses_the_authored_orientation(self):
        gltf, _ = self.import_jacket('field-jacket-bind-upright.bundle')
        self.assertFalse(any('rotation' in node for node in gltf['nodes']))

    def test_bundle_import_keeps_the_highest_detail_per_group_and_named_family(self):
        fixture = Path(__file__).with_name('fixtures') / 'field-jacket-lods.bundle'
        result = unity_bundle.convert(fixture, {'name': fixture.name}, lambda name, _data: {'name': name})
        self.assertEqual(result['warnings'], [])
        self.assertEqual([asset['name'] for asset in result['assets']], [
            'Field Jacket detailed.glb', 'Field Jacket patch.glb',
            'Field Jacket Cuffs_LOD1.glb', 'Field Jacket Lining_LOD3.glb',
        ])

    def assert_upright_rotation(self, filename):
        gltf, _ = self.import_jacket(filename)
        scene = gltf['scenes'][0]
        self.assertTrue(scene['extras']['clothToolUnityBundle'])
        parent = gltf['nodes'][scene['nodes'][0]]
        for actual, expected in zip(parent['translation'], (-.1, .02, .05), strict=True):
            self.assertAlmostEqual(actual, expected)
        renderer = gltf['nodes'][parent['children'][0]]
        self.assertAlmostEqual(renderer['rotation'][0], -math.sqrt(.5))
        self.assertAlmostEqual(renderer['rotation'][3], math.sqrt(.5))
        self.assertEqual(gltf['nodes'][renderer['children'][0]]['mesh'], 0)


if __name__ == '__main__':
    unittest.main()
