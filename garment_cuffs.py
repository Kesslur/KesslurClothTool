"""Continue open, skinned trouser hems down to the native ankle joints."""

from collections import defaultdict
import copy
import math
import re
import xml.etree.ElementTree as ET

import numpy as np

import native_assets as native
from garment_split import _bind_bones, _set_bounds
from native_tools import LEVELS, geometries, geometry_rows
from psk_armor import tangents


class CuffSeamError(ValueError):
    """The garment has no safe pair of cuff seams to continue."""


_PHASES = (0, .18, .36, .55, .73, .88, 1)
_MIN_EXTENSION = .025
_ANKLE_OVERLAP = .010
_CHARCOAL = re.compile(r'cr_split_cuff_sock(?:_\d+)?', re.IGNORECASE)


def _unit(vector):
    return vector / max(float(np.linalg.norm(vector)), 1e-8)


def _ankles(drawable):
    names, bones = _bind_bones(drawable)
    result = []
    for side in ('L', 'R'):
        calf = f'SKEL_{side}_Calf'
        foot = f'SKEL_{side}_Foot'
        if calf not in bones or foot not in bones:
            raise CuffSeamError('The pants need both calf and ankle joints.')
        down = bones[foot]-bones[calf]
        if not .15 < np.linalg.norm(down) < .75:
            raise CuffSeamError('The pants need a GTA leg bind pose.')
        down = _unit(down)
        right = _unit(np.array([1., 0., 0.])-down*down[0])
        result.append((bones[foot], np.column_stack((right, np.cross(down, right), down)), names.index(calf)))
    return result


def _indexed_geometry(geo):
    rows, columns = geometry_rows(geo)
    indices = np.fromstring(geo.findtext('IndexBuffer/Data', ''), sep=' ', dtype=int)
    if not rows or 'Position' not in columns or not len(indices) or len(indices)%3:
        raise CuffSeamError('The trouser cuffs have invalid geometry.')
    rows = np.asarray(rows)
    points = rows[:, columns['Position']:columns['Position']+3]
    if indices.min()<0 or indices.max()>=len(rows) or not np.isfinite(points).all():
        raise CuffSeamError('The trouser cuffs have invalid geometry.')
    return rows, columns, points, indices.reshape(-1, 3)


def _boundary_loops(sections):
    # Weld only for tracing the seam. Each original row, including the sides
    # of a UV split, remains at its original index and keeps its attributes.
    all_points = np.concatenate([section[2] for section in sections])
    _, welded = np.unique(all_points.round(5), axis=0, return_inverse=True)
    actual = dict(zip(welded, all_points))
    edges = {}
    shared = set()
    offset = 0
    for section, (_, _, points, triangles) in enumerate(sections):
        for tri in triangles:
            for first, second, tip in zip(tri, np.roll(tri,-1), np.roll(tri,1)):
                a, b = welded[offset+first], welded[offset+second]
                key = (min(a, b), max(a, b))
                if a==b or key in shared:
                    continue
                if key in edges:
                    del edges[key]
                    shared.add(key)
                else:
                    edges[key] = (a, b, section, first, second, tip)
        offset += len(points)
    incoming = defaultdict(list)
    outgoing = defaultdict(list)
    for edge in edges.values():
        outgoing[edge[0]].append(edge)
        incoming[edge[1]].append(edge)
    visited = set()
    loops = []
    for start in outgoing:
        if start in visited:
            continue
        loop = []
        node = start
        while node not in visited and len(incoming[node])==len(outgoing[node])==1:
            visited.add(node)
            edge = outgoing[node][0]
            loop.append(edge)
            node = edge[1]
        if node == start and 8 <= len(loop) <= 128:
            loops.append((loop, np.asarray([actual[edge[0]] for edge in loop])))
    return all_points, loops


def _rim(ankle, axes, points, loops):
    candidates = []
    for edges, loop in loops:
        local = (loop-ankle) @ axes
        if np.max(np.linalg.norm(local[:, :2], axis=1)) > .18 or np.ptp(local[:, 2]) > .082:
            continue
        a, b = local[:, :2].T
        area = abs(float(a @ np.roll(b,-1)-b @ np.roll(a,-1)))*.5
        if area < math.pi*.023**2:
            continue
        length = -float(np.median(local[:, 2]))
        if -.05 <= length <= .25:
            candidates.append((length, edges, local))
    if len(candidates)>1:
        raise CuffSeamError('There are multiple openings near an ankle. Separate the cuff seam in the source mesh.')
    if candidates:
        length, edges, local = candidates[0]
        return (length, edges, local) if length > _MIN_EXTENSION else None
    local = (points-ankle) @ axes
    near = (np.linalg.norm(local[:, :2], axis=1)<.13) & (abs(local[:, 2])<=_MIN_EXTENSION)
    if np.count_nonzero(near)>=8:
        return None
    raise CuffSeamError('Could not trace a closed trouser cuff near each ankle.')


