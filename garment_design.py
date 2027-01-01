"""Editing and removing independent embedded garment design layers."""
from pathlib import Path
import copy
import math
import re
import uuid
import xml.etree.ElementTree as ET

from PIL import Image

import native_assets as native
from studio_native import put_image

DESIGN_PREFIX = 'cr_design_'
PROJECTED_PREFIX = 'cr_design_proj_'
LODS = ('High', 'Medium', 'Low', 'VeryLow')
ATLAS_SIZE = 1024
NORMAL_OFFSET = 0.0006
MAX_PROJECTED_LIFT = 0.004501


def geometry_target(root, target):
    if not isinstance(target, dict):
        raise ValueError('Choose a native garment surface before adding a design.')
    geometry = target.get('geometry')
    lod = target.get('lod')
    if (not isinstance(geometry, list) or len(geometry) != 3
            or any(type(index) is not int or index < 0 for index in geometry)
            or lod not in LODS):
        raise ValueError('Choose a native garment surface before adding a design.')
    di, mi, gi = geometry
    try:
        drawable = root.findall('Item')[di]
        model = drawable.findall(f'DrawableModels{lod}/Item')[mi]
        geometries = model.find('Geometries')
        selected = geometries.findall('Item')[gi]
        shader_group = drawable.find('ShaderGroup')
        shaders = shader_group.find('Shaders')
        shader_index = native.integer(selected, 'ShaderIndex', -1)
        if shader_index < 0:
            raise IndexError
        shader = shaders.findall('Item')[shader_index]
    except (IndexError, AttributeError):
        raise ValueError('This garment surface is no longer available. Select it again.') from None
    if native.is_garment_design(shader.findtext("Parameters/Item[@name='DiffuseSampler']/Name")):
        raise ValueError('Choose the garment surface under the design.')
    if selected.find('VertexBuffer/Layout/TexCoord0') is None or not native.vertex_text(selected).strip():
        raise ValueError('This garment surface has no editable texture coordinates.')
    return geometries, selected, shader_group, shaders, shader


def describe(root, source, body):
    geometry_target(root, body)
    return {
        'target': {'geometry': body['geometry'], 'lod': body['lod'], 'model': source['id']},
        'width': ATLAS_SIZE,
        'height': ATLAS_SIZE,
        'source': 'overlay',
    }


def read_art(path):
    with Image.open(path) as image:
        if image.format != 'PNG':
            raise ValueError('Upload a PNG design with a transparent background.')
        if min(image.size) < 1 or max(image.size) > 4096:
            raise ValueError('Design images can be at most 4096 pixels per side.')
        design = image.convert('RGBA')
    if not design.getchannel('A').getbbox():
        raise ValueError('The design has no visible artwork.')
    return design


def lod_geometries(root, lod):
    return root.findall(f'./Item/DrawableModels{lod}/Item/Geometries/Item')


def vertex_layout(selected, edited_positions):
    source_rows = native.vertex_text(selected).strip().splitlines()
    channels = {}
    stride = 0
    for channel in selected.find('VertexBuffer/Layout'):
        width = 2 if channel.tag.startswith('TexCoord') else native.WIDTHS.get(channel.tag, 4)
        channels[channel.tag] = slice(stride, stride + width)
        stride += width
    if 'Position' not in channels or 'Normal' not in channels:
        raise ValueError('This surface needs vertex positions and normals before a design can be added.')
    if edited_positions is not None and len(edited_positions) != len(source_rows) * 3:
        raise ValueError('Saved vertex edits do not match this surface. Reload it before adding a design.')
    return source_rows, channels, stride


def offset_normal(normal):
    length = math.hypot(*normal) or 1
    direction = [value / length for value in normal]
    return direction, [value * NORMAL_OFFSET for value in direction]


def overlay_geometry(selected, shader_index, rows, indices, position):
    clone = copy.deepcopy(selected)
    native.vertex_data(clone).text = '\n' + '\n'.join(' '.join(format(float(value), '.9g') for value in row) for row in rows) + '\n'
    clone.find('ShaderIndex').set('value', str(shader_index))
    clone.find('IndexBuffer/Data').text = ' '.join(map(str, indices))
    for label, bound in (('BoundingBoxMin', min), ('BoundingBoxMax', max)):
        child = clone.find(label)
        if child is not None:
            for axis, name in enumerate('xyz'):
                child.set(name, str(bound(row[position.start + axis] for row in rows)))
    return clone


