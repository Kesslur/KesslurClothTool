"""Remove one dedicated garment patch without modifying its shared texture atlas."""
from collections import defaultdict
import re

import native_assets as native


def decal_shader(shader):
    name = shader.findtext('Name', '')
    return bool(re.match(r'^ped_decal(?:[_.]|$)|^hash_cfdc0d22$', name, re.IGNORECASE))


def bounds(points):
    return tuple((min(axis), max(axis)) for axis in zip(*points))


def connected_islands(geometry):
    indices = [int(value) for value in geometry.findtext('IndexBuffer/Data', '').split()]
    if not indices or len(indices) % 3:
        return []
    layout = geometry.find('VertexBuffer/Layout')
    if layout is None:
        return []
    offsets = {}
    offset = 0
    for channel in layout:
        offsets[channel.tag] = offset
        offset += 2 if channel.tag.startswith('TexCoord') else native.WIDTHS.get(channel.tag, 4)
    if not {'Position', 'TexCoord0'} <= offsets.keys():
        return []
    vertices = [native.numbers(row) for row in native.vertex_text(geometry).strip().splitlines()]
    if min(indices) < 0 or max(indices) >= len(vertices) or any(len(vertex) != offset for vertex in vertices):
        raise ValueError('The original patch has invalid geometry.')
    position, uv = offsets['Position'], offsets['TexCoord0']
    triangles = [indices[start:start + 3] for start in range(0, len(indices), 3)]
    locations = [tuple(round(value, 5) for value in vertex[position:position + 3]) for vertex in vertices]
    neighbors = defaultdict(set)
    for index, face in enumerate(triangles):
        for vertex in face:
            neighbors[locations[vertex]].add(index)

    islands = []
    pending = set(range(len(triangles)))
    while pending:
        connected = [pending.pop()]
        for index in connected:
            for vertex in triangles[index]:
                adjoining = neighbors[locations[vertex]] & pending
                pending.difference_update(adjoining)
                connected.extend(adjoining)
        corners = {vertex for index in connected for vertex in triangles[index]}
        spatial = bounds(vertices[vertex][position:position + 3] for vertex in corners)
        texture = bounds(vertices[vertex][uv:uv + 2] for vertex in corners)
        # This action applies to an isolated sewn or printed badge on a decal
        # material. Refuse large contiguous decorative pieces and cloth panels.
        if len(connected) <= 256 and max(high - low for low, high in spatial) <= 0.35:
            islands.append((frozenset(connected), spatial, texture))
    return islands


def overlaps(bounds1, bounds2, fraction, tolerance=0):
    for (low1, high1), (low2, high2) in zip(bounds1, bounds2):
        overlap = min(high1, high2) - max(low1, low2) + tolerance
        if overlap < fraction * min(high1 - low1, high2 - low2):
            return False
    return True


def remove_patch(root, drawable, lod, triangle, selection, excluded, mesh_edits):
    geos, geometry, _, shaders, shader = selection
    diffuse = shader.findtext("Parameters/Item[@name='DiffuseSampler']/Name")
    if (type(triangle) is not int or triangle < 0 or geometry in excluded or not decal_shader(shader)
            or not diffuse or native.integer(shader, 'RenderBucket') not in (2, 3)):
        raise ValueError('Select a separate sewn or printed patch to replace it.')
    patch = next((island for island in connected_islands(geometry) if triangle in island[0]), None)
    if patch is None:
        raise ValueError('This patch is part of a larger surface. It can be covered with a separate design.')

    replacements = [(lod, geos, geometry, patch[0])]
    for level in ('High', 'Medium', 'Low', 'VeryLow'):
        if level == lod:
            continue
        matches = []
        for geometries in drawable.findall(f'DrawableModels{level}/Item/Geometries'):
            for other in geometries.findall('Item'):
                shader_index = native.integer(other, 'ShaderIndex', -1)
                if not 0 <= shader_index < len(shaders) or other in excluded:
                    continue
                material = shaders[shader_index]
                if (native.integer(material, 'RenderBucket') not in (2, 3)
                        or material.findtext("Parameters/Item[@name='DiffuseSampler']/Name") != diffuse):
                    continue
                for indices, spatial, texture in connected_islands(other):
                    if overlaps(patch[1], spatial, .6, .002) and overlaps(patch[2], texture, .45):
                        matches.append((level, geometries, other, indices))
        if len(matches) == 1:
            replacements.extend(matches)

    high = root.findall('./Item/DrawableModelsHigh/Item/Geometries/Item') if mesh_edits else []
    edits_to_remove = []
    counts = {}
    for level, geometries, original, removed in replacements:
        index_data = original.find('IndexBuffer/Data')
        indices = index_data.text.split()
        surviving = [index for start in range(0, len(indices), 3) if start // 3 not in removed
                     for index in indices[start:start + 3]]
        if surviving:
            index_data.text = ' '.join(surviving)
        else:
            if high and level == 'High':
                edits_to_remove.append(high.index(original))
            geometries.remove(original)
        counts[level] = len(removed)
    for index in sorted(edits_to_remove, reverse=True):
        if index < len(mesh_edits):
            del mesh_edits[index]
    return counts