def _boot_radius(triangles, level, direction):
    """Find the enclosing shoe surface along an outward ray in a calf cross-section."""
    rays = []
    for first, second in ((0,1), (1,2), (2,0)):
        a, b = triangles[:, first], triangles[:, second]
        mask = (a[:, 2] < level) != (b[:, 2] < level)
        indices = np.flatnonzero(mask)
        for i in indices:
            fraction = (level-a[i,2])/(b[i,2]-a[i,2])
            rays.append((i, a[i,:2]+(b[i,:2]-a[i,:2])*fraction))
    crossings = defaultdict(list)
    for index, point in rays:
        crossings[index].append(point)
    hits = []
    for endpoints in crossings.values():
        if len(endpoints)!=2:
            continue
        first, second = endpoints
        edge = second-first
        determinant = direction[0]*edge[1]-direction[1]*edge[0]
        if abs(determinant)<1e-8:
            continue
        radius = (first[0]*edge[1]-first[1]*edge[0])/determinant
        fraction = (first[0]*direction[1]-first[1]*direction[0])/determinant
        if radius>0 and -1e-6<=fraction<=1+1e-6:
            hits.append(round(radius, 5))
    # An odd number of crossings means the axis is within a closed outline.
    hits = sorted(set(hits))
    return hits[0] if len(hits)%2 else None


def _new_rings(ankle, axes, local, shoe):
    center = local[:, :2].mean(axis=0)
    radial = local[:, :2]-center
    rings = [local]
    for phase in _PHASES[1:]:
        ease = 1-(1-phase)**2
        ring = np.zeros_like(local)
        ring[:, :2] = center*(1-ease) + radial*(1-.32*ease)
        ring[:, 2] = local[:, 2]*(1-phase) + _ANKLE_OVERLAP*phase
        if shoe is not None:
            for point in ring:
                radius = np.linalg.norm(point[:2])
                direction = _unit(point[:2])
                limit = _boot_radius(shoe, point[2], direction)
                if limit is not None and limit > .024 and radius > limit-.006:
                    point[:2] = direction*(limit-.006)
        rings.append(ring)
    return np.asarray(rings) @ axes.T + ankle


def _weight_row(row, source, columns, bone, amount):
    at, joint = columns['BlendWeights'], columns['BlendIndices']
    old = source[at:at+4]
    if np.any(old<0) or not np.isfinite(old).all() or old.sum()<=0 or source[joint+2]==255:
        raise CuffSeamError('The source cuff needs ordinary native skin weights.')
    values = defaultdict(float)
    for index, weight in zip(source[joint:joint+4], old/old.sum()):
        values[int(index)] += weight*(1-amount)
    values[bone] += amount
    ordered = sorted(values.items(), key=lambda item: -item[1])[:4]
    keys = [index for index, value in ordered]
    weights = np.array([value for index, value in ordered])
    weights /= weights.sum()
    if old.max()>1:
        exact = weights*255
        weights = exact.astype(int)
        for index in np.argsort(weights-exact)[:255-weights.sum()]:
            weights[index] += 1
    row[at:at+4] = np.pad(weights, (0, 4-len(weights)))
    row[joint:joint+4] = keys + [0]*(4-len(keys))


def _added_rows(source, u, points, centers, down, columns, bone):
    result = []
    for phase, point, center in zip(_PHASES, points, centers):
        row = source.copy()
        at = columns['Position']
        if phase:
            row[at:at+3] = point
            _weight_row(row, source, columns, bone, min(1, 1.5*phase))
        for name, at in columns.items():
            if name.startswith('TexCoord'):
                row[at:at+2] = (u, phase)
        if 'Normal' in columns and phase:
            at = columns['Normal']
            radius = point-center
            side_normal = _unit(radius - down*(radius@down))
            row[at:at+3] = _unit(source[at:at+3]*(1-phase)+side_normal*phase)
        result.append(row)
    return result