def clone_triangles(selected, triangles, shader_index, edited_positions):
    indices = [int(index) for index in selected.findtext('IndexBuffer/Data', '').split()]
    triangle_count = len(indices) // 3
    if triangle_count == 0:
        raise ValueError('This garment surface contains no triangles.')
    if triangles is None:
        triangles = range(triangle_count)
    elif (not isinstance(triangles, list) or not triangles
          or len(triangles) > triangle_count
          or any(type(index) is not int or not 0 <= index < triangle_count for index in triangles)):
        raise ValueError('Select the garment surface again. Some design triangles are unavailable.')
    filtered = [index for triangle in sorted(set(triangles)) for index in indices[triangle * 3:triangle * 3 + 3]]
    vertices = sorted(set(filtered))
    source_rows, channels, stride = vertex_layout(selected, edited_positions)
    if vertices[0] < 0 or vertices[-1] >= len(source_rows):
        raise ValueError('This garment has invalid geometry indices.')
    rows = []
    overlay_edits = [] if edited_positions is not None else None
    position, normal = channels['Position'], channels['Normal']
    for index in vertices:
        row = native.numbers(source_rows[index])
        if len(row) != stride:
            raise ValueError('This surface uses an unsupported vertex format.')
        _, delta = offset_normal(row[normal])
        row[position] = [value + movement for value, movement in zip(row[position], delta)]
        if overlay_edits is not None:
            overlay_edits.extend(value + movement for value, movement in zip(edited_positions[index * 3:index * 3 + 3], delta))
        rows.append(row)
    by_index = {old: new for new, old in enumerate(vertices)}
    clone = overlay_geometry(selected, shader_index, rows, (by_index[index] for index in filtered), position)
    return clone, overlay_edits, len(filtered) // 3


def projection_vertex(value):
    if not isinstance(value, dict):
        raise ValueError('Invalid design placement coordinates.')
    weights, uv = value.get('weights'), value.get('uv')
    for values, width in ((weights, 3), (uv, 2)):
        if (not isinstance(values, list) or len(values) != width
                or any(type(q) not in (int, float) or not -0.00001 <= q <= 1.00001 for q in values)):
            raise ValueError('Invalid design placement coordinates.')
    if not math.isclose(sum(weights), 1, abs_tol=0.00001):
        raise ValueError('Invalid design placement coordinates.')
    lift = value.get('lift', [0, 0, 0])
    if (not isinstance(lift, list) or len(lift) != 3
            or any(type(q) not in (int, float) or not -MAX_PROJECTED_LIFT <= q <= MAX_PROJECTED_LIFT for q in lift)
            or math.hypot(*lift) > MAX_PROJECTED_LIFT):
        raise ValueError('Invalid design placement offset.')
    weights = [max(0, min(1, value)) for value in weights]
    total = sum(weights)
    return [value / total for value in weights], [max(0, min(1, value)) for value in uv], lift


def projected_skin(corners, barycentric, joint_slice, weight_slice):
    influences = {}
    for corner, factor in zip(corners, barycentric):
        indices = corner[joint_slice]
        weights = corner[weight_slice]
        if indices[2] == 255:
            raise ValueError('This flexible cloth surface cannot use a projected design.')
        for joint, weight in zip(indices, weights):
            if weight and factor:
                influences[joint] = influences.get(joint, 0.0) + weight * factor
    if not influences:
        return corners[0][joint_slice], corners[0][weight_slice]
    ranked = sorted(influences.items(), key=lambda pair: (-pair[1], pair[0]))[:4]
    indices = [joint for joint, weight in ranked]
    total = sum(weight for joint, weight in ranked)
    weights = [round(weight / total * 255) for joint, weight in ranked]
    weights[0] += 255 - sum(weights)
    return indices + [0] * (4 - len(indices)), weights + [0] * (4 - len(weights))


def interpolate(rows, weights):
    return [sum(value * weight for value, weight in zip(column, weights)) for column in zip(*rows)]


