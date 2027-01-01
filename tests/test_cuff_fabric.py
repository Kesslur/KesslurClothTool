import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import native_assets as native
import numpy as np
from PIL import Image

from garment_cuff_fabric import derive_cuff_fabric


class CuffFabricTests(unittest.TestCase):
    def setUp(self):
        self.drawable = ET.fromstring("""<Item>
          <ShaderGroup>
            <TextureDictionary>
              <Item><Name>fabric</Name><FileName>fabric.dds</FileName></Item>
            </TextureDictionary>
            <Shaders><Item><Parameters>
              <Item name="DiffuseSampler"><Name>fabric</Name></Item>
            </Parameters></Item></Shaders>
          </ShaderGroup>
        </Item>""")
        self.geometry = ET.fromstring("""<Item>
          <ShaderIndex value="0" />
          <VertexBuffer><Layout><Position /><TexCoord0 /></Layout><Data>
            -.06 0 .04 .25 .2
            .06 0 .04 .75 .2
            .06 0 .23 .75 .8
            -.06 0 .23 .25 .8
          </Data></VertexBuffer>
          <IndexBuffer><Data>0 1 2 0 2 3</Data></IndexBuffer>
        </Item>""")
        self.rim = np.array([[-.06, -.03, 0], [-.06, .03, 0], [.06, .03, 0], [.06, -.03, 0]])
        self.down = np.array([0, 0, -1])

    def test_crop_stays_in_the_source_surface_and_preserves_physical_scale(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            self.write_atlas(folder/'fabric.dds', 256, (40, 120, 60))
            self.write_atlas(folder/'different-resolution.dds', 512, (40, 60, 150))
            seam = (self.geometry, self.rim, self.down)

            fabric = derive_cuff_fabric(self.drawable, folder, [seam])
            self.assertIsNotNone(fabric)
            self.assertEqual(fabric.sampler, 'fabric')
            self.assertGreater(fabric.metres, .09)
            self.assertLess(fabric.metres, .121)
            left, top, right, bottom = fabric.box
            self.assertGreater(left, .25)
            self.assertGreater(top, .2)
            self.assertLess(right, .75)
            self.assertLess(bottom, .8)
            self.assertAlmostEqual((right-left)*.24, (bottom-top)*(.19/.6), delta=.001)
            self.assertLess(np.asarray(fabric.image)[:, :, 0].max(), 80)

            variant = fabric.variant(folder/'different-resolution.dds')
            self.assertEqual(variant.size, fabric.image.size)
            self.assertGreater(np.asarray(variant)[:, :, 2].mean(), 125)
            self.assertLess(np.asarray(variant)[:, :, 0].max(), 80)
            self.assertEqual(fabric.image.tobytes(), derive_cuff_fabric(self.drawable, folder, [seam]).image.tobytes())

    def test_missing_or_degenerate_source_has_no_fabric(self):
        seam = (self.geometry, self.rim, self.down)
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            self.assertIsNone(derive_cuff_fabric(self.drawable, folder, [seam]))
            self.write_atlas(folder/'fabric.dds', 256, (40, 120, 60))
            self.geometry.find('VertexBuffer/Data').text = '0 0 .1 .5 .5\n.05 0 .1 .5 .5\n.05 0 .12 .5 .5'
            self.geometry.find('IndexBuffer/Data').text = '0 1 2'
            self.assertIsNone(derive_cuff_fabric(self.drawable, folder, [seam]))

    def write_atlas(self, path, size, colour):
        atlas = np.zeros((size, size, 4), dtype=np.uint8)
        atlas[:] = (255, 0, 0, 255)
        x0, x1, y0, y1 = int(size*.25), int(size*.75), int(size*.2), int(size*.8)
        y, x = np.ogrid[y0:y1, x0:x1]
        variation = (((x//(size//32) + y//(size//32))%2)*12).astype(np.uint8)
        atlas[y0:y1, x0:x1, :3] = np.asarray(colour) + variation[:, :, None]
        path.write_bytes(native.dds_with_mips(Image.fromarray(atlas), 'DXT1')[0])