def _cuff_tangents(vertices, columns, indices):
    if 'Tangent' not in columns or 'Normal' not in columns:
        return
    at, normal, uv, tangent = (columns[name] for name in ('Position', 'Normal', 'TexCoord0', 'Tangent'))
    vertices[:, tangent:tangent+4] = tangents(vertices[:, at:at+3], vertices[:, normal:normal+3],
                                            vertices[:, uv:uv+2], indices)


def _physical_uvs(sections, ankles, tile_width, tile_height):
    """Reconstruct physical lengths from normalized cylindrical cuff coordinates."""
    entries = []
    for rows, columns in sections:
        at, uv = (columns[name] for name in ('Position','TexCoord0'))
        points, tex = rows[:, at:at+3], rows[:, uv:uv+2]
        if not np.isfinite(tex).all() or tex.min() < -1e-6 or tex.max() > 1+1e-6:
            raise CuffSeamError('The cuff needs its original normalized UVs for a fabric refresh.')
        sides = np.argmin(np.column_stack([np.linalg.norm((points-ankle) @ axes[:, :2],axis=1)
                                          for ankle, axes, _ in ankles]), axis=1)
        entries.append((rows, columns, points, tex.copy(), sides))
    for side in range(len(ankles)):
        # Collect across material sections. An edge split duplicates a ring
        # vertex, while U=0 and U=1 are the two ends of the physical wrap.
        tracks = defaultdict(dict)
        rings = defaultdict(dict)
        for _, _, points, tex, sides in entries:
            for point, (u, v) in zip(points[sides==side], tex[sides==side]):
                key_u, key_v = round(float(u),7), round(float(v),7)
                tracks[key_u].setdefault(key_v,point)
                rings[key_v].setdefault(key_u,point)
        if not tracks:
            continue
        if 0 not in rings or 1 not in rings or 0 not in tracks or 1 not in tracks:
            raise CuffSeamError('The cuff needs its original wrapped UV seam for a fabric refresh.')
        around = {}
        circumferences = []
        for v, ring in rings.items():
            order = sorted(ring)
            if len(order)<8 or order[0]!=0 or order[-1]!=1:
                raise CuffSeamError('The cuff is missing part of a fabric UV ring.')
            points = np.asarray([ring[u] for u in order])
            arc = np.r_[0,np.cumsum(np.linalg.norm(np.diff(points,axis=0),axis=1))]
            if arc[-1]<.01:
                raise CuffSeamError('The cuff has no measurable fabric circumference.')
            circumferences.append(arc[-1])
            around[v] = dict(zip(order, arc/arc[-1]))
        repeats = max(1, min(64, round(float(np.median(circumferences))/tile_width)))
        distance = {}
        for u, track in tracks.items():
            order = sorted(track)
            if order[0]!=0 or order[-1]!=1:
                raise CuffSeamError('The cuff is missing one end of its fabric UVs.')
            points = np.asarray([track[v] for v in order])
            arc = np.r_[0,np.cumsum(np.linalg.norm(np.diff(points,axis=0),axis=1))]
            distance[u] = dict(zip(order, arc/tile_height))
        for rows, columns, _, tex, sides in entries:
            mask = sides==side
            old_uv = [(round(float(u),7), round(float(v),7)) for u,v in tex[mask]]
            actual_uv = [(around[v][u]*repeats, distance[u][v]) for u,v in old_uv]
            if not actual_uv:
                continue
            for name, offset in columns.items():
                if name.startswith('TexCoord'):
                    rows[mask,offset:offset+2] = actual_uv


def _new_geometry(geo, rows, indices, columns, shader):
    vertices = np.asarray(rows)
    at = columns['Position']
    points = vertices[:, at:at+3]
    _cuff_tangents(vertices, columns, indices)
    data = native.vertex_data(geo)
    if any(stream is not data and (stream.text or '').strip()
           for stream in geo.findall('VertexBuffer/*') if stream.tag in ('Data','Data2')):
        raise CuffSeamError('This cuff uses multiple vertex streams that cannot be safely continued.')
    data.text = '\n'+'\n'.join(' '.join(format(value,'.9g') for value in row) for row in vertices)+'\n'
    geo.find('IndexBuffer/Data').text = ' '.join(map(str, indices))
    geo.find('ShaderIndex').set('value', str(shader))
    _set_bounds(geo,points)
    return points


def _seam_context(passes):
    """Supply donor fabric neighborhoods from the most detailed cuff seams."""
    if not passes:
        return []
    highest = min(level for level, *_ in passes)
    seams = []
    for detail, pairs, loop, points, down in passes:
        if detail != highest:
            continue
        by_section = defaultdict(set)
        for index, (_, _, section, *_) in enumerate(loop):
            by_section[section].update((index,(index+1)%len(loop)))
        seams.extend((pairs[section][0], points[sorted(indices)], down)
                     for section, indices in by_section.items())
    return seams