def project_triangles(selected, faces, shader_index, edited_positions):
    indices = [int(index) for index in selected.findtext('IndexBuffer/Data', '').split()]
    if not isinstance(faces, list) or not faces or len(faces) > 16000:
        raise ValueError('Select an area of the garment to place the design.')
    source_rows, channels, stride = vertex_layout(selected, edited_positions)
    position, normal, uv_channel = (channels[key] for key in ('Position', 'Normal', 'TexCoord0'))
    joint_slice, weight_slice = (channels.get(key) for key in ('BlendIndices', 'BlendWeights'))
    colors = [channels[key] for key in ('Colour0', 'Colour1') if key in channels]
    rows, triangles, decoded = [], [], {}
    overlay_edits = [] if edited_positions is not None else None

    # Signed barycentric area preserves source winding regardless of camera position.
    def area(a, b, c):
        x, y = a[0][1:]
        bx, by = b[0][1:]
        cx, cy = c[0][1:]
        return (bx - x) * (cy - y) - (by - y) * (cx - x)

    for face in faces:
        if not isinstance(face, dict):
            raise ValueError('Invalid design placement face.')
        triangle, vertices = face.get('triangle'), face.get('vertices')
        if (type(triangle) is not int or not 0 <= triangle < len(indices) // 3
                or not isinstance(vertices, list) or not 3 <= len(vertices) <= 16):
            raise ValueError('Select the garment surface again. Some design triangles are unavailable.')
        polygon = [projection_vertex(vertex) for vertex in vertices]
        fan = [(0, i, i + 1) for i in range(1, len(polygon) - 1)
               if abs(area(polygon[0], polygon[i], polygon[i + 1])) > 1e-10]
        if not fan:
            continue
        if len(rows) + len(vertices) > 65535:
            raise ValueError('The design covers too many faces. Place a smaller design.')
        corners = indices[triangle * 3:triangle * 3 + 3]
        if min(corners) < 0 or max(corners) >= len(source_rows):
            raise ValueError('This garment has invalid geometry indices.')
        for index in corners:
            if index not in decoded:
                row = native.numbers(source_rows[index])
                if len(row) != stride:
                    raise ValueError('This surface uses an unsupported vertex format.')
                decoded[index] = row
        base = [decoded[index] for index in corners]
        positions = [edited_positions[index * 3:index * 3 + 3] for index in corners] if overlay_edits is not None else None
        first = len(rows)
        for (a, b, c) in fan:
            triangles.extend((first + a, first + b, first + c) if area(polygon[a], polygon[b], polygon[c]) > 0
                             else (first + a, first + c, first + b))
        for weights, uv, lift in polygon:
            row = interpolate(base, weights)
            row[normal], delta = offset_normal(row[normal])
            delta = [offset + movement for offset, movement in zip(delta, lift)]
            row[position] = [value + move for value, move in zip(row[position], delta)]
            row[uv_channel] = uv
            for channel in colors:
                row[channel] = [round(value) for value in row[channel]]
            if joint_slice is not None and weight_slice is not None:
                row[joint_slice], row[weight_slice] = projected_skin(base, weights, joint_slice, weight_slice)
            if overlay_edits is not None:
                overlay_edits.extend(value + move for value, move in zip(interpolate(positions, weights), delta))
            rows.append(row)
    if not triangles:
        raise ValueError('No garment faces were covered by this design.')
    return overlay_geometry(selected, shader_index, rows, triangles, position), overlay_edits, len(triangles) // 3


