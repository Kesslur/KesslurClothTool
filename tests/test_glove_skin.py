import unittest
import xml.etree.ElementTree as ET

from glove_skin import apply_donor_skin
from native_tools import geometry_rows


def geometry(shader, faces):
    points = [(0, 0), (.01, 0), (0, .01)]
    rows = []
    for height, joint, uv in faces:
        for x, y in points:
            rows.append(f'{x} {y} {height} 255 0 0 0 {joint} 0 0 0 {uv} {uv}')
    data = '\n'+'\n'.join(rows)+'\n'
    indices = ' '.join(map(str, range(len(rows))))
    return f"""
        <DrawableModelsHigh><Item><Geometries><Item>
          <ShaderIndex value="{shader}" />
          <BoneIDs>1, 0</BoneIDs>
          <VertexBuffer><Layout><Position/><BlendWeights/><BlendIndices/><TexCoord0/></Layout>
            <Data>{data}</Data>
          </VertexBuffer>
          <IndexBuffer><Data>{indices}</Data></IndexBuffer>
        </Item></Geometries></Item></DrawableModelsHigh>"""


class GloveSkinTests(unittest.TestCase):
    def test_retained_fingertip_projects_to_its_own_finger(self):
        stock = ET.fromstring('<Item>'+geometry(2, [(0, 0, .2), (.01, 1, .8)])+'</Item>')
        bones = '<Skeleton><Bones><Item><Name>SKEL_L_Finger12</Name></Item>' \
                '<Item><Name>SKEL_L_Finger22</Name></Item></Bones></Skeleton>'
        glove = ET.fromstring('<Item>'+bones+geometry(3, [(.009, 0, .5)])+'</Item>')
        query = glove.find('DrawableModelsHigh/Item/Geometries/Item')
        before, columns = geometry_rows(query)
        apply_donor_skin(glove, stock, 7, {3})
        after, _ = geometry_rows(query)
        self.assertEqual(query.find('ShaderIndex').get('value'), '9')
        uv = columns['TexCoord0']
        self.assertEqual([r[:uv] for r in after], [r[:uv] for r in before])
        self.assertEqual([r[uv:uv+2] for r in after], [[.2,.2]]*3)