def _loaded_levels(tree):
    levels = defaultdict(list)
    for key, geo in geometries(tree):
        levels[key[1]].append((geo, _indexed_geometry(geo)))
    return levels


def _material_sizes(spec):
    shader, width, height = spec
    if type(shader) is not int or shader<0 or not all(math.isfinite(size) and size>.001 for size in (width,height)):
        raise ValueError('The cuff fabric has an invalid texture scale.')
    return shader, width, height


def extend_cuffs(source_xml, output_xml, shoes_xml=None, *, material=None):
    """Extend a pair of shortened cuffs without moving or reweighting source vertices."""
    tree = ET.parse(source_xml)
    drawables = tree.getroot().findall('Item')
    if len(drawables)!=1:
        raise CuffSeamError('Choose pants with one native drawable.')
    ankles = _ankles(drawables[0])
    levels = _loaded_levels(tree)
    containers = {geo: container for container in drawables[0].iter('Geometries') for geo in container.findall('Item')}
    if not levels:
        raise CuffSeamError('The pants have no cuff geometry.')
    shoes = defaultdict(list)
    if shoes_xml is not None:
        for key, geo in geometries(ET.parse(shoes_xml)):
            _, _, points, triangles = _indexed_geometry(geo)
            shoes[key[1]].append(points[triangles])
    passes = []
    seam_passes = []
    lengths = {}
    for level, pairs in levels.items():
        sections = [data for _, data in pairs]
        points, loops = _boundary_loops(sections)
        rims = [_rim(ankle, axes, points, loops) for ankle, axes, _ in ankles]
        if not any(rims):
            continue
        shoe_parts = shoes.get(level)
        shoe_triangles = np.concatenate(shoe_parts) if shoe_parts else None
        for side, ((ankle, axes, calf), rim) in enumerate(zip(ankles, rims)):
            if rim is None:
                continue
            length, loop, local = rim
            label = ('left','right')[side]
            lengths[label] = max(length+_ANKLE_OVERLAP, lengths.get(label,0))
            shoe = (shoe_triangles-ankle) @ axes if shoe_triangles is not None else None
            if shoe is not None:
                shoe = shoe[np.linalg.norm(shoe[:, :, :2].mean(axis=1),axis=1)<.18]
            rings = _new_rings(ankle, axes, local, shoe)
            passes.append((pairs, loop, rings, axes[:,2], calf))
            seam_passes.append((LEVELS.index(level),pairs,loop,rings[0],axes[:,2]))
    if not passes:
        return {'addedTriangles': 0, 'addedVertices': 0, 'extensionLengths': {}}

    updates = {}
    for pairs, loop, rings, down, calf in passes:
        centers = rings.mean(axis=1)
        seam = rings[0]
        arclength = np.r_[0,np.cumsum(np.linalg.norm(seam-np.roll(seam,-1,axis=0),axis=1))]
        us = arclength / arclength[-1]
        for edge_index, (_, _, section, first, second, _) in enumerate(loop):
            geo, (rows, columns, _, _) = pairs[section]
            if not {'TexCoord0','BlendWeights','BlendIndices'}<=columns.keys():
                raise CuffSeamError('The cuff needs fabric UVs and native leg weights.')
            if geo not in updates:
                updates[geo] = (copy.deepcopy(geo), [], [], columns)
            extended, added, indices, _ = updates[geo]
            palette_node = extended.find('BoneIDs')
            palette = [int(value) for value in extended.findtext('BoneIDs','').replace(',',' ').split()]
            if not palette:
                bone = calf
            elif calf in palette:
                bone = palette.index(calf)
            elif len(palette)<255:
                bone = len(palette)
                palette_node.text = ' '.join(map(str, [*palette, calf]))
            else:
                raise CuffSeamError('The garment bone palette cannot hold the calf joint.')
            start = len(added)
            next_edge = (edge_index+1)%len(loop)
            a = _added_rows(rows[first], us[edge_index], rings[:,edge_index], centers, down, columns, bone)
            b = _added_rows(rows[second], us[edge_index+1], rings[:,next_edge], centers, down, columns, bone)
            for left, right in zip(a,b):
                added.extend((left,right))
            for ring in range(len(a)-1):
                near_a = start+2*ring
                near_b, far_a, far_b = near_a+1, near_a+2, near_a+3
                indices.extend((near_b,near_a,far_a,near_b,far_a,far_b))
    if any(len(rows)>65_535 for _, rows, _, _ in updates.values()):
        raise CuffSeamError('The cuff continuation would exceed the native vertex limit.')
    material_spec = material(drawables[0],output_xml,(),_seam_context(seam_passes)) if material else None
    if material_spec is None:
        from garment_cuff_material import attach_cuff_shader

        shader = attach_cuff_shader(drawables[0], output_xml)
    else:
        shader, width, height = _material_sizes(material_spec)
        # An outfit can use a different cuff contour for each distance.
        for pairs in levels.values():
            sections = [(source,np.asarray(updates[source][1]),updates[source][3])
                        for source,_ in pairs if source in updates]
            _physical_uvs([(rows, columns) for _, rows, columns in sections],ankles,width,height)
            for source, rows, _ in sections:
                updates[source][1][:] = rows
    total_vertices = total_triangles = 0
    all_points = [points for pairs in levels.values() for _, (_,_,points,_) in pairs]
    for source, (geo, rows, indices, columns) in updates.items():
        all_points.append(_new_geometry(geo, rows, indices, columns, shader))
        containers[source].append(geo)
        total_vertices += len(rows)
        total_triangles += len(indices)//3
    _set_bounds(drawables[0],np.concatenate(all_points))
    tree.write(output_xml,encoding='utf-8',xml_declaration=True)
    return {'addedTriangles':total_triangles,'addedVertices':total_vertices,'extensionLengths':lengths,
            'fabricMatched': material_spec is not None}