def append_shader(shaders, name, base, projected=False):
    shader = ET.SubElement(shaders, 'Item')
    ET.SubElement(shader, 'Name').text = 'ped_alpha'
    ET.SubElement(shader, 'FileName').text = 'ped_alpha.sps'
    ET.SubElement(shader, 'RenderBucket', value='1')
    parameters = ET.SubElement(shader, 'Parameters')
    diffuse = ET.SubElement(parameters, 'Item', name='DiffuseSampler', type='Texture')
    ET.SubElement(diffuse, 'Name').text = name
    # Projected artwork has its own UVs. Only older layers share the underlying maps' UVs.
    ET.SubElement(parameters, 'Item', name='TextureSamplerDiffPal', type='Texture')
    for sampler in ('BumpSampler', 'SpecSampler'):
        node = ET.SubElement(parameters, 'Item', name=sampler, type='Texture')
        original = base.findtext(f"Parameters/Item[@name='{sampler}']/Name")
        if original and not projected:
            ET.SubElement(node, 'Name').text = original
    defaults = (
        ('umGlobalParams', ('0.0025', '0.0025', '7', '7')),
        ('envEffFatThickness', ('25', '25', '0', '0')),
        ('specularIntensityMult', ('0.125', '0', '0', '0')),
        ('specularFalloffMult', ('100', '0', '0', '0')),
        ('specularFresnel', ('0.97', '0', '0', '0')),
        ('bumpiness', ('1', '0', '0', '0')),
        ('detailSettings', ('0', '0', '24', '0')),
        ('StubbleControl', ('2', '0.6', '0', '0')),
    )
    for parameter, values in defaults:
        original = base.find(f"Parameters/Item[@name='{parameter}']")
        if original is not None and original.get('type') == 'Vector':
            parameters.append(copy.deepcopy(original))
        else:
            ET.SubElement(parameters, 'Item', name=parameter, type='Vector', **dict(zip('xyzw', values)))


def layers_named(root, name):
    for drawable in root.findall('Item'):
        dictionary = drawable.find('ShaderGroup/TextureDictionary')
        if dictionary is not None:
            for texture in dictionary.findall('Item'):
                if texture.findtext('Name') == name:
                    yield drawable, dictionary, texture


def add(tree, source, item, body, folder, path):
    root = tree.getroot()
    target = body.get('target')
    surfaces = body.get('surfaces')
    projected = surfaces is not None
    model = body.get('model') if projected else target.get('model') if isinstance(target, dict) else None
    if model != source['id']:
        raise ValueError('The garment changed. Select a surface again before saving the design.')
    if not projected:
        surfaces = [target]
    if not isinstance(surfaces, list) or not 1 <= len(surfaces) <= 64:
        raise ValueError('Select an area of the garment to place the design.')
    replace_layer = body.get('replaceLayer')
    previous_layer = None
    if replace_layer is not None:
        if not projected or not isinstance(replace_layer, str) or not replace_layer.startswith(PROJECTED_PREFIX):
            raise ValueError('Only a projected embedded design can be repositioned.')
        previous_layer = next(layers_named(root, replace_layer), None)
        if previous_layer is None:
            raise ValueError('This embedded design is no longer available.')
    image = read_art(path(body['image']))
    edits = copy.deepcopy(item.get('meshEdits'))
    label = body.get('name')
    slug = re.sub(r'[^a-zA-Z0-9]+', '_', label[:160] if isinstance(label, str) else '').strip('_').lower()
    prefix = PROJECTED_PREFIX if projected else DESIGN_PREFIX
    name = prefix + (slug[:18].rstrip('_') or 'artwork') + '_' + uuid.uuid4().hex[:8]
    texture = ET.Element('Item')
    ET.SubElement(texture, 'Name').text = name
    ET.SubElement(texture, 'Usage').text = 'DIFFUSE'
    ET.SubElement(texture, 'Unk32', value='128')
    ET.SubElement(texture, 'ExtraFlags', value='0')
    groups, selected_surfaces = set(), set()
    count = 0
    for surface in surfaces:
        geometries, selected, group, shaders, base = geometry_target(root, surface)
        if selected in selected_surfaces:
            raise ValueError('A garment surface cannot be placed twice in the same design.')
        selected_surfaces.add(selected)
        groups.add(group)
        if len(shaders) >= 256:
            raise ValueError('This drawable has no free shader slots for another design.')
        high = lod_geometries(root, 'High') if edits and surface['lod'] == 'High' else []
        original = high.index(selected) if high else None
        edited = edits[original] if high and original < len(edits) else None
        if projected:
            clone, overlay_edits, added = project_triangles(selected, surface.get('faces'), len(shaders), edited)
        else:
            clone, overlay_edits, added = clone_triangles(selected, body.get('triangles'), len(shaders), edited)
        count += added
        if count > 65535:
            raise ValueError('The design covers too many faces. Place a smaller design.')
        if high:
            insert = high.index(geometries.findall('Item')[-1]) + 1
            edits.extend([None] * max(0, insert - len(edits)))
            edits.insert(insert, overlay_edits)
        append_shader(shaders, name, base, projected)
        geometries.append(clone)

    removed_patch = None
    if (patch := body.get('replaceBasePatch')) is not None:
        if not projected or replace_layer is not None:
            raise ValueError('Choose an original patch or an existing design to replace.')
        from garment_base_patch import remove_patch
        selection = geometry_target(root, patch)
        drawable = root.findall('Item')[patch['geometry'][0]]
        if selection[2] not in groups:
            raise ValueError('Place the new artwork on the same garment as the patch.')
        removed_patch = remove_patch(root, drawable, patch['lod'], patch.get('triangle'),
                                     selection, selected_surfaces, edits)

    put_image(texture, image, folder / (name + '.dds'), 'A8R8G8B8' if projected else 'DXT5')
    for group in groups:
        dictionary = group.find('TextureDictionary')
        if dictionary is None:
            dictionary = ET.SubElement(group, 'TextureDictionary')
        dictionary.append(copy.deepcopy(texture))
    report = {'operation': 'embed-design-texture', 'textureName': name, 'triangles': count,
              'lod': surfaces[0]['lod'], 'width': image.width, 'height': image.height}
    if removed_patch:
        report['replacedBasePatch'] = removed_patch
    if previous_layer is not None:
        # Keep the original surface addresses valid while projecting the updated layer.
        edits = edit_layer(root, previous_layer, {'meshEdits': edits}, 'embedded-delete', body, folder, path)
        for drawable, _, entry in layers_named(root, name):
            entry.find('Name').text = replace_layer
            for sampler in drawable.findall("ShaderGroup/Shaders/Item/Parameters/Item[@name='DiffuseSampler']/Name"):
                if sampler.text == name:
                    sampler.text = replace_layer
        report.update(textureName=replace_layer, replacedLayer=replace_layer)
    return report, edits


def embedded_layer(root, body):
    try:
        drawable = root.findall('Item')[int(body['drawable'])]
        dictionary = drawable.find('ShaderGroup/TextureDictionary')
        texture = dictionary.findall('Item')[int(body['index'])]
    except (IndexError, AttributeError, KeyError, TypeError, ValueError):
        return None
    return (drawable, dictionary, texture) if native.is_garment_design(texture.findtext('Name')) else None


def edit_layer(root, layer, item, action, body, folder, path):
    name = layer[2].findtext('Name')
    matching = list(layers_named(root, name))
    edits = copy.deepcopy(item.get('meshEdits'))
    if action == 'embedded-replace':
        image = read_art(path(body['image']))
        for _, _, texture in matching:
            filename = Path(texture.findtext('FileName')).name
            pixel_format = 'A8R8G8B8' if texture.findtext('Format') == 'D3DFMT_A8R8G8B8' else 'DXT5'
            put_image(texture, image, folder / filename, pixel_format)
        return edits
    high = lod_geometries(root, 'High') if edits else []
    affected_edits = []
    for drawable, dictionary, texture in matching:
        shaders = drawable.find('ShaderGroup/Shaders')
        remove = {
            i for i, shader in enumerate(shaders.findall('Item'))
            if shader.findtext("Parameters/Item[@name='DiffuseSampler']/Name") == name
        }
        for lod in LODS:
            for geometries in drawable.findall(f'DrawableModels{lod}/Item/Geometries'):
                for geometry in geometries.findall('Item'):
                    index = native.integer(geometry, 'ShaderIndex')
                    if index in remove:
                        if high and lod == 'High':
                            affected_edits.append(high.index(geometry))
                        geometries.remove(geometry)
                    elif remove:
                        geometry.find('ShaderIndex').set('value', str(index - sum(removed < index for removed in remove)))
        for index in sorted(remove, reverse=True):
            shaders.remove(shaders[index])
        dictionary.remove(texture)
    for index in sorted(affected_edits, reverse=True):
        if index < len(edits):
            del edits[index]
    return edits