def retile_cuffs(source_xml, output_xml, material):
    """Change only the material and UV channels of previously added charcoal cuffs."""
    tree = ET.parse(source_xml)
    drawables = tree.getroot().findall('Item')
    if len(drawables)!=1:
        raise CuffSeamError('Choose pants with one native drawable.')
    drawable = drawables[0]
    shaders = drawable.findall('ShaderGroup/Shaders/Item')
    charcoal = {index for index, shader in enumerate(shaders)
                if _CHARCOAL.fullmatch(shader.findtext("Parameters/Item[@name='DiffuseSampler']/Name",'').strip())}
    if not charcoal:
        return {'remappedVertices':0}
    levels = _loaded_levels(tree)
    ankles = _ankles(drawable)
    cuffs = defaultdict(list)
    seam_passes = []
    old_shaders = set()
    for level, pairs in levels.items():
        originals = []
        for geo, data in pairs:
            index = native.integer(geo,'ShaderIndex',-1)
            if index in charcoal:
                old_shaders.add(index)
                cuffs[level].append((geo, data))
            else:
                originals.append((geo, data))
        if not cuffs[level] or not originals:
            continue
        points, loops = _boundary_loops([data for _, data in originals])
        for ankle, axes, _ in ankles:
            rim = _rim(ankle, axes, points, loops)
            if rim:
                _, loop, local = rim
                seam_passes.append((LEVELS.index(level),originals,loop,local@axes.T+ankle,axes[:,2]))
    if not old_shaders or not seam_passes:
        return {'remappedVertices':0}
    spec = material(drawable,output_xml,tuple(sorted(old_shaders)),_seam_context(seam_passes))
    if spec is None:
        return {'remappedVertices':0}
    shader, width, height = _material_sizes(spec)
    count = 0
    for pairs in cuffs.values():
        _physical_uvs([(rows, columns) for _, (rows, columns, _, _) in pairs],ankles,width,height)
        for geo, (rows, columns, _, triangles) in pairs:
            _cuff_tangents(rows,columns,triangles.ravel())
            # Keep the exact text of every non-UV channel, including original
            # positions and bone weights, as well as the full index buffer.
            data = native.vertex_data(geo)
            spans = [(at,at+2) for name,at in columns.items() if name.startswith('TexCoord')]
            if 'Tangent' in columns:
                at=columns['Tangent']
                spans.append((at,at+4))
            rewritten = []
            for old,new in zip(data.text.strip().splitlines(),rows,strict=True):
                tokens = old.split()
                for start,stop in spans:
                    tokens[start:stop] = [format(value,'.9g') for value in new[start:stop]]
                rewritten.append(' '.join(tokens))
            data.text = '\n'+'\n'.join(rewritten)+'\n'
            geo.find('ShaderIndex').set('value',str(shader))
            count += len(rows)
    tree.write(output_xml,encoding='utf-8',xml_declaration=True)
    return {'remappedVertices':count, 'fabricMatched':True}
